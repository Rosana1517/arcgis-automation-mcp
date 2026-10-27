# -*- coding: utf-8 -*-
"""QgisWorker 的事件協定與取消語義（P1-1 的引擎側單元測試）。

不打真機：adapter 以替身注入，只驗「事件流形狀」與「錯誤正規化」——真機
證據在 tests/realmachine_gui_qgis_e2e.py。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from arcgis_automation import qgis_worker  # noqa: E402
from arcgis_automation.adapters.qgis_geoprocessing import QgisBackendError  # noqa: E402
from arcgis_automation.distance_contract import DistanceError  # noqa: E402
from arcgis_automation.qgis_worker import QgisWorker  # noqa: E402
from arcgis_automation.workspace_paths import WorkspaceBoundaryError  # noqa: E402


class _FakeAdapter:
    """只實作 confirm_commit；記錄被呼叫的 change_spec，可指定拋哪種例外。"""

    def __init__(self, raises: Exception | None = None) -> None:
        self.calls: list[tuple] = []
        self._raises = raises

    def confirm_commit(self, project_path, change_spec):
        self.calls.append((project_path, change_spec))
        if self._raises is not None:
            raise self._raises
        return {"success": True, "diff_summary": "buffer -> out.shp"}


@pytest.fixture(autouse=True)
def _fast_cancel_window(monkeypatch):
    """取消窗口 0.3s → 0.01s：語義不變，測試不必等。"""
    monkeypatch.setattr(qgis_worker, "_CANCEL_ACK_WINDOW_SECONDS", 0.01)


def _request(tmp_path, drop_argument: str | None = None, **overrides) -> bytes:
    arguments = {
        "input_layer": str(tmp_path / "in.shp"),
        "output_path": str(tmp_path / "out.shp"),
        "distance": {"value": 300, "unit": "meter"},
    }
    arguments.update(overrides.pop("arguments", {}))
    if drop_argument:
        arguments.pop(drop_argument)
    payload = {"tool_id": "buffer", "arguments": arguments, "start_sequence": 1}
    payload.update(overrides)
    return QgisWorker.request("run-1", payload)


def _types(events) -> list[str]:
    return [e["event_type"] for e in events]


def test_success_event_stream(tmp_path):
    worker = QgisWorker(adapter=_FakeAdapter())
    events = list(worker.run(_request(tmp_path)))
    assert _types(events) == ["ACCEPTED", "STARTED", "PROGRESS", "RESULT", "FINISHED"]
    assert events[0]["sequence"] == 1 and events[-1]["sequence"] == 5
    assert events[3]["payload"]["outputs"][0]["path"].endswith("out.shp")
    assert events[-1]["payload"]["status"] == "succeeded"
    assert worker.finished is True and worker.finished_status == "succeeded"
    # 協定版本與 run_id 每一筆都要帶（supervisor 依此灌進 store）
    assert {e["protocol_version"] for e in events} == {"1.0"}
    assert {e["run_id"] for e in events} == {"run-1"}


def test_change_spec_is_mapped_from_gui_arguments(tmp_path):
    adapter = _FakeAdapter()
    list(QgisWorker(adapter=adapter).run(_request(tmp_path)))
    project_path, spec = adapter.calls[0]
    assert project_path == ""
    assert spec["action"] == "buffer"
    assert spec["input_layer"].endswith("in.shp")
    assert spec["distance"] == {"value": 300, "unit": "meter"}


def test_project_path_is_passed_through(tmp_path):
    adapter = _FakeAdapter()
    request = _request(tmp_path, arguments={"project_path": str(tmp_path / "p.qgs")})
    list(QgisWorker(adapter=adapter).run(request))
    assert adapter.calls[0][0].endswith("p.qgs")


@pytest.mark.parametrize("tool_id", ["kml_export", "clip", "add_layer"])
def test_unsupported_tool_fails_closed(tmp_path, tool_id):
    events = list(QgisWorker(adapter=_FakeAdapter()).run(_request(tmp_path, tool_id=tool_id)))
    assert _types(events) == ["ACCEPTED", "ERROR", "FINISHED"]
    assert events[1]["payload"]["normalized_error"] == "UNSUPPORTED_TOOL"
    assert events[-1]["payload"]["status"] == "failed"


@pytest.mark.parametrize("missing", ["input_layer", "output_path", "distance"])
def test_missing_argument_is_validation_failed(tmp_path, missing):
    request = _request(tmp_path, drop_argument=missing)
    events = list(QgisWorker(adapter=_FakeAdapter()).run(request))
    assert events[1]["payload"]["normalized_error"] == "VALIDATION_FAILED"


def test_output_exists_is_rejected_before_execution(tmp_path):
    out = tmp_path / "out.shp"
    out.write_text("x", encoding="utf-8")
    adapter = _FakeAdapter()
    events = list(QgisWorker(adapter=adapter).run(_request(tmp_path)))
    assert events[1]["payload"]["normalized_error"] == "OUTPUT_EXISTS"
    assert adapter.calls == []          # 零副作用：adapter 根本沒被呼叫


def test_backend_error_is_normalized(tmp_path):
    events = list(QgisWorker(adapter=_FakeAdapter(raises=QgisBackendError("boom")))
                  .run(_request(tmp_path)))
    assert events[3]["payload"]["normalized_error"] == "QGIS_EXECUTION_ERROR"
    assert "boom" in events[3]["payload"]["raw_error"]
    assert events[-1]["payload"]["status"] == "failed"


def test_boundary_error_is_normalized(tmp_path):
    error = WorkspaceBoundaryError("outside_workspace", str(tmp_path / "x.shp"),
                                   "output_path")
    events = list(QgisWorker(adapter=_FakeAdapter(raises=error)).run(_request(tmp_path)))
    assert events[3]["payload"]["normalized_error"] == "OUTPUT_PATH_OUTSIDE_WORKSPACE"


def test_boundary_root_unset_is_normalized(tmp_path):
    error = WorkspaceBoundaryError("root_unset", str(tmp_path / "x.shp"), "output_path")
    events = list(QgisWorker(adapter=_FakeAdapter(raises=error)).run(_request(tmp_path)))
    assert events[3]["payload"]["normalized_error"] == "WORKSPACE_ROOT_UNSET"


def test_distance_error_is_normalized(tmp_path):
    error = DistanceError("invalid_unit", 300, "furlong")
    events = list(QgisWorker(adapter=_FakeAdapter(raises=error)).run(_request(tmp_path)))
    assert events[3]["payload"]["normalized_error"] == "INVALID_DISTANCE_UNIT"


def test_cancel_before_execution_cleans_nothing(tmp_path):
    """執行前檢查點：取消已到就什麼都不做（adapter 零呼叫）。"""
    adapter = _FakeAdapter()
    worker = QgisWorker(adapter=adapter)
    calls = {"n": 0}

    def _first_checkpoint_only():
        calls["n"] += 1
        return calls["n"] == 1          # 只有執行前那個檢查點回報取消

    worker._await_cancel = _first_checkpoint_only
    events = list(worker.run(_request(tmp_path)))
    assert _types(events) == ["ACCEPTED", "CANCEL_ACK", "CLEANUP", "FINISHED"]
    assert events[2]["payload"]["status"] == "nothing_to_clean"
    assert events[-1]["payload"]["status"] == "cancelled"
    assert adapter.calls == []


def test_cancel_after_execution_discards_output_family(tmp_path):
    """qgis_process 阻塞中無法中斷：取消在執行「期間」抵達，返回後的檢查點
    必須刪掉整個 shapefile 家族並收尾 cancelled（與 arcpy worker 同語義）。"""
    holder: dict = {}

    class _Writer(_FakeAdapter):
        def confirm_commit(self, project_path, change_spec):
            for ext in (".shp", ".dbf", ".shx", ".prj"):
                Path(change_spec["output_path"]).with_suffix(ext).write_text(
                    "x", encoding="utf-8")
            holder["worker"]._cancel.set()      # 取消在「GP 執行中」抵達
            return {"success": True, "diff_summary": "ok"}

    worker = QgisWorker(adapter=_Writer())
    holder["worker"] = worker
    events = list(worker.run(_request(tmp_path)))
    assert _types(events)[-3:] == ["CANCEL_ACK", "CLEANUP", "FINISHED"]
    assert events[-2]["payload"]["status"] == "cleaned"
    assert events[-1]["payload"]["status"] == "cancelled"
    assert not os.path.exists(str(tmp_path / "out.shp"))
    assert not os.path.exists(str(tmp_path / "out.dbf"))


def test_send_cancel_without_active_run_raises():
    from arcgis_automation.worker_process import WorkerProcessError

    with pytest.raises(WorkerProcessError):
        QgisWorker(adapter=_FakeAdapter()).send_cancel("run-1", 1)
