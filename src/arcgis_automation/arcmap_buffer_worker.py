# -*- coding: utf-8 -*-
"""ArcMap Python 2.7 compatible 的白名單 Buffer JSONL worker。"""
from __future__ import print_function

import json
import os
import sys

PROTOCOL_VERSION = "1.0"


def _event(event_type, run_id, sequence, payload):
    return {"protocol_version": PROTOCOL_VERSION, "event_type": event_type,
            "run_id": run_id, "sequence": sequence, "payload": payload}


def execute_request(request, arcpy_module):
    """回傳 events；測試可注入 fake arcpy，正式入口才 import arcpy。"""
    run_id = request.get("run_id", "")
    payload = request.get("payload", {})
    start = int(payload.get("start_sequence", 1))
    events = [_event("ACCEPTED", run_id, start, {})]
    if payload.get("tool_id") != "buffer":
        return events + [_event("ERROR", run_id, start + 1, {"normalized_error": "UNSUPPORTED_TOOL"}),
                         _event("FINISHED", run_id, start + 2, {"status": "failed"})]
    args = payload.get("arguments", {})
    required = ("input_layer", "output_path", "distance")
    if any(key not in args for key in required):
        return events + [_event("ERROR", run_id, start + 1, {"normalized_error": "VALIDATION_FAILED"}),
                         _event("FINISHED", run_id, start + 2, {"status": "failed"})]
    if arcpy_module.Exists(args["output_path"]):
        return events + [_event("ERROR", run_id, start + 1, {"normalized_error": "OUTPUT_EXISTS"}),
                         _event("FINISHED", run_id, start + 2, {"status": "failed"})]
    events.append(_event("STARTED", run_id, start + 1, {}))
    events.append(_event("PROGRESS", run_id, start + 2, {"kind": "STEP_BASED", "completed": 0, "total": 1}))
    try:
        distance = args["distance"]
        value = "%s %s" % (distance["value"], distance["unit"])
        arcpy_module.Buffer_analysis(args["input_layer"], args["output_path"], value)
        events.append(_event("RESULT", run_id, start + 3, {"outputs": [{"path": args["output_path"]}]}))
        events.append(_event("FINISHED", run_id, start + 4, {"status": "succeeded"}))
    except Exception as exc:
        events.append(_event("ERROR", run_id, start + 3, {"normalized_error": "ARCPY_EXECUTION_ERROR", "raw_error": repr(exc)}))
        events.append(_event("FINISHED", run_id, start + 4, {"status": "failed"}))
    return events


def _write_events(events):
    """以明確 UTF-8 位元組寫出事件，禁止自動編碼失敗。

    Py2.7 的 `sys.stdout` 預設編碼在 pipe 下是 ascii，`ensure_ascii=False` 產生的
    中文路徑會讓 `write(unicode)` 拋 UnicodeEncodeError，導致 worker exit 1 ——
    即使 Buffer 已成功執行、輸出已落盤，客戶端也只會看到 crash，看不到 RESULT。
    SPEC §21 規定 Worker Protocol 為 UTF-8 transport，因此這裡一律編碼成 UTF-8 位元組。
    """
    stream = getattr(sys.stdout, "buffer", None) or sys.stdout
    for event in events:
        stream.write(json.dumps(event, ensure_ascii=False).encode("utf-8") + b"\n")
    sys.stdout.flush()


def main():
    raw = sys.stdin.readline()
    try:
        request = json.loads(raw.decode("utf-8") if hasattr(raw, "decode") else raw)
        import arcpy
        events = execute_request(request, arcpy)
    except Exception as exc:
        run_id = locals().get("request", {}).get("run_id", "")
        events = [_event("ERROR", run_id, 1, {"normalized_error": "WORKER_REQUEST_ERROR", "raw_error": repr(exc)}),
                  _event("FINISHED", run_id, 2, {"status": "failed"})]
    _write_events(events)


if __name__ == "__main__":
    main()
