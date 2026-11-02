# -*- coding: utf-8 -*-
"""SPEC v2.5 §24 WorkspaceLock：per-project 互斥鎖的驗收測試。

第 5 條（`test_cross_process_mutual_exclusion`）是這批的**驗收題**：把實作換成
`threading.Lock` 它必須轉紅——那是唯一能證明「跨行程」互斥真的成立的測試。
行程內的鎖在單一行程的測試裡永遠看起來是對的，這正是它危險的地方：GUI 與
workflow server 是兩個獨立行程，行程內的鎖對另一個行程毫無約束力。
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

import arcgis_automation
from arcgis_automation.errors import WorkspaceBusyError
from arcgis_automation.workflow import executor, service
from arcgis_automation.workflow.models import Workflow
from arcgis_automation.workspace_lock import lock_path, workspace_lock

SRC_DIR = str(Path(arcgis_automation.__file__).resolve().parent.parent)


def _wf() -> Workflow:
    return Workflow(id="wf-lock", name="鎖測試工作流")


def _busy_in_thread(project_path: str) -> BaseException | None:
    """在另一個執行緒嘗試取鎖，回傳它拿到的例外（成功取到回 None）。"""
    caught: list[BaseException] = []

    def _run() -> None:
        try:
            with workspace_lock(project_path, timeout=0.0):
                pass
        except BaseException as exc:  # noqa: BLE001 — 測試要把任何例外都記下來
            caught.append(exc)

    thread = threading.Thread(target=_run)
    thread.start()
    thread.join(timeout=10)
    return caught[0] if caught else None


# ── 1–4：行程內語意 ──────────────────────────────────────────────────────────

def test_second_acquire_raises_while_held():
    """A 持鎖期間，B 立刻拿到 WorkspaceBusyError（不是排隊、不是靜默等待）。"""
    target = r"C:\proj\buffer_demo.mxd"
    with workspace_lock(target, purpose="整備與出圖"):
        exc = _busy_in_thread(target)

    assert isinstance(exc, WorkspaceBusyError)
    assert "buffer_demo.mxd" in str(exc)
    assert "整備與出圖" in str(exc)


def test_lock_released_on_exception():
    """`with` 內拋例外時鎖一定要釋放，否則一次失敗就讓專案永久鎖死。"""
    target = r"C:\proj\boom.mxd"
    with pytest.raises(RuntimeError):
        with workspace_lock(target):
            raise RuntimeError("節點炸了")

    assert not lock_path(target).exists()
    with workspace_lock(target):
        pass  # 能重新取得就是通過


def test_stale_lock_from_dead_pid_reclaimed():
    """上次被強殺留下的鎖檔（pid 已死）要能自動回收，不必使用者手動刪檔。"""
    target = r"C:\proj\stale.mxd"
    path = lock_path(target)
    path.parent.mkdir(parents=True, exist_ok=True)
    # 用一個「真的存在過、現在確定結束」的 pid，而不是猜一個大數字。
    dead = subprocess.Popen([sys.executable, "-c", "pass"])
    dead.wait()
    path.write_text(json.dumps({"pid": dead.pid, "project": target,
                                "purpose": "上一個被殺掉的執行",
                                "acquired_at": "2026-01-01T00:00:00+00:00",
                                "host": "TEST"}), encoding="utf-8")

    with workspace_lock(target):
        pass

    assert not path.exists()


def test_lock_is_per_project_not_global():
    """不同專案檔可同時持鎖——鎖的是專案，不是整個資料夾。"""
    with workspace_lock(r"C:\proj\a.mxd"):
        with workspace_lock(r"C:\proj\b.mxd"):
            assert lock_path(r"C:\proj\a.mxd").exists()
            assert lock_path(r"C:\proj\b.mxd").exists()


# ── 5：驗收題——跨行程互斥 ───────────────────────────────────────────────────

# 子行程：先報到（寫 ready 檔）等 go 檔，確保兩個行程「同時」起跑，
# 而不是靠 sleep 猜時序（猜錯就會變成兩個都成功或兩個都晚到）。
_CHILD = r"""
import json, os, sys, time
from arcgis_automation.errors import WorkspaceBusyError
from arcgis_automation.workspace_lock import workspace_lock

target, out_path, tag, ready_path, go_path = sys.argv[1:6]
open(ready_path, "w").close()
while not os.path.exists(go_path):
    time.sleep(0.002)
attempted = time.time()
rejections, last_rejected, message = 0, 0.0, ""
for _ in range(20):
    try:
        with workspace_lock(target, purpose="child-" + tag):
            held_from = time.time()
            time.sleep(0.8)
            held_to = time.time()
        record = {"tag": tag, "ok": True, "attempted": attempted,
                  "held_from": held_from, "held_to": held_to}
        break
    except WorkspaceBusyError as exc:
        rejections += 1
        last_rejected = time.time()
        message = str(exc)
        time.sleep(0.02)
else:
    record = {"tag": tag, "ok": False, "attempted": attempted,
              "rejections": rejections, "last_rejected": last_rejected,
              "message": message}
