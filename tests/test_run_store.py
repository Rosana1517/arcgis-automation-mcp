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
    second = ApplicationEvent(str(uuid4()), project_id, "RunFinished", utc_now(), {"status": "succeeded"}, 2, run_id)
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


# ── KF-018：RunFinished 必須讀 payload.status，不得一律推導 succeeded ──────


@pytest.mark.parametrize("status,expected", [
    ("cancelled", "cancelled"), ("failed", "failed"),
    ("partial", "partial"), ("succeeded", "succeeded"),
])
def test_run_finished_status_is_passed_through(tmp_path, status, expected):
    """舊寫法一律 succeeded，會把 FINISHED{status:"cancelled"} 翻成成功。"""
    store = RunStoreRepository(tmp_path / "runs.db")
    run_id = store.create_run(str(uuid4()), "plan", "arcmap")
    store.append_event(ApplicationEvent(str(uuid4()), run_id, "RunFinished",
                                        utc_now(), {"status": status}, 1, run_id))
    assert store.get_run(run_id)["status"] == expected


@pytest.mark.parametrize("payload", [None, {}, {"status": "weird"}, {"status": None}])
def test_run_finished_with_unknown_status_falls_back_to_failed(tmp_path, payload):
    """缺省或未知 status 寧可判失敗，也不把取消／未回報偽裝成成功。"""
    store = RunStoreRepository(tmp_path / "runs.db")
    run_id = store.create_run(str(uuid4()), "plan", "arcmap")
    store.append_event(ApplicationEvent(str(uuid4()), run_id, "RunFinished",
                                        utc_now(), payload or {}, 1, run_id))
    assert store.get_run(run_id)["status"] == "failed"


@pytest.mark.parametrize("event_type,expected", [
    ("CancelAcknowledged", "cancelled"), ("Error", "failed"), ("RunStarted", "running"),
])
def test_non_terminal_events_map_to_expected_status(tmp_path, event_type, expected):
    store = RunStoreRepository(tmp_path / "runs.db")
    run_id = store.create_run(str(uuid4()), "plan", "arcmap")
    store.append_event(ApplicationEvent(str(uuid4()), run_id, event_type, utc_now(), {}, 1, run_id))
    assert store.get_run(run_id)["status"] == expected


def test_next_sequence_is_max_plus_one(tmp_path):
    store = RunStoreRepository(tmp_path / "runs.db")
    fresh = store.create_run(str(uuid4()), "plan", "arcmap")
    assert store.next_sequence(fresh) == 1
    store.append_event(ApplicationEvent(str(uuid4()), fresh, "RunStarted", utc_now(), {}, 1, fresh))
    assert store.next_sequence(fresh) == 2
    store.append_event(ApplicationEvent(str(uuid4()), fresh, "Error", utc_now(), {}, 2, fresh))
    assert store.next_sequence(fresh) == 3
