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

from arcgis_automation import licensing
from arcgis_automation.adapters.arcpy_adapter_utils import MissingSeedProjectError
from arcgis_automation.jobs_store import ADAPTER_ARCPY_LEGACY, JobsStore
from arcgis_automation.licensing import LicenseInvalidError

from real_flow_core import FlowOutcome, run_flow


def test_run_flow_fails_when_license_secret_unavailable_in_production_mode(tmp_path, monkeypatch):
    """2026-09-20 抓到：licensing.get_secret() 找不到 secret 來源要拒絕啟動
    （不能悄悄退回公開的預設測試金鑰）。這裡驗證 run_flow 真的接住這個例外、
    回傳 FAILED 且不會往下跑到環境偵測那一步，而不是只在 licensing 模組自己
    的單元測試裡驗證過、run_flow 這條整合路徑卻沒人測過。

    2026-10-20（A3）後這支測試的前提被現實破壞过一次：dev 機為了 continuity
    在 src/arcgis_automation/ 放了一把真的 license-secret.key，get_secret()
    於是成功、流程改為死在 HMAC 比對（「此授權碼與本機不符」），不再是
    「任何地方都找不到 secret」。這裡把模組目錄那一支的預設檔名改到不存在的
    名字，重現「部署完全沒放金鑰」的現場；環境變數那一支也一併刪除。
    """
    monkeypatch.setenv("ARCGIS_TEST_MODE", "0")  # 明確模擬正式模式
    monkeypatch.delenv("ARCGIS_LICENSE_SECRET_PATH", raising=False)
    monkeypatch.setattr(licensing, "_DEFAULT_SECRET_FILE_NAME",
                        "license-secret.key.absent-for-this-test")

    logs: list[str] = []
    with mock.patch("real_flow_core.read_license_key", return_value="any-key-string"):
        outcome = run_flow(
            str(tmp_path / "proj.mxd"),
            "測試需求",
            None,
            log=logs.append,
            skip_license_check=False,
        )

    assert outcome == FlowOutcome.FAILED
    joined = "\n".join(logs)
    assert "[失敗]" in joined
    assert "license-secret.key" in joined


def test_environment_test_mode_cannot_bypass_license_check(tmp_path, monkeypatch):
    monkeypatch.setenv("ARCGIS_TEST_MODE", "1")
    logs = []
    with mock.patch("real_flow_core.read_license_key", side_effect=LicenseInvalidError("missing")):
        outcome = run_flow(
            str(tmp_path / "project.mxd"), "需求", None,
            log=logs.append,
            skip_license_check=False,
        )
    assert outcome is FlowOutcome.FAILED
    assert not any("測試模式，略過" in line for line in logs)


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
    ), mock.patch("real_flow_core.gp_health_check.probe_gp_health"):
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


def test_run_flow_auto_restores_corrupted_jobs_db(tmp_path, monkeypatch):
    """jobs.db 損毀但有完好 .bak：run_flow 自動還原後繼續，不崩潰（SPEC 01）。"""
    monkeypatch.setenv("ARCGIS_TEST_MODE", "1")
    db_path = tmp_path / "jobs.db"
    monkeypatch.setenv("ARCGIS_JOBS_DB", str(db_path))

    seed = JobsStore(db_path)
    job_id = seed.create_job("C:\\proj\\a.mxd", ADAPTER_ARCPY_LEGACY, {})
    seed.record_revision(job_id, "seed revision")  # 讓 .bak 有內容
    db_path.write_bytes(b"corrupted garbage, not a sqlite file")

    fake_intake = mock.Mock()
    fake_intake.analyze_requirement.return_value = {"layers_needed": []}
    fake_intake.start_new_job.return_value = "job-1"
    fake_intake.plan_operations.return_value = []  # 沒有步驟 → 直接 SUCCESS
    fake_mcp_tools = mock.Mock()
    fake_mcp_tools.read_state.return_value = {"layers": []}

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

    joined = "\n".join(logs)
    assert "還原" in joined  # 走了還原路徑
    assert outcome == FlowOutcome.SUCCESS


def test_run_flow_fails_clearly_when_jobs_db_corrupt_and_no_backup(tmp_path, monkeypatch):
    """jobs.db 損毀又沒有 .bak：run_flow 明確 FAILED，不靜默換成空白 db（SPEC 01）。"""
    monkeypatch.setenv("ARCGIS_TEST_MODE", "1")
    db_path = tmp_path / "jobs.db"
    monkeypatch.setenv("ARCGIS_JOBS_DB", str(db_path))

    JobsStore(db_path)  # 建 db 但從沒寫入 → 無 .bak
    db_path.write_bytes(b"corrupted garbage, not a sqlite file")

    fake_intake = mock.Mock()
    logs: list[str] = []
    with mock.patch(
        "arcgis_automation.composition_root.engine_router.detect_environment",
        return_value=_fake_env(),
    ), mock.patch(
        "arcgis_automation.composition_root.build_requirement_intake", return_value=fake_intake
    ), mock.patch("real_flow_core.gp_health_check.probe_gp_health"):
        outcome = run_flow(
            str(tmp_path / "proj.mxd"),
            "測試需求",
            None,
            log=logs.append,
            skip_license_check=True,
        )

    assert outcome == FlowOutcome.FAILED
    joined = "\n".join(logs)
    assert "[失敗]" in joined and "損毀" in joined  # 明確報損毀，不是靜默成功
    # 損毀且不可回復時，不該繼續往下呼叫 LLM 分析。
    fake_intake.analyze_requirement.assert_not_called()
