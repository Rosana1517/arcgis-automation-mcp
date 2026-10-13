import pytest

from arcgis_automation.jobs_store import ADAPTER_ARCPY_PRO, JobsStore
from arcgis_automation.mcp_tools import MCPTools, WorkflowCommitBlockedError


class Adapter:
    def read_state(self, project_path):
        return {"layers": []}

    def propose_change(self, project_path, change_spec, preview_path):
        return {"success": True, "diff_summary": "preview"}

    def confirm_commit(self, project_path, change_spec):
        return {"success": True}


def test_workflow_facade_cannot_commit_without_application_service(tmp_path):
    store = JobsStore(tmp_path / "jobs.db")
    tools = MCPTools(store, {ADAPTER_ARCPY_PRO: Adapter()}, tmp_path / "previews")
    job_id = store.create_job("C:\\project\\map.mxd", ADAPTER_ARCPY_PRO, {})
    scoped = tools.for_job(job_id)

    with pytest.raises(WorkflowCommitBlockedError):
        scoped.confirm_commit("C:\\project\\map.mxd", "preview-token")
