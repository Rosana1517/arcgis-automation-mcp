# -*- coding: utf-8 -*-
"""KF-012：BufferOrchestrator——v2.5 契約層垂直切片的編排入口。

釘樁三件事：preview 零副作用（不建 run）、execute 走完整鏈（核准閘 →
durable RunAccepted → runtime 事件 → terminal 狀態）、閘門失敗自然拋錯
（digest 不符／approved_by 空／沒預覽過）。cancel 只驗證轉發——三路徑語義
由 test_execution_runtime.py 覆蓋。
"""
from __future__ import annotations

from uuid import uuid4

import pytest

from arcgis_automation.application_service import ToolValidationError
from arcgis_automation.buffer_orchestrator import BufferOrchestrator
from arcgis_automation.contracts import CapabilityProfile
from arcgis_automation.execution_runtime import ExecutionRuntime
from arcgis_automation.execution_service import ExecutionValidationError, ToolExecutionService
from arcgis_automation.execution_supervisor import ExecutionSupervisor
from arcgis_automation.run_store import RunStoreRepository
from arcgis_automation.tool_registry import ToolRegistry

_ARGUMENTS = {"input_layer": "roads", "output_path": "out.shp",
              "distance": {"value": 500, "unit": "meter"}}


class _FakeWorker:
    """完整事件鏈的合作型 worker；sequence 接在 store 的 RunAccepted(1) 之後。"""

    def request(self, run_id, payload):
        return {"run_id": run_id, **payload}

    def run(self, request):
        run_id, start = request["run_id"], request["start_sequence"]
        for sequence, event_type, payload in [
            (start, "ACCEPTED", {}),
            (start + 1, "STARTED", {}),
            (start + 2, "PROGRESS", {"kind": "STEP_BASED", "completed": 0, "total": 1}),
            (start + 3, "RESULT", {"outputs": [{"path": _ARGUMENTS["output_path"]}]}),
            (start + 4, "FINISHED", {"status": "succeeded"}),
        ]:
            yield {"protocol_version": "1.0", "event_type": event_type,
                   "run_id": run_id, "sequence": sequence, "payload": payload}


class _StubHandle:
    """cancel 轉發測試用：send_cancel 後合作收尾。"""

    def __init__(self):
        self.sequence = None

    def send_cancel(self, run_id, sequence):
        self.sequence = sequence

    def wait_finished(self, timeout_seconds):
        return True

    @property
    def finished(self):
        return True

    @property
    def finished_status(self):
        return "cancelled"  # KF-033：合作收尾，不是正常成功


def _orchestrator(tmp_path, worker=None):
    store = RunStoreRepository(tmp_path / "runs.db")
    profile = CapabilityProfile(backend="arcmap", status="ready", arcpy_available=True)
    registry = ToolRegistry()
    service = ToolExecutionService(registry, store, profile)
    runtime = ExecutionRuntime(worker or _FakeWorker(), ExecutionSupervisor(store))
    return BufferOrchestrator(registry, profile, service, runtime, store), store, runtime


def _run_count(store) -> int:
    """store 沒有 list API；用同一條 transaction 通道數 runs 列——
    preview「沒有建 run」的鐵證。"""
    with store._transaction() as connection:  # noqa: SLF001 - 測試專用斷言輔助
        return connection.execute("SELECT COUNT(*) FROM runs").fetchone()[0]


def test_preview_passes_and_creates_no_run(tmp_path):
    orchestrator, store, _ = _orchestrator(tmp_path)
    result = orchestrator.preview(_ARGUMENTS)
    assert set(result) == {"digest", "arguments"}
    assert result["arguments"] == _ARGUMENTS
    assert result["digest"]
    assert _run_count(store) == 0


def test_preview_missing_required_argument_raises_tool_validation_error(tmp_path):
    orchestrator, _, _ = _orchestrator(tmp_path)
    with pytest.raises(ToolValidationError, match="missing required argument"):
        orchestrator.preview({"input_layer": "roads"})


def test_execute_runs_full_chain_and_persists_events(tmp_path):
    orchestrator, store, _ = _orchestrator(tmp_path)
    digest = orchestrator.preview(_ARGUMENTS)["digest"]
    result = orchestrator.execute(_ARGUMENTS, approved_by="tester", preview_digest=digest)
    assert result["run_id"]
    assert result["status"] == "succeeded"
    assert result["terminal"] == "succeeded"
    assert result["event_count"] == 5  # runtime ingest 的 worker 事件數
    replay = store.replay_events(result["run_id"])
    # 兩個 RunAccepted：「durable 核准接受」(seq 1，service.accept 寫) 與
    # 「worker 傳輸確認」(seq 2，runtime ingest)——序列真實樣貌。
    assert [event["event_type"] for event in replay] == [
        "RunAccepted", "RunAccepted", "RunStarted", "Progress", "Result", "RunFinished"]
    assert [event["sequence"] for event in replay] == [1, 2, 3, 4, 5, 6]
    assert replay[-1]["payload"] == {"status": "succeeded"}


def test_execute_without_matching_pending_preview_is_rejected(tmp_path):
    orchestrator, store, _ = _orchestrator(tmp_path)
    with pytest.raises(ExecutionValidationError, match="pending preview"):
        orchestrator.execute(_ARGUMENTS, approved_by="tester", preview_digest="deadbeef")
    assert _run_count(store) == 0


def test_execute_with_arguments_differing_from_preview_is_rejected(tmp_path):
    """同一個 digest 配不同 arguments：不得放行（執行的是預覽過的那份）。"""
    orchestrator, store, _ = _orchestrator(tmp_path)
    digest = orchestrator.preview(_ARGUMENTS)["digest"]
    tampered = dict(_ARGUMENTS, output_path="other.shp")
    with pytest.raises(ExecutionValidationError, match="do not match"):
        orchestrator.execute(tampered, approved_by="tester", preview_digest=digest)
    assert _run_count(store) == 0


def test_execute_with_empty_approved_by_is_rejected(tmp_path):
    orchestrator, _, _ = _orchestrator(tmp_path)
    digest = orchestrator.preview(_ARGUMENTS)["digest"]
    with pytest.raises(ExecutionValidationError, match="approved_by"):
        orchestrator.execute(_ARGUMENTS, approved_by="", preview_digest=digest)


def test_cancel_forwards_to_runtime_registry(tmp_path):
    orchestrator, _, runtime = _orchestrator(tmp_path)
    handle = _StubHandle()
    run_id = str(uuid4())
    runtime.registry.register(run_id, handle, None)
    try:
        assert orchestrator.cancel(run_id, grace_seconds=5) == "cancelled_cooperatively"
        assert handle.sequence == 1
    finally:
        runtime.registry.unregister(run_id)


def test_cancel_unknown_run_is_not_active(tmp_path):
    orchestrator, _, _ = _orchestrator(tmp_path)
    assert orchestrator.cancel(str(uuid4())) == "not_active"
