"""spec: arcgis-automation-v1-spec.md Child Issue #3.

用一個符合 GISAdapter Protocol 的 mock Adapter 測試,不需要 #4/#5 的真實 arcpy 程式碼存在
(這是本輪修正解掉 #2/#3/#4 循環依賴的關鍵)。
"""
from __future__ import annotations

from datetime import timedelta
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
