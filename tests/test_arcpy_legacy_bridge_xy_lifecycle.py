"""Legacy bridge 的 Excel → CSV 暫存檔生命週期回歸測試。"""
from __future__ import annotations

from pathlib import Path
from unittest import mock

import pytest

from arcgis_automation.adapters.arcpy_legacy_bridge_adapter import (
    ArcMapLegacyBridgeAdapter,
    BridgeError,
    BridgeTimeoutError,
)
from arcgis_automation.jobs_store import ADAPTER_ARCPY_LEGACY, JobsStore
from arcgis_automation.mcp_tools import MCPTools
from arcgis_automation.mcp_tools import NoPendingChangeError


def _make_workbook(tmp_path: Path) -> Path:
    openpyxl = pytest.importorskip("openpyxl")
    workbook_path = tmp_path / "coordinates.xlsx"
    workbook = openpyxl.Workbook()
    worksheet = workbook.active
    worksheet.title = "Sheet1"
    worksheet.append(["x", "y"])
    worksheet.append([121.5, 25.05])
    workbook.save(workbook_path)
    return workbook_path


def _change_spec(workbook_path: Path) -> dict[str, object]:
    return {
        "action": "add_xy_table",
        "layer": "points",
        "data_path": str(workbook_path) + "\\Sheet1$",
        "x_field": "x",
        "y_field": "y",
        "spatial_reference": 4326,
    }


def _worker_response(*, success: bool = True) -> dict[str, object]:
    return {
        "success": success,
        "diff_summary": "xy table",
        "unsupported_options": [] if success else ["xy_table"],
    }


def test_excel_csv_survives_propose_until_confirm_then_is_cleaned(tmp_path):
    workbook_path = _make_workbook(tmp_path)
    adapter = ArcMapLegacyBridgeAdapter(python27_exe="C:\\fake\\python.exe")

    prepared = adapter.preprocess_change_spec(_change_spec(workbook_path))
    csv_path = Path(prepared["data_path"])
    assert csv_path.exists()
    assert csv_path.parent.name.startswith("arcgis_xypoint_")

    with mock.patch.object(
        adapter,
        "_call",
        side_effect=[_worker_response(), {"success": True, "unsupported_options": []}],
    ) as call:
        proposed = adapter.propose_change("C:\\proj\\a.mxd", prepared, "C:\\tmp\\preview.png")
        assert proposed["success"] is True
        assert csv_path.exists()

        committed = adapter.confirm_commit("C:\\proj\\a.mxd", prepared)

    assert committed["success"] is True
    assert not csv_path.parent.exists()
    assert call.call_count == 2
    propose_request = call.call_args_list[0].args
    confirm_request = call.call_args_list[1].args
    assert propose_request[0] == "propose_change"
    assert confirm_request[0] == "confirm_commit"
    assert propose_request[1]["change_spec"]["data_path"] == str(csv_path)
    assert confirm_request[1]["change_spec"]["data_path"] == str(csv_path)


def test_propose_failure_cleans_excel_csv(tmp_path):
    workbook_path = _make_workbook(tmp_path)
    adapter = ArcMapLegacyBridgeAdapter(python27_exe="C:\\fake\\python.exe")
    prepared = adapter.preprocess_change_spec(_change_spec(workbook_path))
    temp_dir = Path(prepared["data_path"]).parent

    with mock.patch.object(adapter, "_call", return_value=_worker_response(success=False)):
        result = adapter.propose_change("C:\\proj\\a.mxd", prepared, "C:\\tmp\\preview.png")

    assert result["success"] is False
    assert not temp_dir.exists()


def test_confirm_failure_cleans_excel_csv(tmp_path):
    workbook_path = _make_workbook(tmp_path)
    adapter = ArcMapLegacyBridgeAdapter(python27_exe="C:\\fake\\python.exe")
    prepared = adapter.preprocess_change_spec(_change_spec(workbook_path))
    temp_dir = Path(prepared["data_path"]).parent

    with mock.patch.object(
        adapter, "_call", return_value={"success": False, "unsupported_options": ["xy_table"]}
    ):
        result = adapter.confirm_commit("C:\\proj\\a.mxd", prepared)

    assert result["success"] is False
    assert not temp_dir.exists()


def test_confirm_bridge_error_cleans_excel_csv(tmp_path):
    workbook_path = _make_workbook(tmp_path)
    adapter = ArcMapLegacyBridgeAdapter(python27_exe="C:\\fake\\python.exe")
    prepared = adapter.preprocess_change_spec(_change_spec(workbook_path))
    temp_dir = Path(prepared["data_path"]).parent

    with mock.patch.object(adapter, "_call", side_effect=BridgeError("worker failed")):
        with pytest.raises(BridgeError):
            adapter.confirm_commit("C:\\proj\\a.mxd", prepared)

    assert not temp_dir.exists()


def test_confirm_timeout_keeps_csv_for_uncertain_worker_state(tmp_path):
    workbook_path = _make_workbook(tmp_path)
    adapter = ArcMapLegacyBridgeAdapter(python27_exe="C:\\fake\\python.exe")
    prepared = adapter.preprocess_change_spec(_change_spec(workbook_path))
    temp_dir = Path(prepared["data_path"]).parent

    with mock.patch.object(adapter, "_call", side_effect=BridgeTimeoutError("timeout")):
        with pytest.raises(BridgeTimeoutError):
            adapter.confirm_commit("C:\\proj\\a.mxd", prepared)

    assert temp_dir.exists()
    adapter.cleanup_change_spec(prepared)
    assert not temp_dir.exists()


