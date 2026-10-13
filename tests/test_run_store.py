from uuid import uuid4

import pytest

from arcgis_automation.application_contracts import ApplicationEvent, utc_now
from arcgis_automation.run_store import RunStoreRepository


def test_run_store_migrates_appends_and_replays_ordered_events(tmp_path):
    store = RunStoreRepository(tmp_path / "runs.db")
    project_id, run_id = str(uuid4()), store.create_run(str(uuid4()), "plan", "arcmap")
    first = ApplicationEvent(str(uuid4()), project_id, "RunStarted", utc_now(), {"x": 1}, 1, run_id)
    assert store.append_event(first) is True
    assert store.append_event(first) is False
    second = ApplicationEvent(str(uuid4()), project_id, "RunFinished", utc_now(), {}, 2, run_id)
    assert store.append_event(second) is True
    assert [event["event_type"] for event in store.replay_events(run_id)] == ["RunStarted", "RunFinished"]
    assert store.get_run(run_id)["status"] == "succeeded"


def test_run_store_rejects_sequence_gaps_and_unknown_run(tmp_path):
    store = RunStoreRepository(tmp_path / "runs.db")
    event = ApplicationEvent(str(uuid4()), str(uuid4()), "Progress", utc_now(), {}, 1, str(uuid4()))
    with pytest.raises(KeyError):
        store.append_event(event)
    run_id = store.create_run(str(uuid4()), "plan", "arcmap")
    with pytest.raises(ValueError, match="expected 1"):
        store.append_event(ApplicationEvent(str(uuid4()), str(uuid4()), "Progress", utc_now(), {}, 2, run_id))


def test_run_store_reopens_with_replay_and_checkpoint_intact(tmp_path):
    path = tmp_path / "runs.db"
    store = RunStoreRepository(path)
    run_id = store.create_run(str(uuid4()), "plan", "arcmap")
    store.append_event(ApplicationEvent(str(uuid4()), run_id, "RunStarted", utc_now(), {}, 1, run_id))
    store.checkpoint_step(run_id, "buffer", "running", "input-hash", [])
    reopened = RunStoreRepository(path)
    assert reopened.replay_events(run_id)[0]["event_type"] == "RunStarted"
    assert reopened.get_run(run_id)["status"] == "running"
