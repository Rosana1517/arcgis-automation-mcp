"""ArcGIS worker 的 UTF-8 JSONL protocol；不 import ArcPy。"""
from __future__ import annotations

import json
import os
from typing import Any


WORKER_PROTOCOL_VERSION = "1.0"
_EVENT_TYPES = {
    "REQUEST", "ACCEPTED", "STARTED", "PROGRESS", "HEARTBEAT", "LOG", "WARNING",
    "RESULT", "ERROR", "CANCEL_REQUEST", "CANCEL_ACK", "CLEANUP", "FINISHED",
}


class WorkerProtocolError(ValueError):
    pass


def encode_message(event_type: str, run_id: str, sequence: int, payload: dict[str, Any]) -> bytes:
    if event_type not in _EVENT_TYPES:
        raise WorkerProtocolError("unsupported event type")
    if sequence < 1:
        raise WorkerProtocolError("sequence must be positive")
    message = {"protocol_version": WORKER_PROTOCOL_VERSION, "event_type": event_type,
               "run_id": run_id, "sequence": sequence, "payload": payload}
    return (json.dumps(message, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8")


def decode_message(raw: bytes | str) -> dict[str, Any]:
    try:
        text = raw.decode("utf-8") if isinstance(raw, bytes) else raw
        message = json.loads(text)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise WorkerProtocolError("invalid UTF-8 JSONL message") from exc
    if not isinstance(message, dict) or message.get("protocol_version") != WORKER_PROTOCOL_VERSION:
        raise WorkerProtocolError("unsupported protocol version")
    if message.get("event_type") not in _EVENT_TYPES or not isinstance(message.get("payload"), dict):
        raise WorkerProtocolError("invalid message shape")
    if not isinstance(message.get("sequence"), int) or message["sequence"] < 1:
        raise WorkerProtocolError("invalid sequence")
    return message


def sanitized_worker_environment(base: dict[str, str] | None = None) -> dict[str, str]:
    """保留 Windows 所需最小環境，排除主程序 GIS native runtime 注入。

    ARCGIS_WORKSPACE_ROOT（第 7 個變數）必須放行：worker 端的工作區路徑
    邊界政策（SA-01/KF-015）靠它決定合法根目錄，未設定即預設拒絕。
    """
    source = base if base is not None else os.environ
    allowed = ("SYSTEMROOT", "WINDIR", "COMSPEC", "TEMP", "TMP", "USERPROFILE",
               "ARCGIS_WORKSPACE_ROOT")
    return {key: source[key] for key in allowed if source.get(key)}
