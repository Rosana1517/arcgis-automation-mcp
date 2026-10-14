import pytest

from arcgis_automation.application_service import (
    ApplicationService,
    ApprovalRequiredError,
    HumanApproval,
    ToolValidationError,
)
from arcgis_automation.contracts import CapabilityProfile, ToolRequest
from arcgis_automation.jobs_store import ADAPTER_ARCPY_PRO, JobsStore
from arcgis_automation.mcp_tools import MCPTools
from arcgis_automation.tool_registry import ToolRegistry


class Adapter:
    def __init__(self):
        self.confirm_calls = 0

    def read_state(self, project_path):
        return {"layers": []}

    def propose_change(self, project_path, change_spec, preview_path):
        return {"success": True, "diff_summary": "preview", "preview_path": preview_path}

    def confirm_commit(self, project_path, change_spec):
        self.confirm_calls += 1
        return {"success": True}


def make_service(tmp_path):
    store = JobsStore(tmp_path / "jobs.db")
    adapter = Adapter()
    mcp = MCPTools(store, {ADAPTER_ARCPY_PRO: adapter}, tmp_path / "previews")
    job_id = store.create_job("C:\\project\\map.mxd", ADAPTER_ARCPY_PRO, {})
    profile = CapabilityProfile(backend="arcmap", status="ready", arcpy_available=True)
    service = ApplicationService(mcp, ToolRegistry(), profile)
    return service, job_id, adapter


def test_commit_requires_explicit_human_approval(tmp_path):
    service, job_id, _ = make_service(tmp_path)
    request = ToolRequest("export_layout", {"output_path": "out.pdf"}, "req-1")
    preview = service.preview_tool(job_id, request)

    with pytest.raises(ApprovalRequiredError):
        service.commit_tool(
            request,
            preview,
            HumanApproval(False, "", preview.preview_token, preview.request_digest),
        )


def test_commit_accepts_matching_approval(tmp_path):
    service, job_id, _ = make_service(tmp_path)
    request = ToolRequest("export_layout", {"output_path": "out.pdf"}, "req-2")
    preview = service.preview_tool(job_id, request)
    approval = HumanApproval(True, "human-reviewer", preview.preview_token, preview.request_digest)

    result = service.commit_tool(request, preview, approval)

    assert result["success"] is True


def test_changed_request_cannot_reuse_old_approval(tmp_path):
    service, job_id, _ = make_service(tmp_path)
    request = ToolRequest("export_layout", {"output_path": "out.pdf"}, "req-3")
    preview = service.preview_tool(job_id, request)
    changed = ToolRequest("export_layout", {"output_path": "other.pdf"}, "req-3")
    approval = HumanApproval(True, "human-reviewer", preview.preview_token, preview.request_digest)

    with pytest.raises(ApprovalRequiredError):
        service.commit_tool(changed, preview, approval)


def test_existing_output_is_rejected_before_preview(tmp_path):
    service, job_id, _ = make_service(tmp_path)
    output = tmp_path / "existing.pdf"
    output.write_bytes(b"keep")
    request = ToolRequest("export_layout", {"output_path": str(output)}, "req-4")

    with pytest.raises(ToolValidationError, match="output already exists"):
        service.preview_tool(job_id, request)


# ── POC 第 3 章解除條件：核准邊界迴歸（三案例，inventory gap #8/#9）─────


@pytest.mark.parametrize("blank", ["", "   "])
def test_blank_approved_by_is_rejected(tmp_path, blank):
    """3.3：空字串與全空白都必須被拒（不可只測一種）。"""
    service, job_id, adapter = make_service(tmp_path)
    request = ToolRequest("export_layout", {"output_path": "out.pdf"}, "req-5")
    preview = service.preview_tool(job_id, request)

    with pytest.raises(ApprovalRequiredError):
        service.commit_tool(
            request, preview,
            HumanApproval(True, blank, preview.preview_token, preview.request_digest),
        )
    assert adapter.confirm_calls == 0


def test_approved_false_alone_is_rejected(tmp_path):
    """3.4：digest/token 全對但 approved=False → 仍拒，adapter 未被呼叫。"""
    service, job_id, adapter = make_service(tmp_path)
    request = ToolRequest("export_layout", {"output_path": "out.pdf"}, "req-6")
    preview = service.preview_tool(job_id, request)

    with pytest.raises(ApprovalRequiredError):
        service.commit_tool(
            request, preview,
            HumanApproval(False, "human-reviewer", preview.preview_token, preview.request_digest),
        )
    assert adapter.confirm_calls == 0


def test_wrong_preview_token_is_rejected(tmp_path):
    """3.2：preview_token 不符 → 拒，adapter 未被呼叫。"""
    service, job_id, adapter = make_service(tmp_path)
    request = ToolRequest("export_layout", {"output_path": "out.pdf"}, "req-7")
    preview = service.preview_tool(job_id, request)

    with pytest.raises(ApprovalRequiredError):
        service.commit_tool(
            request, preview,
            HumanApproval(True, "human-reviewer", "wrong-token", preview.request_digest),
        )
    assert adapter.confirm_calls == 0


def test_changed_request_cannot_reuse_old_approval_and_adapter_untouched(tmp_path):
    """3.1 補強：digest 不符被拒且 adapter confirm_commit 確定未被呼叫。"""
    service, job_id, adapter = make_service(tmp_path)
    request = ToolRequest("export_layout", {"output_path": "out.pdf"}, "req-8")
    preview = service.preview_tool(job_id, request)
    changed = ToolRequest("export_layout", {"output_path": "other.pdf"}, "req-8")
    approval = HumanApproval(True, "human-reviewer", preview.preview_token, preview.request_digest)

    with pytest.raises(ApprovalRequiredError):
        service.commit_tool(changed, preview, approval)
    assert adapter.confirm_calls == 0
