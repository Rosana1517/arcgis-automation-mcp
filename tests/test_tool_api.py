from arcgis_automation.application_service import ApplicationService
from arcgis_automation.contracts import CapabilityProfile, ToolRequest
from arcgis_automation.jobs_store import ADAPTER_ARCPY_PRO, JobsStore
from arcgis_automation.mcp_tools import MCPTools
from arcgis_automation.tool_registry import ToolRegistry


class Adapter:
    def read_state(self, project_path):
        return {"layers": []}

    def propose_change(self, project_path, change_spec, preview_path):
        return {"success": True, "diff_summary": "preview", "preview_path": preview_path}

    def confirm_commit(self, project_path, change_spec):
        return {"success": True}


def test_tool_preview_endpoint_returns_reviewable_record(tmp_path, monkeypatch):
    import workflow_server

    store = JobsStore(tmp_path / "jobs.db")
    job_id = store.create_job("C:\\project\\map.mxd", ADAPTER_ARCPY_PRO, {})
    mcp = MCPTools(store, {ADAPTER_ARCPY_PRO: Adapter()}, tmp_path / "previews")
    service = ApplicationService(
        mcp,
        ToolRegistry(),
        CapabilityProfile(backend="arcmap", status="ready", arcpy_available=True),
    )
    monkeypatch.setattr(workflow_server, "_build_application_service", lambda _path: (job_id, service))

    response = workflow_server.app.test_client().post(
        "/api/tool/preview",
        json={
            "project_path": "C:\\project\\map.mxd",
            "tool": "export_layout",
            "arguments": {"output_path": str(tmp_path / "map.pdf")},
            "request_id": "req-api-1",
        },
    )

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["preview"]["preview_token"]
    assert payload["preview"]["request_digest"]


def test_tool_commit_endpoint_rejects_missing_approval(tmp_path, monkeypatch):
    import workflow_server

    store = JobsStore(tmp_path / "jobs.db")
    job_id = store.create_job("C:\\project\\map.mxd", ADAPTER_ARCPY_PRO, {})
    mcp = MCPTools(store, {ADAPTER_ARCPY_PRO: Adapter()}, tmp_path / "previews")
    service = ApplicationService(
        mcp,
        ToolRegistry(),
        CapabilityProfile(backend="arcmap", status="ready", arcpy_available=True),
    )
    monkeypatch.setattr(workflow_server, "_build_application_service", lambda _path: (job_id, service))
    preview = service.preview_tool(
        job_id,
        ToolRequest("export_layout", {"output_path": str(tmp_path / "map.pdf")}, "req-api-2"),
    )

    response = workflow_server.app.test_client().post(
        "/api/tool/commit",
        json={
            "project_path": "C:\\project\\map.mxd",
            "request": {
                "tool": "export_layout",
                "arguments": {"output_path": str(tmp_path / "map.pdf")},
                "request_id": "req-api-2",
            },
            "preview": preview.to_dict(),
            "approval": {"approved": False},
        },
    )

    assert response.status_code == 400
    assert "approved" in response.get_json()["error"]
