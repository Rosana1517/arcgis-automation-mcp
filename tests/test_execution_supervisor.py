from uuid import uuid4

from arcgis_automation.execution_supervisor import ExecutionSupervisor
from arcgis_automation.run_store import RunStoreRepository
from arcgis_automation.worker_protocol import decode_message, encode_message


def test_supervisor_persists_worker_event_and_generates_cancel_request(tmp_path):
    store = RunStoreRepository(tmp_path / "runs.db")
    run_id = store.create_run(str(uuid4()), "plan", "arcmap")
    supervisor = ExecutionSupervisor(store)
    assert supervisor.ingest(encode_message("ACCEPTED", run_id, 1, {}))
    assert store.get_run(run_id)["status"] == "accepted"
    assert decode_message(supervisor.cancellation_request(run_id, 2))["event_type"] == "CANCEL_REQUEST"


def test_supervisor_records_timeout_as_failure(tmp_path):
    store = RunStoreRepository(tmp_path / "runs.db")
    run_id = store.create_run(str(uuid4()), "plan", "arcmap")
    supervisor = ExecutionSupervisor(store)
    assert supervisor.timeout_event(run_id, 1, 30)
    assert store.get_run(run_id)["status"] == "failed"


def test_next_sequence_delegates_to_store(tmp_path):
    store = RunStoreRepository(tmp_path / "runs.db")
    run_id = store.create_run(str(uuid4()), "plan", "arcmap")
    supervisor = ExecutionSupervisor(store)
    assert supervisor.next_sequence(run_id) == 1
    supervisor.ingest(encode_message("ACCEPTED", run_id, 1, {}))
    assert supervisor.next_sequence(run_id) == 2


def test_record_forced_cancellation_appends_error_and_finished(tmp_path):
    """強制 kill 後補記：Error{RUN_CANCEL_TIMEOUT} + RunFinished{cancelled} 相鄰兩格。"""
    store = RunStoreRepository(tmp_path / "runs.db")
    run_id = store.create_run(str(uuid4()), "plan", "arcmap")
    supervisor = ExecutionSupervisor(store)
    supervisor.ingest(encode_message("ACCEPTED", run_id, 1, {}))
    supervisor.ingest(encode_message("STARTED", run_id, 2, {}))
    sequence = supervisor.next_sequence(run_id)
    assert supervisor.record_forced_cancellation(run_id, sequence, 30) is True
    replay = store.replay_events(run_id)
    assert [event["event_type"] for event in replay[-2:]] == ["Error", "RunFinished"]
    assert [event["sequence"] for event in replay[-2:]] == [sequence, sequence + 1]
    assert replay[-2]["payload"] == {
        "normalized_error": "RUN_CANCEL_TIMEOUT", "forced": True, "grace_seconds": 30}
    assert replay[-1]["payload"] == {"status": "cancelled"}
    assert store.get_run(run_id)["status"] == "cancelled"
