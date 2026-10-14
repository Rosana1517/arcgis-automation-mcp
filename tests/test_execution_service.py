from uuid import uuid4

import pytest

from arcgis_automation.application_contracts import ApplicationCommand, utc_now
from arcgis_automation.contracts import CapabilityProfile
from arcgis_automation.execution_service import ExecutionValidationError, ToolExecutionService, command_digest
from arcgis_automation.run_store import RunStoreRepository
from arcgis_automation.tool_registry import ToolRegistry


def _command(payload):
    return ApplicationCommand(str(uuid4()), "ExecuteToolCommand", utc_now(), "tester", str(uuid4()), payload)


def _service(tmp_path):
    profile = CapabilityProfile(backend="arcmap", status="ready", arcpy_available=True)
    return ToolExecutionService(ToolRegistry(), RunStoreRepository(tmp_path / "runs.db"), profile)


def test_buffer_command_creates_approved_durable_plan(tmp_path):
    base = _command({"tool_id": "buffer", "arguments": {"input_layer": "roads", "output_path": "out", "distance": {"value": 500, "unit": "meter"}}, "approved_by": "tester"})
    command = ApplicationCommand(base.command_id, base.command_type, base.issued_at, base.actor, base.project_id, {**base.payload, "preview_digest": command_digest(base)})
    plan = _service(tmp_path).accept(command)
    assert plan.tool_id == "buffer"
    assert plan.run_id


def test_buffer_command_rejects_missing_approval_or_wrong_digest(tmp_path):
    command = _command({"tool_id": "buffer", "arguments": {}, "approved_by": "", "preview_digest": "wrong"})
    with pytest.raises(ExecutionValidationError, match="approved_by"):
        _service(tmp_path).accept(command)
