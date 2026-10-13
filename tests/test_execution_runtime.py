from uuid import uuid4

from arcgis_automation.execution_runtime import ExecutionRuntime
from arcgis_automation.execution_service import ExecutionPlan
from arcgis_automation.execution_supervisor import ExecutionSupervisor
from arcgis_automation.run_store import RunStoreRepository


class FakeWorker:
    def request(self, run_id, payload):
        return {"run_id": run_id, **payload}
    def run(self, request):
        yield {"protocol_version": "1.0", "event_type": "STARTED", "run_id": request["run_id"], "sequence": 2, "payload": {}}
        yield {"protocol_version": "1.0", "event_type": "FINISHED", "run_id": request["run_id"], "sequence": 3, "payload": {"status": "succeeded"}}


def test_runtime_persists_end_to_end_worker_events(tmp_path):
    store = RunStoreRepository(tmp_path / "runs.db")
    run_id = store.create_run(str(uuid4()), "plan", "arcmap")
    store.append_event(__import__("arcgis_automation.application_contracts", fromlist=["ApplicationEvent"]).ApplicationEvent(str(uuid4()), run_id, "RunAccepted", "2026-01-01T00:00:00Z", {}, 1, run_id))
    plan = ExecutionPlan(run_id, "buffer", "1.0", {}, "arcmap", "plan")
    assert ExecutionRuntime(FakeWorker(), ExecutionSupervisor(store)).execute(plan) == 2
    assert store.get_run(run_id)["status"] == "succeeded"
