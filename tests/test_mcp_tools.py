"""spec: arcgis-automation-v1-spec.md Child Issue #3.

用一個符合 GISAdapter Protocol 的 mock Adapter 測試,不需要 #4/#5 的真實 arcpy 程式碼存在
(這是本輪修正解掉 #2/#3/#4 循環依賴的關鍵)。
"""
from __future__ import annotations

from datetime import timedelta
from pathlib import Path
from typing import Any
from unittest import mock

import pytest

from arcgis_automation.jobs_store import ADAPTER_ARCPY_PRO, JobsStore
from arcgis_automation.mcp_tools import (
    ChangeExpiredError,
    ChangeTokenMismatchError,
    JobNotFoundError,
    MCPTools,
    NoPendingChangeError,
)


class MockAdapter:
    """滿足 GISAdapter Protocol 的假 Adapter,記錄呼叫方便斷言。"""

    def __init__(self) -> None:
        self.confirm_commit_calls: list[tuple[str, dict[str, Any]]] = []

    def read_state(self, project_path: str) -> dict[str, Any]:
        return {"project_path": project_path, "layers": ["roads"]}

    def propose_change(
        self, project_path: str, change_spec: dict[str, Any], preview_path: str
    ) -> dict[str, Any]:
        return {"diff_summary": f"would apply {change_spec}"}

    def confirm_commit(self, project_path: str, change_spec: dict[str, Any]) -> dict[str, Any]:
        self.confirm_commit_calls.append((project_path, change_spec))
        return {"success": True}


@pytest.fixture()
def adapter() -> MockAdapter:
    return MockAdapter()


@pytest.fixture()
def tools(tmp_path, adapter) -> MCPTools:
    store = JobsStore(tmp_path / "jobs.db")
    return MCPTools(
        store=store,
        adapters={ADAPTER_ARCPY_PRO: adapter},
        preview_dir=tmp_path / "previews",
    )


def _new_job(tools: MCPTools) -> str:
    return tools._store.create_job("C:\\proj\\a.aprx", ADAPTER_ARCPY_PRO, {})


def test_full_cycle_read_propose_confirm_with_mock_adapter_only(tools, adapter):
    """核心驗收:全程不需要 #4/#5 的真實程式碼,只靠 mock Adapter 就能走完整輪。"""
    job_id = _new_job(tools)

    state = tools.read_state(job_id)
    assert state["layers"] == ["roads"]

    proposed = tools.propose_change(job_id, {"action": "set_label"})
    assert proposed["change_token"]

    result = tools.confirm_commit(job_id, proposed["change_token"])
    assert result["success"] is True
    assert result["revision_id"] == 1
    assert adapter.confirm_commit_calls == [("C:\\proj\\a.aprx", {"action": "set_label"})]


def test_preview_geoprocessing_uses_isolated_output_but_commit_keeps_formal_path(tools, adapter):
    """預覽 GP 輸出只能寫 preview_dir；待確認內容仍保留正式 output_path。"""
    captured = {}

    def propose(project_path, change_spec, preview_path):
        captured["change_spec"] = change_spec
        return {"diff_summary": "preview", "success": True}

    adapter.propose_change = propose
    job_id = _new_job(tools)
    formal = "C:\\formal\\buffer.shp"
    proposed = tools.propose_change(
        job_id,
        {"action": "buffer", "input_layer": "roads", "output_path": formal},
    )

    assert captured["change_spec"]["_preview_mode"] is True
    assert captured["change_spec"]["output_path"] != formal
    assert str(tools._preview_dir) in captured["change_spec"]["output_path"]
    pending = tools._store.get_pending_change(job_id)
    assert pending["change_spec"]["output_path"] == formal
    assert proposed["change_token"]


