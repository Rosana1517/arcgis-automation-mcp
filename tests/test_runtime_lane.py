# -*- coding: utf-8 -*-
"""SPEC v2.5 §24 RuntimeLane + QueuePriority + Cancellation 驗收測試。

驗收題有兩條：
- `test_same_runtime_serialized_cross_process`：兩個獨立行程搶同一引擎車道，兩個
  都該**成功**（排隊，不報忙），但持有時段**不重疊**。把跨行程鎖拿掉（並行模式）
  它立刻轉紅——那是唯一能證明「跨行程序列化」真的成立的測試。
- `test_inprocess_priority_order`：行程內三個等待者，釋放後**依優先序**取得，不是
  FIFO。把 `_enter_turn` 的 `waiters.sort()` 拿掉它立刻轉紅。
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

import arcgis_automation
from arcgis_automation import runtime_lane
from arcgis_automation.errors import RuntimeLaneCancelled, RuntimeLaneTimeout
from arcgis_automation.runtime_lane import CancelToken, QueuePriority, runtime_lane as lane

SRC_DIR = str(Path(arcgis_automation.__file__).resolve().parent.parent)


@pytest.fixture(autouse=True)
def _isolated_lock_dir(tmp_path, monkeypatch):
    """每個測試用獨立鎖目錄，彼此不污染。"""
    monkeypatch.setenv("ARCGIS_LOCK_DIR", str(tmp_path / "locks"))
    monkeypatch.delenv(runtime_lane.PARALLEL_ENV, raising=False)
    monkeypatch.delenv(runtime_lane.LANE_WAIT_ENV, raising=False)


# ── 行程內語意 ────────────────────────────────────────────────────────────────

def test_different_runtimes_not_serialized():
    """不同引擎的車道互不相干：巢狀取得兩個不同 runtime 都成功。"""
    with lane("arcpy_legacy", timeout=5):
        with lane("qgis", timeout=5):
            assert runtime_lane.lane_path("arcpy_legacy").exists()
            assert runtime_lane.lane_path("qgis").exists()


def test_inprocess_priority_order():
    """車道被佔住時三個等待者排隊，釋放後依優先序（VISIBLE>FOREGROUND>BACKGROUND）取得。"""
    rid = "engine-prio"
    gate = runtime_lane._gate(rid)
    order: list[str] = []
    order_lock = threading.Lock()
    start = threading.Event()

    def worker(prio: QueuePriority, label: str) -> None:
        start.wait(5)
        with lane(rid, priority=prio, timeout=10):
            with order_lock:
                order.append(label)
            time.sleep(0.02)

    specs = [(QueuePriority.BACKGROUND, "bg"),
             (QueuePriority.VISIBLE, "vis"),
             (QueuePriority.FOREGROUND, "fg")]
    threads = [threading.Thread(target=worker, args=spec) for spec in specs]
    with lane(rid, priority=QueuePriority.NORMAL, timeout=10):
        for thread in threads:
            thread.start()
        start.set()
        deadline = time.monotonic() + 5
        while len(gate.waiters) < 3:          # 等三個都排進佇列，才釋放主車道
            assert time.monotonic() < deadline, "等待者沒有全部入列"
            time.sleep(0.005)
    for thread in threads:
        thread.join(10)

    assert order == ["vis", "fg", "bg"], order


def test_timeout_when_held():
    """車道被別的執行緒佔住、等待逾時 → RuntimeLaneTimeout（不是靜默卡死）。"""
    rid = "engine-timeout"
    holding = threading.Event()
    release = threading.Event()

    def holder() -> None:
        with lane(rid, timeout=5):
            holding.set()
            release.wait(5)

    thread = threading.Thread(target=holder)
    thread.start()
    assert holding.wait(5)
    with pytest.raises(RuntimeLaneTimeout):
        with lane(rid, timeout=0.2):
            pass
    release.set()
    thread.join(5)


def test_cancellation_while_queued():
    """排隊等待期間被取消 → RuntimeLaneCancelled，且未進入引擎（無副作用）。"""
    rid = "engine-cancel"
    holding = threading.Event()
    release = threading.Event()

    def holder() -> None:
        with lane(rid, timeout=5):
            holding.set()
            release.wait(5)

    thread = threading.Thread(target=holder)
    thread.start()
    assert holding.wait(5)
    token = CancelToken()
    threading.Timer(0.2, token.cancel).start()
    with pytest.raises(RuntimeLaneCancelled):
        with lane(rid, timeout=10, cancel_token=token):
            pass
    release.set()
    thread.join(5)


def test_parallel_mode_bypasses_serialization(monkeypatch):
    """實機證據背書（PARALLEL_ENV 開）→ 同引擎巢狀取得不序列化、不建鎖檔。"""
    monkeypatch.setenv(runtime_lane.PARALLEL_ENV, "1")
    rid = "engine-parallel"
    with lane(rid, timeout=1):
        with lane(rid, timeout=1):            # 序列化模式下這裡會逾時；並行模式直接放行
            assert not runtime_lane.lane_path(rid).exists()


def test_stale_lane_from_dead_pid_reclaimed():
    """上次被強殺留下的車道鎖檔（pid 已死）要能自動回收。"""
    rid = "engine-stale"
    path = runtime_lane.lane_path(rid)
    path.parent.mkdir(parents=True, exist_ok=True)
    dead = subprocess.Popen([sys.executable, "-c", "pass"])
    dead.wait()
    path.write_text(json.dumps({"pid": dead.pid, "runtime": rid, "priority": 10,
                                "purpose": "被殺掉的上一個", "host": "TEST",
                                "acquired_at": "2026-01-01T00:00:00+00:00"}),
                    encoding="utf-8")
    with lane(rid, timeout=5):
        pass
    assert not path.exists()


# ── 驗收題：跨行程序列化 ─────────────────────────────────────────────────────

_CHILD = r"""
import json, os, sys, time
from arcgis_automation.runtime_lane import runtime_lane
rid, out_path, ready_path, go_path = sys.argv[1:5]
open(ready_path, "w").close()
while not os.path.exists(go_path):
    time.sleep(0.002)
with runtime_lane(rid, timeout=60):
    held_from = time.time()
    time.sleep(0.5)
    held_to = time.time()
with open(out_path, "w", encoding="utf-8") as fh:
    json.dump({"held_from": held_from, "held_to": held_to}, fh)
"""


def test_same_runtime_serialized_cross_process(tmp_path):
    """兩個獨立行程搶同一引擎車道：兩個都成功（排隊），但持有時段不重疊。

    驗收題：把實作改成並行模式（不取跨行程鎖），兩段時間會重疊，本測試立刻轉紅。
    """
    env = dict(os.environ)
    env["PYTHONPATH"] = SRC_DIR + os.pathsep + env.get("PYTHONPATH", "")
    env["ARCGIS_LOCK_DIR"] = str(tmp_path / "locks")
    go_path = tmp_path / "go"
    procs, outs, readies = [], [], []
    for index in range(2):
        out = tmp_path / ("child%d.json" % index)
        ready = tmp_path / ("ready%d" % index)
        outs.append(out)
        readies.append(ready)
        procs.append(subprocess.Popen(
            [sys.executable, "-c", _CHILD, "shared-engine", str(out),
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

    spans = sorted((json.loads(out.read_text(encoding="utf-8"))["held_from"],
                    json.loads(out.read_text(encoding="utf-8"))["held_to"])
                   for out in outs)
    # 兩段都存在（都成功），且前一段結束不晚於後一段開始（不重疊＝序列化）。
    assert len(spans) == 2, spans
    assert spans[0][1] <= spans[1][0], spans
