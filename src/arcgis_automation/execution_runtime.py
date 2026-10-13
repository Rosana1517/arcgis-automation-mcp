"""將 approved ExecutionPlan 接到 worker transport 與 supervisor。"""
from __future__ import annotations

from arcgis_automation.execution_service import ExecutionPlan
from arcgis_automation.execution_supervisor import ExecutionSupervisor
from arcgis_automation.worker_process import ArcGISWorkerProcess


class ExecutionRuntime:
    def __init__(self, worker: ArcGISWorkerProcess, supervisor: ExecutionSupervisor) -> None:
        self._worker, self._supervisor = worker, supervisor

    def execute(self, plan: ExecutionPlan) -> int:
        request = self._worker.request(plan.run_id, {
            "tool_id": plan.tool_id, "arguments": plan.arguments, "start_sequence": 2,
        })
        count = 0
        for event in self._worker.run(request):
            self._supervisor.ingest(event_to_jsonl(event))
            count += 1
        return count


def event_to_jsonl(event: dict) -> bytes:
    import json
    return (json.dumps(event, ensure_ascii=False) + "\n").encode("utf-8")
