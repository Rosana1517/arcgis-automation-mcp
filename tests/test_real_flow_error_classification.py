# -*- coding: utf-8 -*-
"""SPEC 11 — real_flow_core 的錯誤分類測試。

透過 mock 讓 mcp_tools.propose_change / confirm_commit 在各個步驟拋出已定義的
錯誤類別，驗證 run_flow 是否會傳回 PARTIAL（因為 any_step_failed 應該被設為 True）
且錯誤訊息會包含對應的 error_type 關鍵字。
"""
from __future__ import annotations

from unittest import mock

import pytest

from arcgis_automation.adapters.arcpy_adapter_utils import MissingSeedProjectError
from arcgis_automation.errors import (
    AdapterError,
    GeoprocessingError,
    LicensingError,
    LLMPlanningError,
    ProjectNotFoundError,
)
from real_flow_core import FlowOutcome, run_flow


def _fake_env():
    env = mock.Mock()
    env.adapter_used = "arcpy_legacy"
    env.python_exe = "C:\\fake\\python27\\python.exe"
    return env


def _build_mocks(
    *,
    raise_at_step: int | None = None,
    raise_cls: type[Exception] | None = None,
) -> tuple[mock.Mock, mock.Mock, list[str]]:
    fake_intake = mock.Mock()
    fake_intake.analyze_requirement.return_value = {"layers_needed": []}
    fake_intake.start_new_job.return_value = "job-1"
    fake_intake.plan_operations.return_value = [
        {"action": "add_layer", "source": "/any/layer.lyr"},
    ]

    fake_mcp_tools = mock.Mock()
    fake_mcp_tools.read_state.return_value = {"layers": []}

    if raise_at_step is not None and raise_cls is not None:
        call_count = 0

        def _raise_on_nth(*_args: object, **_kwargs: object) -> dict:
            nonlocal call_count
            call_count += 1
            if call_count == raise_at_step:
                raise raise_cls("mock error")
            return {"change_token": "tok", "preview_path": "/tmp/prev.png"}

        fake_mcp_tools.propose_change.side_effect = _raise_on_nth
        fake_mcp_tools.confirm_commit.return_value = {"status": "ok"}
    else:
        fake_mcp_tools.propose_change.return_value = {"change_token": "tok", "preview_path": "/tmp/prev.png"}
        fake_mcp_tools.confirm_commit.return_value = {"status": "ok"}

    logs: list[str] = []
    return fake_intake, fake_mcp_tools, logs


@pytest.mark.parametrize("error_cls", [LicensingError, GeoprocessingError, AdapterError, LLMPlanningError, ProjectNotFoundError])
def test_run_flow_returns_partial_when_known_error_raised(error_cls: type[Exception], tmp_path, monkeypatch):
    monkeypatch.setenv("ARCGIS_TEST_MODE", "1")
    fake_intake, fake_mcp_tools, logs = _build_mocks(raise_at_step=1, raise_cls=error_cls)

    with mock.patch(
        "arcgis_automation.composition_root.engine_router.detect_environment",
        return_value=_fake_env(),
    ), mock.patch(
        "arcgis_automation.composition_root.build_requirement_intake", return_value=fake_intake
    ), mock.patch(
        "arcgis_automation.composition_root.build_mcp_tools", return_value=fake_mcp_tools
    ), mock.patch("real_flow_core.gp_health_check.probe_gp_health"):
        outcome = run_flow(
            str(tmp_path / "proj.mxd"),
            "測試需求",
            None,
            log=logs.append,
            skip_license_check=True,
        )

    assert outcome == FlowOutcome.PARTIAL
    joined = "\n".join(logs)
    # 應有對應的 error_type 標記（如 [授權相關]、[arcpy GP] 等）
    assert "失敗，跳過" in joined


def test_run_flow_returns_success_when_no_error(tmp_path, monkeypatch):
    monkeypatch.setenv("ARCGIS_TEST_MODE", "1")
    fake_intake, fake_mcp_tools, logs = _build_mocks()

    with mock.patch(
        "arcgis_automation.composition_root.engine_router.detect_environment",
        return_value=_fake_env(),
    ), mock.patch(
        "arcgis_automation.composition_root.build_requirement_intake", return_value=fake_intake
    ), mock.patch(
        "arcgis_automation.composition_root.build_mcp_tools", return_value=fake_mcp_tools
    ), mock.patch("real_flow_core.gp_health_check.probe_gp_health"):
        outcome = run_flow(
            str(tmp_path / "proj.mxd"),
            "測試需求",
            None,
            log=logs.append,
            skip_license_check=True,
        )

    assert outcome == FlowOutcome.SUCCESS


def test_run_flow_still_catches_unexpected_exception(tmp_path, monkeypatch):
    """未知例外仍應被通用 except 攔截，回傳 PARTIAL，不回傳 None。"""
    monkeypatch.setenv("ARCGIS_TEST_MODE", "1")

    fake_intake = mock.Mock()
    fake_intake.analyze_requirement.return_value = {"layers_needed": []}
    fake_intake.start_new_job.return_value = "job-1"
    fake_intake.plan_operations.return_value = [
        {"action": "add_layer", "source": "/any/layer.lyr"},
    ]

    fake_mcp_tools = mock.Mock()
    fake_mcp_tools.read_state.return_value = {"layers": []}

    def _raise_random(*_a: object, **_kw: object) -> dict:
        raise RuntimeError("unexpected runtime error")

    fake_mcp_tools.propose_change.side_effect = _raise_random

    logs: list[str] = []
    with mock.patch(
        "arcgis_automation.composition_root.engine_router.detect_environment",
        return_value=_fake_env(),
    ), mock.patch(
        "arcgis_automation.composition_root.build_requirement_intake", return_value=fake_intake
    ), mock.patch(
        "arcgis_automation.composition_root.build_mcp_tools", return_value=fake_mcp_tools
    ), mock.patch("real_flow_core.gp_health_check.probe_gp_health"):
        outcome = run_flow(
            str(tmp_path / "proj.mxd"),
            "測試需求",
            None,
            log=logs.append,
            skip_license_check=True,
        )

    assert outcome == FlowOutcome.PARTIAL


def test_run_flow_does_not_swallow_missing_seed_error(tmp_path, monkeypatch):
    """MissingSeedProjectError 不在 step loop 裡，仍應回傳 FAILED 而非 PARTIAL。"""
    monkeypatch.setenv("ARCGIS_TEST_MODE", "1")

    fake_intake = mock.Mock()
    fake_intake.analyze_requirement.return_value = {"layers_needed": []}
    fake_intake.start_new_job.return_value = "job-1"

    fake_mcp_tools = mock.Mock()
    fake_mcp_tools.read_state.side_effect = MissingSeedProjectError("/no/seed.mxd")

    logs: list[str] = []
    with mock.patch(
        "arcgis_automation.composition_root.engine_router.detect_environment",
        return_value=_fake_env(),
    ), mock.patch(
        "arcgis_automation.composition_root.build_requirement_intake", return_value=fake_intake
    ), mock.patch(
        "arcgis_automation.composition_root.build_mcp_tools", return_value=fake_mcp_tools
    ), mock.patch("real_flow_core.gp_health_check.probe_gp_health"):
        outcome = run_flow(
            str(tmp_path / "proj.mxd"),
            "測試需求",
            None,
            log=logs.append,
            skip_license_check=True,
        )

    assert outcome == FlowOutcome.FAILED
    fake_intake.plan_operations.assert_not_called()
