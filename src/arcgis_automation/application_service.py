"""Application Service：統一 GIS 工具的驗證、預覽與人工批准邊界。"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from dataclasses import asdict, dataclass
from typing import Any

from arcgis_automation.contracts import CapabilityProfile, ToolRequest
from arcgis_automation.mcp_tools import MCPTools
from arcgis_automation.tool_registry import ToolRegistry


class ApprovalRequiredError(Exception):
    """沒有可信人工批准資料，拒絕提交。"""


class ToolValidationError(Exception):
    """Tool Registry 拒絕請求。"""


@dataclass(frozen=True)
class HumanApproval:
    approved: bool
    approved_by: str
    preview_token: str
    request_digest: str


@dataclass(frozen=True)
class PreviewRecord:
    job_id: str
    request_id: str
    tool: str
    preview_token: str
    request_digest: str
    preview_path: str | None
    diff_summary: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _digest(request: ToolRequest) -> str:
    payload = json.dumps(request.to_dict(), ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


class ApplicationService:
    """將 Tool Registry 與既有 MCP action-guard 組成單一應用入口。

    `preview_tool` 永遠只提出變更；`commit_tool` 必須收到明確的 HumanApproval。
    Service 不自行產生批准資料。
    """

    def __init__(
        self,
        mcp_tools: MCPTools,
        registry: ToolRegistry,
        capability_profile: CapabilityProfile,
    ) -> None:
        self._mcp_tools = mcp_tools
        self._registry = registry
        self._profile = capability_profile

    def read_state(self, job_id: str) -> dict[str, Any]:
        return self._mcp_tools.read_state(job_id)

    def preview_tool(self, job_id: str, request: ToolRequest) -> PreviewRecord:
        errors = self._registry.validate_tool_call(request, self._profile)
        output_path = request.arguments.get("output_path")
        if output_path and Path(output_path).exists():
            errors.append("output already exists; overwrite requires an explicit policy")
        if errors:
            raise ToolValidationError("; ".join(errors))
        proposal = self._mcp_tools.propose_change(
            job_id,
            {"action": request.tool, **request.arguments},
        )
        token = proposal.get("change_token")
        if not token:
            raise ToolValidationError(proposal.get("diff_summary", "preview rejected"))
        return PreviewRecord(
            job_id=job_id,
            request_id=request.request_id,
            tool=request.tool,
            preview_token=token,
            request_digest=_digest(request),
            preview_path=proposal.get("preview_path"),
            diff_summary=proposal.get("diff_summary", ""),
        )

    def commit_tool(
        self,
        request: ToolRequest,
        preview: PreviewRecord,
        approval: HumanApproval,
    ) -> dict[str, Any]:
        if not approval.approved or not approval.approved_by.strip():
            raise ApprovalRequiredError("需要 approved=True 與 approved_by 才能提交")
        if approval.preview_token != preview.preview_token:
            raise ApprovalRequiredError("人工批准的 preview token 不符")
        if approval.request_digest != _digest(request) or approval.request_digest != preview.request_digest:
            raise ApprovalRequiredError("人工批准的 request digest 不符")
        return self._mcp_tools.confirm_commit(preview.job_id, preview.preview_token)


__all__ = [
    "ApplicationService",
    "ApprovalRequiredError",
    "HumanApproval",
    "PreviewRecord",
    "ToolValidationError",
]