with open(out_path, "w", encoding="utf-8") as fh:
    json.dump(record, fh)
"""


def _race_two_processes(project_path: str, tmp_path: Path) -> list[dict]:
    env = dict(os.environ)
    env["PYTHONPATH"] = SRC_DIR + os.pathsep + env.get("PYTHONPATH", "")
    go_path = tmp_path / "go"
    procs, outs, readies = [], [], []
    for index in range(2):
        out = tmp_path / ("child%d.json" % index)
        ready = tmp_path / ("ready%d" % index)
        outs.append(out)
        readies.append(ready)
        procs.append(subprocess.Popen(
            [sys.executable, "-c", _CHILD, project_path, str(out), str(index),
             str(ready), str(go_path)],
            env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE))
    deadline = time.time() + 60
    while not all(ready.exists() for ready in readies):
        assert time.time() < deadline, "子行程沒能在 60 秒內報到"
        time.sleep(0.01)
    go_path.write_text("go", encoding="utf-8")
    for proc in procs:
        _, err = proc.communicate(timeout=120)
        assert proc.returncode == 0, err.decode("utf-8", "replace")
    return [json.loads(out.read_text(encoding="utf-8")) for out in outs]


def test_cross_process_mutual_exclusion(tmp_path):
    """兩個**獨立行程**搶同一個專案：恰好一個成功、一個被拒，且時段不重疊。

    這一條是驗收題：把 workspace_lock 換成 threading.Lock，兩個行程會各自拿到
    自己行程內的鎖、雙雙成功，本測試立刻轉紅。
    """
    records = _race_two_processes(str(tmp_path / "shared.mxd"), tmp_path)
    winners = [r for r in records if r["ok"]]
    losers = [r for r in records if not r["ok"]]

    assert len(winners) == 1, records
    assert len(losers) == 1, records
    assert "另一個執行正在使用這個工作區" in losers[0]["message"]

    winner = winners[0]
    loser = losers[0]
    # 輸家是在贏家**持鎖期間**被連續拒絕的，不是「晚到剛好沒撞上」。
    assert loser["rejections"] > 1, loser
    assert winner["held_from"] <= loser["last_rejected"] <= winner["held_to"]
    spans = sorted((r["held_from"], r["held_to"]) for r in winners)
    assert all(first[1] <= second[0] for first, second in zip(spans, spans[1:]))


# ── 6–7：服務層接線（GUI 與 server 的共同入口） ──────────────────────────────

def _patch_real_path(monkeypatch, calls: list[str], delay: float,
                     entered: threading.Event | None = None) -> None:
    """把真跑路徑的外部依賴全換掉，只留下 executor.execute_workflow 這個咽喉點。"""
    def slow_execute(workflow, mcp_tools, project_path, **kwargs):
        calls.append(project_path)
        if entered is not None:
            entered.set()
        time.sleep(delay)
        return SimpleNamespace(all_succeeded=True, success_count=1, failure_count=0)

    store = SimpleNamespace(create_job=lambda *a, **k: "job-1",
                            record_agent_audit=lambda *a, **k: 1)
    mcp = SimpleNamespace(for_job=lambda job_id: object())
    monkeypatch.setattr(executor, "execute_workflow", slow_execute)
    monkeypatch.setattr(service.composition_root.engine_router, "detect_environment",
                        lambda: SimpleNamespace(adapter_used="legacy_arcmap"))
    monkeypatch.setattr(service.jobs_store, "open_or_restore", lambda **kw: store)
    monkeypatch.setattr(service.composition_root, "build_mcp_tools", lambda **kw: mcp)


def test_run_workflow_rejects_concurrent_same_project(monkeypatch):
    """同一專案的兩個真跑：executor 只被呼叫一次，另一次拋 WorkspaceBusyError。"""
    calls: list[str] = []
    entered = threading.Event()
    _patch_real_path(monkeypatch, calls, delay=0.3, entered=entered)
    errors: list[BaseException] = []

    def _run() -> None:
        try:
            service.run_workflow(_wf(), r"C:\proj\same.mxd", real=True)
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    first = threading.Thread(target=_run)
    first.start()
    assert entered.wait(10), "第一個執行沒有進入 executor"
    second = threading.Thread(target=_run)
    second.start()
    second.join(timeout=10)
    first.join(timeout=10)

    assert len(calls) == 1, calls
    assert len(errors) == 1
    assert isinstance(errors[0], WorkspaceBusyError)


def test_demo_mode_not_serialized(monkeypatch):
    """離線示範不碰共享資源，兩份同時跑都要成功（不該被鎖序列化）。"""
    calls: list[str] = []
    _patch_real_path(monkeypatch, calls, delay=0.2)
    results: list[object] = []

    def _run() -> None:
        results.append(service.run_workflow(_wf(), r"C:\proj\demo.mxd", real=False))

    threads = [threading.Thread(target=_run) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)

    assert len(results) == 2, results
    assert len(calls) == 2, calls
