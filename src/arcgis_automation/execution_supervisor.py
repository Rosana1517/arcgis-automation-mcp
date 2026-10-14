"""Worker lifecycle 監督器：protocol → durable Run Store。"""
from __future__ import annotations

from uuid import uuid4

from arcgis_automation.application_contracts import ApplicationEvent, utc_now
from arcgis_automation.run_store import RunStoreRepository
from arcgis_automation.worker_protocol import decode_message, encode_message


class ExecutionSupervisor:
    def __init__(self, run_store: RunStoreRepository) -> None:
        self._run_store = run_store

    def ingest(self, raw_line: bytes | str) -> bool:
        message = decode_message(raw_line)
        event = ApplicationEvent(
            str(uuid4()), message["run_id"], _application_event_type(message["event_type"]),
            utc_now(), message["payload"], message["sequence"], message["run_id"],
        )
        return self._run_store.append_event(event)

    def cancellation_request(self, run_id: str, sequence: int) -> bytes:
        return encode_message("CANCEL_REQUEST", run_id, sequence, {})

    def next_sequence(self, run_id: str) -> int:
        """委派 store：該 run 下一個可用 sequence（控制訊息與補記事件用）。"""
        return self._run_store.next_sequence(run_id)

    def record_forced_cancellation(self, run_id: str, sequence: int, grace_seconds: int) -> bool:
        """強制 kill 後的 durable 記錄：Error{RUN_CANCEL_TIMEOUT} + RunFinished{cancelled}。

        合作取消的事件由 worker 自己發出；強制取消 worker 已死在半路，補記的
        兩個事件是取消鏈在 store 裡的最後兩格（sequence、sequence+1）。
        """
        error = ApplicationEvent(
            str(uuid4()), run_id, "Error", utc_now(),
            {"normalized_error": "RUN_CANCEL_TIMEOUT", "forced": True, "grace_seconds": grace_seconds},
            sequence, run_id,
        )
        finished = ApplicationEvent(
            str(uuid4()), run_id, "RunFinished", utc_now(), {"status": "cancelled"}, sequence + 1, run_id,
        )
        return self._run_store.append_event(error) and self._run_store.append_event(finished)

    def timeout_event(self, run_id: str, sequence: int, timeout_seconds: int) -> bool:
        event = ApplicationEvent(
            str(uuid4()), run_id, "Error", utc_now(),
            {"normalized_error": "WORKER_TIMEOUT", "timeout_seconds": timeout_seconds}, sequence, run_id,
        )
        return self._run_store.append_event(event)


def _application_event_type(worker_type: str) -> str:
    return {
        "ACCEPTED": "RunAccepted", "STARTED": "RunStarted", "CANCEL_ACK": "CancelAcknowledged",
        "FINISHED": "RunFinished", "ERROR": "Error",
    }.get(worker_type, worker_type.title())
