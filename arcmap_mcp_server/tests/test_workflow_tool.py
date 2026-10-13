from unittest import mock

from arcgis_automation.engine_router import DetectedEnvironment
from arcgis_automation.workflow.executor import WorkflowExecutionResult
from arcmap_mcp_server import workflow_tool


def test_run_workflow_persists_and_returns_agent_audit(tmp_path, monkeypatch):
    mxd = tmp_path / "test.mxd"
    mxd.write_bytes(b"fake mxd")
    store = mock.Mock()
    store.create_job.return_value = "job-1"
    store.get_agent_audits.return_value = [{"node_id": "security", "blocked": False}]
    execution = WorkflowExecutionResult(
        "w", 1, 0, 1,
        [{"node_id": "security", "type": "security_audit", "success": True}],
    )
    monkeypatch.setattr(workflow_tool.jobs_store, "open_or_restore", lambda: store)
    monkeypatch.setattr(workflow_tool, "detect_environment", lambda: DetectedEnvironment(
        adapter_used="arcpy_legacy", python_exe="C:\\Python27\\python.exe"))
    built_tools = mock.Mock()
    monkeypatch.setattr(workflow_tool, "build_mcp_tools", lambda **_: built_tools)

    def fake_execute(_workflow, _tools, project_path, *, audit_callback=None):
        audit_callback({"node_id": "security", "blocked": False})
        assert project_path == str(mxd)
        return execution

    monkeypatch.setattr(workflow_tool, "execute_workflow", fake_execute)
    result = workflow_tool.run_workflow(str(mxd), {
        "id": "w", "name": "W", "description": "", "version": 1,
        "nodes": [], "edges": [],
    })
    assert result["status"] == "ok"
    assert result["job_id"] == "job-1"
    built_tools.for_job.assert_called_once_with("job-1")
    store.record_agent_audit.assert_called_once()
    assert result["agent_audits"][0]["node_id"] == "security"
