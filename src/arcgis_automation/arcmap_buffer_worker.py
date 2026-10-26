# -*- coding: utf-8 -*-
"""ArcMap Python 2.7 compatible 的白名單 Buffer JSONL worker（含取消語意）。"""
from __future__ import print_function

import json
import os
import sys
import threading
import time

PROTOCOL_VERSION = "1.0"

_BOUNDARY_ERROR_CODES = {
    "input_layer": "INPUT_PATH_OUTSIDE_WORKSPACE",
    "output_path": "OUTPUT_PATH_OUTSIDE_WORKSPACE",
}

# D-019：DistanceError.reason → 正規化錯誤碼；缺鍵是 schema 違反（不是語意
# 違反）故對應 VALIDATION_FAILED；未知 reason 同樣回落 VALIDATION_FAILED。
_DISTANCE_ERROR_CODES = {
    "missing_key": "VALIDATION_FAILED",
    "invalid_value": "INVALID_DISTANCE_VALUE",
    "invalid_unit": "INVALID_DISTANCE_UNIT",
}

if sys.version_info[0] < 3:
    _STRING_TYPES = (str, unicode)  # noqa: F821 -- Python 2.7 相容：unicode 只在 Py2 存在
else:
    _STRING_TYPES = (str,)


def _event(event_type, run_id, sequence, payload):
    return {"protocol_version": PROTOCOL_VERSION, "event_type": event_type,
            "run_id": run_id, "sequence": sequence, "payload": payload}


def _workspace_paths():
    """取用工作區邊界 helper；ArcMap 腳本模式（sys.path[0]=本檔目錄）下
    arcgis_automation 套件不可見，退回匯入同目錄的 workspace_paths。"""
    import importlib
    try:
        return importlib.import_module("arcgis_automation.workspace_paths")
    except ImportError:
        return importlib.import_module("workspace_paths")


def _distance_contract():
    """取用 distance 契約 helper；ArcMap 腳本模式下退回同目錄的 distance_contract。"""
    import importlib
    try:
        return importlib.import_module("arcgis_automation.distance_contract")
    except ImportError:
        return importlib.import_module("distance_contract")


def _boundary_error_code(error):
    """WorkspaceBoundaryError → 正規化錯誤碼（對齊 QA 測試計畫）。"""
    if error.reason == "root_unset":
        return "WORKSPACE_ROOT_UNSET"
    return _BOUNDARY_ERROR_CODES.get(error.role, "OUTPUT_PATH_OUTSIDE_WORKSPACE")


# shapefile 的輸出是一整組（主檔 .shp + sidecar），只刪主檔會留下孤兒
# .shx/.dbf——ArcMap 會把它當破損 shapefile 誤載（POC 5.4：四件一組狀態
# 必須一致，不得留孤兒）。取消後的 graceful cleanup 要連家族一起刪。
_SIDECAR_EXTENSIONS = (".shx", ".dbf", ".prj", ".cpg")


def _discard_partial_output(output_path):
    """取消後刪除輸出家族（主檔 + shapefile sidecar），回傳 removed 清單。

    GP 後取消時 arcpy 其實已把整組產出寫完（取消在使用者請求層生效）——
    留一半比不留更危險，所以整組一起清。刪除失敗不掩蓋取消事件本身。
    """
    removed = []
    stem = os.path.splitext(output_path)[0]
    for candidate in [output_path] + [stem + ext for ext in _SIDECAR_EXTENSIONS]:
        try:
            if os.path.exists(candidate):
                os.remove(candidate)
                removed.append(candidate)
        except OSError:
            pass
    return removed


class _CancelWatch(object):
    """取消旗標物件；watcher 執行緒只設旗標，事件一律由主執行緒在檢查點發出。

    架構限制（如實記錄，不是實作偏好）：Py2.7 Windows 管線無非阻塞讀取
    （select 只支援 socket），arcpy 阻塞中無法被中斷——CANCEL_ACK 最早只能在
    GP 呼叫返回後的檢查點發出。且 arcpy 全程持 GIL，旗標可能遲至 GP 返回後
    才設上：檢查點一律走 _await_cancel 的有界窗口（KF-033）等它，不靠
    運氣。
    """

    def __init__(self):
        self._cancelled = threading.Event()

    def cancel_requested(self):
        return self._cancelled.is_set()

    def request_cancel(self):
        self._cancelled.set()


