# -*- coding: utf-8 -*-
"""驗證 errors.py 的分類系統真的接上生產路徑，不是只有 mock 測試撐著。

2026-09-18 code review 抓到：SPEC 11 的五個分類例外（LicensingError／
GeoprocessingError／LLMPlanningError／AdapterError／ProjectNotFoundError）在
tests/test_real_flow_error_classification.py 裡全部靠 mock 直接餵給
mcp_tools，src/ 底下沒有任何 adapter／LLM client 真正 raise 過這些類別，
real_flow_core.py 的具名 except 分支形同死碼。這裡改用真正的生產類別
（arcpy_pro_data_sources 的 ProjectNotFoundError、bridge adapter 的
BridgeError、LLM client 的 LLMRequestError 等）驗證 issubclass 關係，
以及 run_flow 面對「真的從生產程式碼拋出的例外」時分類是否正確落地。
"""
from __future__ import annotations

from unittest import mock

import pytest

from arcgis_automation.adapters.arcpy_legacy_bridge_adapter import ArcMapLegacyBridgeAdapter, BridgeError, BridgeTimeoutError
from arcgis_automation.adapters.arcpy_pro_adapter import (
    LayerNotFoundError,
    LayoutNotFoundError,
    RasterCalibrateError,
    SpatialReferenceRequiredError,
    UnsupportedActionError,
)
from arcgis_automation.adapters.arcpy_pro_data_sources import resolve_add_layer_source
from arcgis_automation.errors import AdapterError, GeoprocessingError, LLMPlanningError, ProjectNotFoundError
from arcgis_automation.llm_clients.gis_analyst_client import GISRequestError, GISResponseParseError
from arcgis_automation.llm_clients.openai_compatible_client import LLMRequestError, LLMResponseParseError
from real_flow_core import FlowOutcome, run_flow


@pytest.mark.parametrize(
    "cls",
    [
        UnsupportedActionError, LayerNotFoundError, LayoutNotFoundError,
        SpatialReferenceRequiredError, RasterCalibrateError,
        BridgeError, BridgeTimeoutError,
    ],
)
def test_pro_and_bridge_errors_classify_as_adapter_error(cls: type[Exception]) -> None:
    assert issubclass(cls, AdapterError)


@pytest.mark.parametrize(
    "cls", [GISRequestError, GISResponseParseError, LLMRequestError, LLMResponseParseError]
)
def test_llm_client_errors_classify_as_llm_planning_error(cls: type[Exception]) -> None:
    assert issubclass(cls, LLMPlanningError)


def test_resolve_add_layer_source_missing_path_raises_classified_error(tmp_path) -> None:
    """真正呼叫 Pro 的路徑解析邏輯（不是 mock），確認拋出的是分類過的例外。"""
    missing = str(tmp_path / "does_not_exist.lyr")
    with pytest.raises(FileNotFoundError) as exc_info:
        resolve_add_layer_source(mock.Mock(), missing)
    exc = exc_info.value
    assert isinstance(exc, ProjectNotFoundError)
    assert isinstance(exc, IOError)  # 舊契約：呼叫端可能仍用 IOError 接
    assert exc.severity == "SEV4"
    assert exc.user_hint


def test_run_flow_gives_real_hint_for_real_project_not_found_error(tmp_path, monkeypatch) -> None:
    """用生產程式碼真正會拋出的例外（不是手刻的假類別）餵進 run_flow，
    確認 except ProjectNotFoundError 分支真的命中、印出 user_hint。"""
    monkeypatch.setenv("ARCGIS_TEST_MODE", "1")

    fake_intake = mock.Mock()
    fake_intake.analyze_requirement.return_value = {"layers_needed": []}
    fake_intake.start_new_job.return_value = "job-1"
    fake_intake.plan_operations.return_value = [{"action": "add_layer", "source": "/any/layer.lyr"}]

    fake_mcp_tools = mock.Mock()
    fake_mcp_tools.read_state.return_value = {"layers": []}
    fake_mcp_tools.propose_change.side_effect = ProjectNotFoundError("add_layer 的 data_path 不存在：/no/such/file.lyr")

    env = mock.Mock()
    env.adapter_used = "arcpy_pro"
    env.python_exe = "C:\\fake\\python.exe"

    logs: list[str] = []
    with mock.patch(
        "arcgis_automation.composition_root.engine_router.detect_environment", return_value=env
    ), mock.patch(
        "arcgis_automation.composition_root.build_requirement_intake", return_value=fake_intake
    ), mock.patch(
        "arcgis_automation.composition_root.build_mcp_tools", return_value=fake_mcp_tools
    ):
        outcome = run_flow(
            str(tmp_path / "proj.aprx"), "測試需求", None, log=logs.append, skip_license_check=True
        )

    assert outcome == FlowOutcome.PARTIAL
    joined = "\n".join(logs)
    assert "檔案不存在" in joined
    assert "請確認 .mxd / .aprx 路徑正確" in joined


