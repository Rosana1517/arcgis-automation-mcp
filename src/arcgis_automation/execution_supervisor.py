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