def test_staging_csv_lands_inside_workspace_root(tmp_path, monkeypatch):
    """KF-025：暫存 CSV 必須落在政策根內，否則 worker 邊界會拒絕它。"""
    monkeypatch.setenv("ARCGIS_WORKSPACE_ROOT", str(tmp_path))
    workbook_path = _make_workbook(tmp_path)
    adapter = ArcMapLegacyBridgeAdapter(python27_exe="C:\\fake\\python.exe")

    prepared = adapter.preprocess_change_spec(_change_spec(workbook_path))
    csv_path = Path(prepared["data_path"]).resolve()

    assert csv_path.exists()
    root = Path(tmp_path).resolve()
    assert csv_path.parent.name.startswith("arcgis_xypoint_")
    assert csv_path.parent.parent == root
    adapter.cleanup_change_spec(prepared)
    assert not csv_path.parent.exists()


def test_cleanup_removes_prefixed_dir_inside_workspace_root(tmp_path, monkeypatch):
    monkeypatch.setenv("ARCGIS_WORKSPACE_ROOT", str(tmp_path))
    from arcgis_automation.adapters.arcpy_legacy_bridge_temp import cleanup_change_spec

    staging = tmp_path / "arcgis_xypoint_abc123"
    staging.mkdir()
    cleanup_change_spec({"_arcgis_bridge_temp_dir": str(staging)})
    assert not staging.exists()


def test_cleanup_leaves_non_prefixed_directory(tmp_path, monkeypatch):
    """安全護欄：名稱不帶 arcgis_xypoint_ 前綴的目錄一律不動。"""
    monkeypatch.setenv("ARCGIS_WORKSPACE_ROOT", str(tmp_path))
    from arcgis_automation.adapters.arcpy_legacy_bridge_temp import cleanup_change_spec

    keep = tmp_path / "user_data"
    keep.mkdir()
    (keep / "f.txt").write_text("x", encoding="utf-8")
    cleanup_change_spec({"_arcgis_bridge_temp_dir": str(keep)})
    assert (keep / "f.txt").exists()


def test_xls_is_left_for_legacy_worker_instead_of_openpyxl(tmp_path, monkeypatch):
    """舊式 .xls 由 ArcMap worker 處理，不應送進只支援 OOXML 的 openpyxl。"""
    workbook_path = tmp_path / "coordinates.xls"
    workbook_path.write_bytes(b"legacy BIFF placeholder")
    adapter = ArcMapLegacyBridgeAdapter(python27_exe="C:\\fake\\python.exe")
    openpyxl_module = mock.Mock()
    monkeypatch.setattr(
        "arcgis_automation.adapters.arcpy_legacy_bridge_adapter.openpyxl",
        openpyxl_module,
    )

    data_path = str(workbook_path) + "\\Sheet1$"
    prepared = adapter.preprocess_change_spec(_change_spec(workbook_path))

    assert prepared["data_path"] == data_path
    openpyxl_module.load_workbook.assert_not_called()


def test_repeated_mcp_propose_cleans_replaced_csv_only_after_new_proposal_succeeds(tmp_path):
    workbook_path = _make_workbook(tmp_path)
    adapter = ArcMapLegacyBridgeAdapter(python27_exe="C:\\fake\\python.exe")
    store = JobsStore(tmp_path / "jobs.db")
    tools = MCPTools(
        store=store,
        adapters={ADAPTER_ARCPY_LEGACY: adapter},
        preview_dir=tmp_path / "previews",
    )
    job_id = store.create_job("C:\\proj\\a.mxd", ADAPTER_ARCPY_LEGACY, {})

    with mock.patch.object(
        adapter,
        "_call",
        side_effect=[_worker_response(), _worker_response(), {"success": True}],
    ):
        first = tools.propose_change(job_id, _change_spec(workbook_path))
        first_spec = store.get_pending_change(job_id)["change_spec"]
        first_dir = Path(first_spec["data_path"]).parent
        assert first_dir.exists()

        second = tools.propose_change(job_id, _change_spec(workbook_path))
        second_spec = store.get_pending_change(job_id)["change_spec"]
        second_dir = Path(second_spec["data_path"]).parent

        assert second["change_token"] != first["change_token"]
        assert not first_dir.exists()
        assert second_dir.exists()

        tools.confirm_commit(job_id, second["change_token"])

    assert not second_dir.exists()


def test_record_revision_failure_clears_pending_and_blocks_unsafe_retry(tmp_path):
    """ArcGIS 已提交但稽核寫入失敗時，不能保留可重複套用的 token。"""
    workbook_path = _make_workbook(tmp_path)
    adapter = ArcMapLegacyBridgeAdapter(python27_exe="C:\\fake\\python.exe")
    store = JobsStore(tmp_path / "jobs.db")
    tools = MCPTools(
        store=store,
        adapters={ADAPTER_ARCPY_LEGACY: adapter},
        preview_dir=tmp_path / "previews",
    )
    job_id = store.create_job("C:\\proj\\a.mxd", ADAPTER_ARCPY_LEGACY, {})

    with mock.patch.object(
        adapter,
        "_call",
        side_effect=[_worker_response(), _worker_response()],
    ) as call:
        proposed = tools.propose_change(job_id, _change_spec(workbook_path))
        with mock.patch.object(store, "record_revision", side_effect=RuntimeError("db down")):
            with pytest.raises(RuntimeError, match="已套用.*稽核記錄失敗"):
                tools.confirm_commit(job_id, proposed["change_token"])

        assert store.get_pending_change(job_id) is None
        with pytest.raises(NoPendingChangeError):
            tools.confirm_commit(job_id, proposed["change_token"])

    assert call.call_count == 2