def _start_cancel_watcher(run_id, watch):
    """daemon 執行緒逐行讀 stdin；CANCEL_REQUEST（run_id 相符或空）→ 設旗標。"""
    def _listen():
        while True:
            line = sys.stdin.readline()
            if not line:
                return
            try:
                message = json.loads(line.decode("utf-8") if hasattr(line, "decode") else line)
            except ValueError:
                continue
            if message.get("event_type") != "CANCEL_REQUEST":
                continue
            if run_id and message.get("run_id") not in (run_id, ""):
                continue
            watch.request_cancel()
    thread = threading.Thread(target=_listen)
    thread.daemon = True
    thread.start()
    return thread


# KF-033：檢查點前的取消確認窗口。真機實測（2026-10-16，10k 點 500m Buffer，
# .tmp/probe_cancel_timing.py）：arcpy 的 Buffer_analysis 全程持 GIL——watcher
# 的 readline 雖在 GP 中途就收到 CANCEL_REQUEST 的位元組卻排不到 GIL；GP 返回
# 後檢查點在微秒級就執行，旗標總是遲 ~5ms 才設上，「GP 中途取消」因此恆降級
# 成 succeeded（cancel_run 還會誤回 cancelled_cooperatively——execution_runtime
# 有對稱防護）。兩個檢查點前輪詢旗標最多一個窗口：取消在途中抵達就能被忠實
# 執行（CANCEL_ACK + 清除部分輸出 + FINISHED{cancelled}）；無取消時每個檢查
# 點只多花一個窗口（輪詢的 sleep 讓出 GIL，watcher 隨即在窗口內完成設旗）。
_CANCEL_ACK_WINDOW_SECONDS = 0.3
_CANCEL_ACK_POLL_SECONDS = 0.01


def _await_cancel(watch):
    """有界等待 watcher 設上取消旗標；watch 為 None（無取消支援）時直接 False。"""
    if watch is None:
        return False
    deadline = time.time() + _CANCEL_ACK_WINDOW_SECONDS
    while not watch.cancel_requested():
        if time.time() >= deadline:
            return False
        time.sleep(_CANCEL_ACK_POLL_SECONDS)
    return True


