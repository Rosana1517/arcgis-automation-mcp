from __future__ import annotations

from uuid import uuid4

import pytest

from arcgis_automation.application_contracts import (
    ApplicationCommand,
    ApplicationEvent,
    ApplicationProject,
    EventReducer,
    EventSequenceError,
    ResourceRef,
    utc_now,
)


def _id() -> str:
    return str(uuid4())


def test_project_is_json_safe_and_keeps_external_mxd_as_resource_ref():
    project = ApplicationProject(
        project_id=_id(), name="Buffer test", created_at=utc_now(), updated_at=utc_now(),
        input_resources=(ResourceRef(_id(), "MapDocumentRef", "C:/work/test.mxd", "test.mxd"),),
    )
    payload = project.to_dict()
    assert payload["input_resources"][0]["resource_type"] == "MapDocumentRef"
    assert payload["schema_version"] == "1.0"


def test_project_rejects_non_uuid_run_references():
    with pytest.raises(ValueError, match="recent_runs"):
        ApplicationProject(_id(), "x", utc_now(), utc_now(), recent_runs=("not-a-uuid",))


def test_command_accepts_only_v25_command_types_and_versioned_envelope():
    command = ApplicationCommand(
        command_id=_id(), command_type="ExecuteToolCommand", issued_at=utc_now(),
        actor="user", project_id=_id(), payload={"tool_id": "buffer"},
    )
    assert command.to_dict()["command_type"] == "ExecuteToolCommand"
    with pytest.raises(ValueError, match="command_type"):
        ApplicationCommand(_id(), "ExecuteAnything", utc_now(), "user", _id(), {})


def test_event_reducer_ignores_duplicate_and_rejects_sequence_gap():
    reducer = EventReducer()
    aggregate_id = _id()
    first = ApplicationEvent(_id(), aggregate_id, "RunStarted", utc_now(), {}, 1, _id())
    assert reducer.accept(first) is True
    assert reducer.accept(first) is False
    with pytest.raises(EventSequenceError, match="expected 2"):
        reducer.accept(ApplicationEvent(_id(), aggregate_id, "Progress", utc_now(), {}, 3, first.run_id))


def test_event_reducer_accepts_next_event_for_same_aggregate():
    reducer = EventReducer()
    aggregate_id, run_id = _id(), _id()
    assert reducer.accept(ApplicationEvent(_id(), aggregate_id, "RunStarted", utc_now(), {}, 1, run_id))
    assert reducer.accept(ApplicationEvent(_id(), aggregate_id, "RunFinished", utc_now(), {}, 2, run_id))
