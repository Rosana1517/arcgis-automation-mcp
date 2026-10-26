"""Worker lifecycle 監督器：protocol → durable Run Store。"""
from __future__ import annotations

from dataclasses import replace
from uuid import uuid4

from arcgis_automation.application_contracts import ApplicationEvent, utc_now
from arcgis_automation.run_store import RunStoreRepository
from arcgis_automation.worker_protocol import decode_message, encode_message

_TERMINAL_EVENTS = ("RunFinished", "CancelAcknowledged")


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
        兩個事件是取消鏈在 store 裡的最後兩格。

        競態防護：取消窗口內 worker 可能仍在補寫事件（GP 後一次性 flush），
        呼叫端算出的 sequence 可能已被佔用。此處以寫入當下的最新 sequence 為準，
        且 Error 與 RunFinished 分開寫——任何一方寫不進去，run 都不能失去終態。
        """
        base = max(sequence, self._run_store.next_sequence(run_id))
        error = ApplicationEvent(
            str(uuid4()), run_id, "Error", utc_now(),
            {"normalized_error": "RUN_CANCEL_TIMEOUT", "forced": True, "grace_seconds": grace_seconds},
            base, run_id,
        )
        finished = ApplicationEvent(
            str(uuid4()), run_id, "RunFinished", utc_now(), {"status": "cancelled"}, base + 1, run_id,
        )
        wrote_error = self._append_at_next(error)
        return self._append_at_next(finished) and wrote_error

    def ensure_terminal(self, run_id: str, cancelled: bool = False) -> bool:
        """worker 事件流已結束卻仍無終態 → 補寫 RunFinished（防殭屍 run）。

        沒有這道補寫，取消落在 GP flush 窗口（KF-033）或 worker 半路死亡時，
        Result／RunFinished 永遠不會抵達，run 會永久停在 running，GUI 也永遠
        顯示「取消中」。補寫帶 reconciled 標記，與 worker 自己發的終態可區分。
        """
        replay = self._run_store.replay_events(run_id)
        if any(event["event_type"] in _TERMINAL_EVENTS for event in replay):
            return False
        event = ApplicationEvent(
            str(uuid4()), run_id, "RunFinished", utc_now(),
            {"status": "cancelled" if cancelled else "failed", "reconciled": True},
            self._run_store.next_sequence(run_id), run_id,
        )
        return self._append_at_next(event)

    def _append_at_next(self, event: ApplicationEvent) -> bool:
        """寫入事件；sequence 被 worker 搶佔時重取一次最新 sequence。"""
        try:
            return self._run_store.append_event(event)
        except ValueError:
            run_id = event.run_id
            if run_id is None:
                raise
            retry = replace(event, sequence=self._run_store.next_sequence(run_id))
            return self._run_store.append_event(retry)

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
