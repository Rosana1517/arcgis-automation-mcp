# -*- coding: utf-8 -*-
"""real_flow_core.run_flow 的專屬測試（先前這支檔案完全零測試覆蓋）。

目前只針對 2026-09-03 修的這個迴歸點：read_state 這一步（第 3 步）原本完全
沒包 try/except，MissingSeedProjectError 會直接讓 run_flow 以未攔截例外的
方式整支崩潰，GUI 端只能靠 repr(exc) 把三行分步驟指引壓成一行看不懂的東西
顯示給使用者。其餘步驟（LLM 分析、規劃、逐步執行）已有各自的錯誤處理，
不在這裡重複測試。
"""
from __future__ import annotations

from unittest import mock

from arcgis_automation.adapters.arcpy_adapter_utils import MissingSeedProjectError

from real_flow_core import FlowOutcome, run_flow


def _fake_env():
    env = mock.Mock()
    env.adapter_used = "arcpy_legacy"
    env.python_exe = "C:\\fake\\python27\\python.exe"
    return env


def test_run_flow_reports_missing_seed_error_instead_of_crashing(tmp_path, monkeypatch):
    monkeypatch.setenv("ARCGIS_TEST_MODE", "1")
    seed_path = str(tmp_path / "assets" / "blank_seed.mxd")

    fake_intake = mock.Mock()
    fake_intake.analyze_requirement.return_value = {"layers_needed": []}
    fake_intake.start_new_job.return_value = "job-1"
    fake_mcp_tools = mock.Mock()
    fake_mcp_tools.read_state.side_effect = MissingSeedProjectError(seed_path)

    logs: list[str] = []
    with mock.patch(
        "arcgis_automation.composition_root.engine_router.detect_environment",
        return_value=_fake_env(),
    ), mock.patch(
        "arcgis_automation.composition_root.build_requirement_intake", return_value=fake_intake
    ), mock.patch(
        "arcgis_automation.composition_root.build_mcp_tools", return_value=fake_mcp_tools
    ):
        outcome = run_flow(
            str(tmp_path / "proj.mxd"),
            "測試需求",
            None,
            log=logs.append,
            skip_license_check=True,
        )

    assert outcome == FlowOutcome.FAILED
    # 完整的分步驟指引要出現在 log 裡（而不是被 repr() 壓扁成一行），
    # 使用者才看得懂怎麼補這個檔案。
    joined = "\n".join(logs)
    assert "File > New" in joined
    assert seed_path in joined
    assert "ARCGIS_BLANK_MXD_SEED" in joined
    # 崩潰時不該再往下跑 plan_operations 那一步。
    fake_intake.plan_operations.assert_not_called()