def test_preview_kml_export_uses_isolated_output_but_commit_keeps_formal_path(tools, adapter):
    """隔離清單必須含 kml_export：propose 只寫 preview 路徑，pending 保留正式 .kml
    （2026-10-18 真機實證缺口：清單漏了它→confirm 被 OUTPUT_EXISTS 擋死）。"""
    captured = {}

    def propose(project_path, change_spec, preview_path):
        captured["change_spec"] = change_spec
        return {"diff_summary": "preview", "success": True}

    adapter.propose_change = propose
    job_id = _new_job(tools)
    formal = "C:\\formal\\layer.kml"
    proposed = tools.propose_change(
        job_id, {"action": "kml_export", "layer": "roads", "output_path": formal})

    assert captured["change_spec"]["_preview_mode"] is True
    assert str(tools._preview_dir) in captured["change_spec"]["output_path"]
    assert captured["change_spec"]["output_path"].endswith(".kml")
    assert tools._store.get_pending_change(job_id)["change_spec"]["output_path"] == formal
    assert proposed["change_token"]


def test_preview_gp_output_name_has_no_hyphens(tools, adapter):
    """KF-031：shapefile 資料集名稱不接受連字號（ArcMap ERROR 000354
    "The name contains invalid characters"）。job_id（UUID）的連字號必須
    在 GP 預覽輸出檔名改底線，否則真機 buffer/clip/intersection 預覽一律
    Cannot create output（2026-10-16 真機實證，SPEC §5 S3 鏈 Phase A）。
    """
    captured = {}

    def propose(project_path, change_spec, preview_path):
        captured["change_spec"] = change_spec
        return {"diff_summary": "preview", "success": True}

    adapter.propose_change = propose
    job_id = _new_job(tools)
    tools.propose_change(
        job_id,
        {"action": "clip", "input_features": "a", "clip_features": "b",
         "output_path": "C:\\formal\\clip.shp"},
    )

    preview_name = Path(captured["change_spec"]["output_path"]).name
    assert "-" in job_id  # 前置條件：job_id 確實是帶連字號的 UUID
    assert "-" not in preview_name
    assert preview_name.endswith(".shp")


def test_propose_change_preview_path_isolated_per_job(tools):
    job_a = _new_job(tools)
    job_b = _new_job(tools)

    result_a = tools.propose_change(job_a, {"action": "x"})
    result_b = tools.propose_change(job_b, {"action": "y"})

    assert result_a["preview_path"] != result_b["preview_path"]
    assert job_a in result_a["preview_path"]
    assert job_b in result_b["preview_path"]

    # 對同一個 job 再 propose 一次,路徑仍是同一個(覆蓋式,不累積歷史檔案)
    result_a_again = tools.propose_change(job_a, {"action": "z"})
    assert result_a_again["preview_path"] == result_a["preview_path"]


def test_confirm_commit_without_propose_change_first_raises(tools):
    job_id = _new_job(tools)
    with pytest.raises(NoPendingChangeError):
        tools.confirm_commit(job_id, "any-token")


def test_confirm_commit_with_wrong_token_raises_and_does_not_call_adapter(tools, adapter):
    job_id = _new_job(tools)
    tools.propose_change(job_id, {"action": "x"})

    with pytest.raises(ChangeTokenMismatchError):
        tools.confirm_commit(job_id, "wrong-token")

    assert adapter.confirm_commit_calls == []


def test_confirm_commit_after_ttl_expires_raises(tools):
    job_id = _new_job(tools)
    proposed = tools.propose_change(job_id, {"action": "x"})

    with mock.patch("arcgis_automation.mcp_tools.PENDING_CHANGE_TTL", timedelta(seconds=0)):
        with pytest.raises(ChangeExpiredError):
            tools.confirm_commit(job_id, proposed["change_token"])


def test_confirm_commit_success_clears_pending_and_records_revision(tools):
    job_id = _new_job(tools)
    proposed = tools.propose_change(job_id, {"action": "x"})

    tools.confirm_commit(job_id, proposed["change_token"])

    assert tools._store.get_pending_change(job_id) is None
    job = tools._store.get_job(job_id)
    assert len(job["revisions"]) == 1


def test_read_state_for_unknown_job_raises_job_not_found(tools):
    with pytest.raises(JobNotFoundError):
        tools.read_state("does-not-exist")


