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