def execute_request(request, arcpy_module, workspace_root=None, cancel_watch=None):
    """回傳 events；測試可注入 fake arcpy，正式入口才 import arcpy。

    workspace_root 為 None 時讀 ARCGIS_WORKSPACE_ROOT；未設定即預設拒絕
    （fail closed，WORKSPACE_ROOT_UNSET）。邊界檢查在任何 arcpy 呼叫之前。
    distance 在邊界檢查後、Exists 前 canonicalize（D-019）：dict 缺鍵 →
    VALIDATION_FAILED（schema 違反），值域／單位違反 → INVALID_DISTANCE_*，
    舊字串形式 "500 Meters" 由轉換器接受。

    cancel_watch：有 .cancel_requested() -> bool 的物件（None=無取消支援）。
    兩個檢查點（_await_cancel 的有界窗口，見 KF-033 註解）：GP 之前（什麼都
    沒做→nothing_to_clean）與 GP 成功之後（刪部分輸出→cleaned）。arcpy 阻塞
    中無法中斷，見 _CancelWatch 說明。
    """
    run_id = request.get("run_id", "")
    payload = request.get("payload", {})
    tool_id = payload.get("tool_id")
    # kml_export 的協定實作拆在獨立檔（Buffer worker 已 260 行，再漲會破 300
    # 行紅線）。兩者共用同一支 worker script／同一條 transport：這裡只做委派，
    # 事件協定、取消語意、邊界政策由 arcmap_kml_worker 完全同構地處理。
    if tool_id == "kml_export":
        try:
            from arcgis_automation.arcmap_kml_worker import kml_export_events
        except ImportError:  # ArcMap 腳本模式：sys.path[0]=本檔目錄
            from arcmap_kml_worker import kml_export_events
        return kml_export_events(request, arcpy_module,
                                 workspace_root=workspace_root, cancel_watch=cancel_watch)
    start = int(payload.get("start_sequence", 1))
    events = [_event("ACCEPTED", run_id, start, {})]
    if tool_id != "buffer":
        return events + [_event("ERROR", run_id, start + 1, {"normalized_error": "UNSUPPORTED_TOOL"}),
                         _event("FINISHED", run_id, start + 2, {"status": "failed"})]
    args = payload.get("arguments", {})
    required = ("input_layer", "output_path", "distance")
    if any(key not in args for key in required):
        return events + [_event("ERROR", run_id, start + 1, {"normalized_error": "VALIDATION_FAILED"}),
                         _event("FINISHED", run_id, start + 2, {"status": "failed"})]
    boundary = _workspace_paths()
    root = workspace_root if workspace_root is not None else boundary.resolve_workspace_root()
    input_layer, output_path = args["input_layer"], args["output_path"]
    if not isinstance(input_layer, _STRING_TYPES) or not isinstance(output_path, _STRING_TYPES):
        return events + [_event("ERROR", run_id, start + 1, {"normalized_error": "VALIDATION_FAILED"}),
                         _event("FINISHED", run_id, start + 2, {"status": "failed"})]
    try:
        boundary.ensure_path_within_workspace(
            input_layer, root=root, role="input_layer", require_path_like=True)
        boundary.ensure_path_within_workspace(output_path, root=root, role="output_path")
    except boundary.WorkspaceBoundaryError as error:
        return events + [
            _event("ERROR", run_id, start + 1, {"normalized_error": _boundary_error_code(error)}),
            _event("FINISHED", run_id, start + 2, {"status": "failed"})]
    contract = _distance_contract()
    try:
        distance = contract.canonicalize_distance(args["distance"])
    except contract.DistanceError as error:
        code = _DISTANCE_ERROR_CODES.get(error.reason, "VALIDATION_FAILED")
        return events + [
            _event("ERROR", run_id, start + 1, {"normalized_error": code}),
            _event("FINISHED", run_id, start + 2, {"status": "failed"})]
    if arcpy_module.Exists(args["output_path"]):
        return events + [_event("ERROR", run_id, start + 1, {"normalized_error": "OUTPUT_EXISTS"}),
                         _event("FINISHED", run_id, start + 2, {"status": "failed"})]
    if _await_cancel(cancel_watch):
        return events + [
            _event("CANCEL_ACK", run_id, start + 1, {}),
            _event("CLEANUP", run_id, start + 2,
                   {"status": "nothing_to_clean", "removed": [], "retained": []}),
            _event("FINISHED", run_id, start + 3, {"status": "cancelled"})]
    events.append(_event("STARTED", run_id, start + 1, {}))
    events.append(_event("PROGRESS", run_id, start + 2, {"kind": "STEP_BASED", "completed": 0, "total": 1}))
    try:
        value = "%s %s" % (distance["value"], distance["unit"])
        arcpy_module.Buffer_analysis(args["input_layer"], args["output_path"], value)
        if _await_cancel(cancel_watch):
            removed = _discard_partial_output(args["output_path"])
            return events + [
                _event("CANCEL_ACK", run_id, start + 3, {}),
                _event("CLEANUP", run_id, start + 4,
                       {"status": "cleaned", "removed": removed, "retained": []}),
                _event("FINISHED", run_id, start + 5, {"status": "cancelled"})]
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
        watch = _CancelWatch()
        _start_cancel_watcher(request.get("run_id", ""), watch)
        events = execute_request(request, arcpy, cancel_watch=watch)
    except Exception as exc:
        run_id = locals().get("request", {}).get("run_id", "")
        events = [_event("ERROR", run_id, 1, {"normalized_error": "WORKER_REQUEST_ERROR", "raw_error": repr(exc)}),
                  _event("FINISHED", run_id, 2, {"status": "failed"})]
    _write_events(events)


if __name__ == "__main__":
    main()
