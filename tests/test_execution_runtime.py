# -*- coding: utf-8 -*-
"""KF-016：ExecutionRuntime 的 ActiveRunRegistry 與取消階梯。

cancel_run 三結果：not_active（run 已結束／不存在）、
cancelled_cooperatively（grace 內收到 FINISHED）、
cancelled_forced（wait 逾時 → kill → 補記 RUN_CANCEL_TIMEOUT 鏈 → 清部分輸出）。
"""
from __future__ import annotations

import os
import threading
import time
from pathlib import Path
from uuid import uuid4

from arcgis_automation.execution_runtime import ExecutionRuntime
from arcgis_automation.execution_service import ExecutionPlan
from arcgis_automation.execution_supervisor import ExecutionSupervisor
from arcgis_automation.run_store import RunStoreRepository
from arcgis_automation.worker_process import WorkerProcessError
from arcgis_automation.worker_protocol import decode_message


def _event(event_type, run_id, sequence, payload=None):
    return {"protocol_version": "1.0", "event_type": event_type,
            "run_id": run_id, "sequence": sequence, "payload": payload or {}}


def _wait_for(predicate, timeout=5.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return False


class FakeWorker:
    def request(self, run_id, payload):
        return {"run_id": run_id, **payload}

    def run(self, request):
        yield _event("STARTED", request["run_id"], 2)
        yield _event("FINISHED", request["run_id"], 3, {"status": "succeeded"})


class _ObservingWorker(FakeWorker):
    """執行中觀查 registry：run() 被消費時該 run 必須已註冊。"""

    def __init__(self):
        self.registry = None
        self.seen = "unset"

    def run(self, request):
        self.seen = self.registry.get(request["run_id"])
        yield _event("FINISHED", request["run_id"], 1, {"status": "succeeded"})


class _CancellableWorker:
    """合作型：STARTED 後等 send_cancel，再發完整取消鏈。"""

    def __init__(self):
        self._cancelled = threading.Event()
        self.finished = False

    def request(self, run_id, payload):
        return {"run_id": run_id, **payload}

    def run(self, request):
        yield _event("ACCEPTED", request["run_id"], 1)
        yield _event("STARTED", request["run_id"], 2)
        self._cancelled.wait(5.0)
        yield _event("CANCEL_ACK", request["run_id"], 3)
        yield _event("CLEANUP", request["run_id"], 4, {"status": "nothing_to_clean"})
        yield _event("FINISHED", request["run_id"], 5, {"status": "cancelled"})
        self.finished = True

    def send_cancel(self, run_id, sequence):
        self._cancelled.set()

    def wait_finished(self, timeout_seconds):
        return self._cancelled.wait(timeout_seconds)

    @property
    def finished_status(self):
        return "cancelled"  # KF-033：合作收尾，不是正常成功


class _StubbornHandle:
    """強制型：不回應取消；wait_finished/finished 恆 False。"""

    def __init__(self):
        self.cancel_sequences = []
        self.killed = False

    def send_cancel(self, run_id, sequence):
        self.cancel_sequences.append(sequence)

    def wait_finished(self, timeout_seconds):
        return False

    @property
    def finished(self):
        return False

    def kill(self):
        self.killed = True


class _RecordingSupervisor(ExecutionSupervisor):
    """包一层记录 ingest 事件（同步用記憶體旗標，不併發輪詢 SQLite）。"""

    def __init__(self, store):
        ExecutionSupervisor.__init__(self, store)
        self.ingested = []
        self._lock = threading.Lock()

    def ingest(self, raw_line):
        result = ExecutionSupervisor.ingest(self, raw_line)
        with self._lock:
            self.ingested.append(decode_message(raw_line)["event_type"])
        return result


def test_runtime_persists_end_to_end_worker_events(tmp_path):
    store = RunStoreRepository(tmp_path / "runs.db")
    run_id = store.create_run(str(uuid4()), "plan", "arcmap")
    store.append_event(__import__("arcgis_automation.application_contracts", fromlist=["ApplicationEvent"]).ApplicationEvent(str(uuid4()), run_id, "RunAccepted", "2026-01-01T00:00:00Z", {}, 1, run_id))
    plan = ExecutionPlan(run_id, "buffer", "1.0", {}, "arcmap", "plan")
    assert ExecutionRuntime(FakeWorker(), ExecutionSupervisor(store)).execute(plan) == 2
    assert store.get_run(run_id)["status"] == "succeeded"


def test_execute_registers_run_and_unregisters_after(tmp_path):
    store = RunStoreRepository(tmp_path / "runs.db")
    run_id = store.create_run(str(uuid4()), "plan", "arcmap")
    worker = _ObservingWorker()
    runtime = ExecutionRuntime(worker, ExecutionSupervisor(store))
    worker.registry = runtime.registry
    plan = ExecutionPlan(run_id, "buffer", "1.0", {"output_path": str(tmp_path / "o.shp")}, "arcmap", "plan")
    assert runtime.execute(plan) == 1
    assert worker.seen is not None and worker.seen[1] == str(tmp_path / "o.shp")
    assert runtime.registry.get(run_id) is None


def test_cancel_run_cooperative_marks_run_cancelled(tmp_path):
    store = RunStoreRepository(tmp_path / "runs.db")
    run_id = store.create_run(str(uuid4()), "plan", "arcmap")
    worker = _CancellableWorker()
    supervisor = _RecordingSupervisor(store)
    runtime = ExecutionRuntime(worker, supervisor)
    plan = ExecutionPlan(run_id, "buffer", "1.0", {}, "arcmap", "plan")
    thread = threading.Thread(target=runtime.execute, args=(plan,))
    thread.start()
    try:
        with supervisor._lock:  # noqa: SLF001 - 同步用：等 RunStarted 已落 store
            started = list(supervisor.ingested)
        assert _wait_for(lambda: "STARTED" in supervisor.ingested), started
        assert runtime.cancel_run(run_id, grace_seconds=5) == "cancelled_cooperatively"
    finally:
        thread.join(5.0)
    assert thread.is_alive() is False
    assert store.get_run(run_id)["status"] == "cancelled"
    replay = store.replay_events(run_id)
    assert [event["event_type"] for event in replay] == [
        "RunAccepted", "RunStarted", "CancelAcknowledged", "Cleanup", "RunFinished"]
    assert replay[-1]["payload"] == {"status": "cancelled"}


def test_cancel_run_forced_after_grace_records_timeout_chain(tmp_path):
    store = RunStoreRepository(tmp_path / "runs.db")
    run_id = store.create_run(str(uuid4()), "plan", "arcmap")
    output_path = tmp_path / "partial.shp"
    output_path.write_bytes(b"partial")
    handle = _StubbornHandle()
    runtime = ExecutionRuntime(FakeWorker(), ExecutionSupervisor(store))
    runtime.registry.register(run_id, handle, str(output_path))
    try:
        assert runtime.cancel_run(run_id, grace_seconds=1) == "cancelled_forced"
    finally:
        runtime.registry.unregister(run_id)
    assert handle.killed is True
    assert handle.cancel_sequences == [1]
    assert os.path.exists(output_path) is False  # 部分輸出已清
    replay = store.replay_events(run_id)
    assert [event["event_type"] for event in replay] == ["Error", "RunFinished"]
    assert replay[0]["payload"] == {"normalized_error": "RUN_CANCEL_TIMEOUT",
                                    "forced": True, "grace_seconds": 1}
    assert replay[1]["payload"] == {"status": "cancelled"}
    assert [event["sequence"] for event in replay] == [1, 2]
    assert store.get_run(run_id)["status"] == "cancelled"


class _DeadHandle:
    """send_cancel 時程序已退出（正常收尾與取消的競態）：拋 WorkerProcessError；
    wait_finished/kill 記錄從未被呼叫。"""

    def __init__(self):
        self.wait_calls = 0
        self.kill_calls = 0

    def send_cancel(self, run_id, sequence):
        raise WorkerProcessError("worker is not running; cannot send cancel")

    def wait_finished(self, timeout_seconds):
        self.wait_calls += 1
        return False

    def kill(self):
        self.kill_calls += 1


def test_cancel_run_when_worker_already_exited_is_already_finished(tmp_path):
    store = RunStoreRepository(tmp_path / "runs.db")
    run_id = store.create_run(str(uuid4()), "plan", "arcmap")
    handle = _DeadHandle()
    runtime = ExecutionRuntime(FakeWorker(), ExecutionSupervisor(store))
    runtime.registry.register(run_id, handle, str(tmp_path / "o.shp"))
    try:
        assert runtime.cancel_run(run_id) == "already_finished"
    finally:
        runtime.registry.unregister(run_id)
    assert handle.wait_calls == 0 and handle.kill_calls == 0
    assert store.replay_events(run_id) == []  # 不補記任何事件


def test_forced_cancel_removes_output_family(tmp_path):
    """POC 5.4：強制取消後不留孤兒 sidecar（與 worker 端同一個家族定義）。"""
    store = RunStoreRepository(tmp_path / "runs.db")
    run_id = store.create_run(str(uuid4()), "plan", "arcmap")
    output_path = tmp_path / "partial.shp"
    stem = str(tmp_path / "partial")
    for suffix in (".shp", ".shx", ".dbf", ".prj", ".cpg"):
        Path(stem + suffix).write_bytes(b"partial")
    handle = _StubbornHandle()
    runtime = ExecutionRuntime(FakeWorker(), ExecutionSupervisor(store))
    runtime.registry.register(run_id, handle, str(output_path))
    try:
        assert runtime.cancel_run(run_id, grace_seconds=1) == "cancelled_forced"
    finally:
        runtime.registry.unregister(run_id)
    for suffix in (".shp", ".shx", ".dbf", ".prj", ".cpg"):
        assert os.path.exists(stem + suffix) is False


def test_cancel_run_unknown_run_is_not_active(tmp_path):
    runtime = ExecutionRuntime(FakeWorker(), ExecutionSupervisor(
        RunStoreRepository(tmp_path / "runs.db")))
    assert runtime.cancel_run(str(uuid4())) == "not_active"


class _NoTerminalWorker:
    """事件流中途結束卻沒有 FINISHED：取消落在 GP flush 窗口或 worker 半路死亡。

    真機上這會讓 run 永久停在 running，GUI 永遠顯示「取消中」（殭屍 run）。
    """

    def request(self, run_id, payload):
        return {"run_id": run_id, **payload}

    def run(self, request):
        yield _event("STARTED", request["run_id"], 2)
        yield _event("PROGRESS", request["run_id"], 3, {"completed": 0, "total": 1})


def _accepted(store, run_id):
    """先落一筆 RunAccepted（worker 的 sequence 從 2 起算）。"""
    from arcgis_automation.application_contracts import ApplicationEvent
    store.append_event(ApplicationEvent(
        str(uuid4()), run_id, "RunAccepted", "2026-01-01T00:00:00Z", {}, 1, run_id))


def test_execute_reconciles_missing_terminal_event(tmp_path):
    """事件流結束仍無終態 → 補寫 RunFinished{failed, reconciled}，不留殭屍 run。"""
    store = RunStoreRepository(tmp_path / "runs.db")
    run_id = store.create_run(str(uuid4()), "plan", "arcmap")
    _accepted(store, run_id)
    plan = ExecutionPlan(run_id, "buffer", "1.0", {}, "arcmap", "plan")
    ExecutionRuntime(_NoTerminalWorker(), ExecutionSupervisor(store)).execute(plan)
    replay = store.replay_events(run_id)
    assert replay[-1]["event_type"] == "RunFinished"
    assert replay[-1]["payload"] == {"status": "failed", "reconciled": True}
    assert store.get_run(run_id)["status"] == "failed"


def test_execute_keeps_worker_terminal_event_untouched(tmp_path):
    """worker 自己發了終態 → 補寫不得覆蓋（不重複寫 RunFinished）。"""
    store = RunStoreRepository(tmp_path / "runs.db")
    run_id = store.create_run(str(uuid4()), "plan", "arcmap")
    _accepted(store, run_id)
    plan = ExecutionPlan(run_id, "buffer", "1.0", {}, "arcmap", "plan")
    ExecutionRuntime(FakeWorker(), ExecutionSupervisor(store)).execute(plan)
    finished = [e for e in store.replay_events(run_id) if e["event_type"] == "RunFinished"]
    assert len(finished) == 1
    assert finished[0]["payload"] == {"status": "succeeded"}