def test_legacy_worker_ioerror_gets_classified_as_project_not_found() -> None:
    """2026-09-18 已知問題 #6：legacy worker 回傳 IOError（arcpy_legacy_data_sources
    用來報資料檔不存在）應被分類成 ProjectNotFoundError（SEV4），讓 run_flow 的
    except ProjectNotFoundError 分支能正確印出 user_hint，而不是被 BridgeError
    （SEV3）吞掉只剩 generic 「Unknown error」。"""
    import json as _json
    import subprocess as _subprocess

    error_response = _json.dumps({
        "ok": False,
        "error_type": "IOError",
        "error_message": "add_layer 的 data_path 不存在：/no/such/layer.lyr",
        "traceback": "...",
    }).encode("utf-8")

    def _fake_completed(stdout: bytes, stderr: bytes = b"") -> _subprocess.CompletedProcess:
        return _subprocess.CompletedProcess(args=["fake"], returncode=0, stdout=stdout, stderr=stderr)

    with mock.patch(
        "arcgis_automation.adapters.arcpy_legacy_bridge_adapter.subprocess.run",
        return_value=_fake_completed(error_response),
    ):
        adapter = ArcMapLegacyBridgeAdapter(python27_exe="C:\\fake\\python.exe")
        with pytest.raises(ProjectNotFoundError) as exc_info:
            adapter.propose_change("C:\\proj\\a.mxd", {"action": "add_layer"}, "C:\\tmp\\p.png")
    exc = exc_info.value
    assert isinstance(exc, IOError)      # 舊契約
    assert isinstance(exc, ProjectNotFoundError)
    assert exc.severity == "SEV4"
    assert "SEV4" in exc.user_hint or "檔案" in exc.user_hint


def test_legacy_worker_gp_error_gets_classified_as_geoprocessing_error() -> None:
    """legacy worker 回傳 GeoprocessingError（arcpy.ExecuteError）應被分類成
    GeoprocessingError（SEV2），讓 run_flow 的 except 分支印出 user_hint，
    而不是被 BridgeError（SEV3）吞掉。"""
    import json as _json
    import subprocess as _subprocess

    error_response = _json.dumps({
        "ok": False,
        "error_type": "GeoprocessingError",
        "error_message": "ERROR 000840: 工具無法執行。",
        "traceback": "...",
    }).encode("utf-8")

    def _fake_completed(stdout: bytes, stderr: bytes = b"") -> _subprocess.CompletedProcess:
        return _subprocess.CompletedProcess(args=["fake"], returncode=0, stdout=stdout, stderr=stderr)

    with mock.patch(
        "arcgis_automation.adapters.arcpy_legacy_bridge_adapter.subprocess.run",
        return_value=_fake_completed(error_response),
    ):
        adapter = ArcMapLegacyBridgeAdapter(python27_exe="C:\\fake\\python.exe")
        with pytest.raises(GeoprocessingError) as exc_info:
            adapter.propose_change("C:\\proj\\a.mxd", {"action": "add_layer"}, "C:\\tmp\\p.png")
    exc = exc_info.value
    assert isinstance(exc, GeoprocessingError)
    assert exc.severity == "SEV2"
    assert "SEV2" in exc.user_hint or "GP" in exc.user_hint or "參數" in exc.user_hint