class _UnsupportedOptionsAdapter:
    """propose_change/confirm_commit 都回報 unsupported_options，模擬 Adapter
    整包失敗、沒有實際套用任何變更的情況（同真實 Adapter 的 _apply_symbology 行為）。"""

    def read_state(self, project_path: str) -> dict[str, Any]:
        return {"layers": []}

    def propose_change(
        self, project_path: str, change_spec: dict[str, Any], preview_path: str
    ) -> dict[str, Any]:
        return {"diff_summary": "", "unsupported_options": ["color_ramp"], "success": False}

    def confirm_commit(self, project_path: str, change_spec: dict[str, Any]) -> dict[str, Any]:
        return {"success": False, "unsupported_options": ["color_ramp"]}


class _SuccessFalseWithoutUnsupportedOptionsAdapter:
    """回傳 success: False 但完全不含 unsupported_options 鍵——模擬「只同步了一個
    欄位」的 Adapter 契約漂移情境（2026-08-22 code review 抓到的脆弱契約）。"""

    def read_state(self, project_path: str) -> dict[str, Any]:
        return {"layers": []}

    def propose_change(
        self, project_path: str, change_spec: dict[str, Any], preview_path: str
    ) -> dict[str, Any]:
        return {"diff_summary": "", "success": False}

    def confirm_commit(self, project_path: str, change_spec: dict[str, Any]) -> dict[str, Any]:
        return {"success": False}


def test_propose_change_checks_success_even_when_unsupported_options_missing(tmp_path):
    """只看 unsupported_options 不夠——success: False 但沒有 unsupported_options
    鍵時，原本會被 .get(..., []) 的預設值吃掉、誤判成功。"""
    store = JobsStore(tmp_path / "jobs.db")
    tools = MCPTools(
        store=store,
        adapters={ADAPTER_ARCPY_PRO: _SuccessFalseWithoutUnsupportedOptionsAdapter()},
        preview_dir=tmp_path / "previews",
    )
    job_id = tools._store.create_job("C:\\proj\\a.aprx", ADAPTER_ARCPY_PRO, {})

    result = tools.propose_change(job_id, {"action": "export_layout"})

    assert result["change_token"] is None
    assert result["preview_path"] is None
    assert tools._store.get_pending_change(job_id) is None


def test_propose_change_with_unsupported_options_does_not_issue_token_or_claim_preview(tmp_path):
    """2026-08-22 抓到的真 bug：Adapter 回報失敗時，MCPTools 原本還是照樣發
    change_token、照樣宣稱 preview_path 有效，讓呼叫端誤以為預覽已經產生。"""
    store = JobsStore(tmp_path / "jobs.db")
    tools = MCPTools(
        store=store,
        adapters={ADAPTER_ARCPY_PRO: _UnsupportedOptionsAdapter()},
        preview_dir=tmp_path / "previews",
    )
    job_id = tools._store.create_job("C:\\proj\\a.aprx", ADAPTER_ARCPY_PRO, {})

    result = tools.propose_change(job_id, {"action": "set_symbology"})

    assert result["change_token"] is None
    assert result["preview_path"] is None
    assert result["unsupported_options"] == ["color_ramp"]
    assert tools._store.get_pending_change(job_id) is None


def test_confirm_commit_with_adapter_failure_does_not_record_fake_revision(tmp_path):
    """2026-08-22 抓到的真 bug：Adapter confirm_commit 回報失敗時，MCPTools 原本還是
    照樣 record_revision——稽核紀錄裡會留下一筆「已提交」但專案檔其實沒被改過的假紀錄。"""
    store = JobsStore(tmp_path / "jobs.db")
    adapter = _UnsupportedOptionsAdapter()
    tools = MCPTools(
        store=store,
        adapters={ADAPTER_ARCPY_PRO: adapter},
        preview_dir=tmp_path / "previews",
    )
    job_id = tools._store.create_job("C:\\proj\\a.aprx", ADAPTER_ARCPY_PRO, {})
    # 繞過 propose_change 的新檢查，直接埋一筆待確認變更，模擬 confirm_commit 這一步
    # 本身回報失敗的情境（例如另一個更寬鬆的 Adapter 版本曾經讓它走到這裡）。
    change_token = tools._store.set_pending_change(job_id, {"action": "set_symbology"})

    result = tools.confirm_commit(job_id, change_token)

    assert result["success"] is False
    assert result["unsupported_options"] == ["color_ramp"]
    job = tools._store.get_job(job_id)
    assert job["revisions"] == []
    assert tools._store.get_pending_change(job_id) is None
