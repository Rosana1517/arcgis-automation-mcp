# -*- coding: utf-8 -*-
"""ArcMap Python 2.7 compatible 的白名單 kml_export JSONL worker 分支。

由 arcmap_buffer_worker.py 的 execute_request 在 tool_id == "kml_export" 時
委派（Buffer worker 260 行，再漲會破 300 行上限，故拆出）。事件協定、
取消語意、邊界政策與 Buffer 分支完全同構；實作成業轉交 legacy adapter 的
_apply_kml_export（LayerToKML 原生 + pure-Python fallback），本檔只負責
worker 協定與護欄（邊界／副檔名／OUTPUT_EXISTS／取消）。
"""
from __future__ import print_function

import os
import sys
import time

PROTOCOL_VERSION = "1.0"

_KML_EXTENSIONS = (".kml", ".kmz")
_CANCEL_ACK_WINDOW_SECONDS = 2.0
_CANCEL_ACK_POLL_SECONDS = 0.01

_BOUNDARY_ERROR_CODES = {
    "project_path": "PROJECT_PATH_OUTSIDE_WORKSPACE",
    "output_path": "OUTPUT_PATH_OUTSIDE_WORKSPACE",
}

if sys.version_info[0] < 3:
    _STRING_TYPES = (str, unicode)  # noqa: F821 -- Python 2.7 相容：unicode 只在 Py2 存在
else:
    _STRING_TYPES = (str,)


def _event(event_type, run_id, sequence, payload):
    return {"protocol_version": PROTOCOL_VERSION, "event_type": event_type,
            "run_id": run_id, "sequence": sequence, "payload": payload}


def _workspace_paths():
    """工作區邊界 helper；雙模式匯入（套件模式／ArcMap 腳本模式）。"""
    import importlib
    try:
        return importlib.import_module("arcgis_automation.workspace_paths")
    except ImportError:
        return importlib.import_module("workspace_paths")


def _legacy_adapter_module():
    """含 _apply_kml_export 的 legacy adapter。

    adapter 在 adapters/ 子套件、且用絕對套件匯入（from arcgis_automation.
    adapters...），所以必須把 src/（套件父目錄）放進 sys.path——worker 以
    `python arcmap_buffer_worker.py` 啟動時 sys.path[0] 只是本檔目錄，
    沒有 src。Buffer 分支不碰 adapter 所以沒暴露這個問題。
    """
    import importlib
    pkg_dir = os.path.dirname(os.path.abspath(__file__))   # .../src/arcgis_automation
    src_dir = os.path.dirname(pkg_dir)                      # .../src
    if src_dir not in sys.path:
        sys.path.insert(0, src_dir)
    return importlib.import_module("arcgis_automation.adapters.arcpy_legacy_adapter")


def _await_cancel(watch):
    """有界等待取消旗標（與 Buffer worker 同構）；watch 為 None 時直接 False。"""
    if watch is None:
        return False
    deadline = time.time() + _CANCEL_ACK_WINDOW_SECONDS
    while not watch.cancel_requested():
        if time.time() >= deadline:
            return False
        time.sleep(_CANCEL_ACK_POLL_SECONDS)
    return True


def _reject(events, run_id, sequence, code, reason=""):
    events.append(_event("ERROR", run_id, sequence, {"normalized_error": code, "reason": reason}))
    events.append(_event("FINISHED", run_id, sequence + 1, {"status": "failed"}))
    return events


def kml_export_events(request, arcpy_module, workspace_root=None, cancel_watch=None):
    """kml_export 分支：護欄 → adapter._apply_kml_export → 協定事件串。

    真機事實（2026-10-18 實測）：ArcMap 10.4.1 的 LayerToKML 對 .kml 輸出
    報 ERROR 000840/000814，adapter 自動改走 pure-Python fallback；.kmz 輸出
    原生通道可用（產出含 doc.kml + 符號 PNG 的 ZIP）。
    """
    run_id = request.get("run_id", "")
    payload = request.get("payload", {})
    start = int(payload.get("start_sequence", 1))
    events = [_event("ACCEPTED", run_id, start, {})]
    args = payload.get("arguments", {})

    required = ("project_path", "layer", "output_path")
    if any(key not in args for key in required):
        return _reject(events, run_id, start + 1, "VALIDATION_FAILED", "missing required keys")
    project_path, layer, output_path = args["project_path"], args["layer"], args["output_path"]
    if not all(isinstance(v, _STRING_TYPES) and v for v in (project_path, layer, output_path)):
        return _reject(events, run_id, start + 1, "VALIDATION_FAILED", "arguments must be non-empty strings")

    boundary = _workspace_paths()
    root = workspace_root if workspace_root is not None else boundary.resolve_workspace_root()
    try:
        # layer 是 bare 圖層名（不指向檔案系統位置），require_path_like=True 直接放行。
        boundary.ensure_path_within_workspace(project_path, root=root, role="project_path")
        boundary.ensure_path_within_workspace(output_path, root=root, role="output_path")
    except boundary.WorkspaceBoundaryError as error:
        code = "WORKSPACE_ROOT_UNSET" if error.reason == "root_unset" \
            else _BOUNDARY_ERROR_CODES.get(error.role, "OUTPUT_PATH_OUTSIDE_WORKSPACE")
        return _reject(events, run_id, start + 1, code, str(error))

    if not os.path.isfile(project_path):
        return _reject(events, run_id, start + 1, "PROJECT_NOT_FOUND", project_path)
    if os.path.splitext(output_path)[1].lower() not in _KML_EXTENSIONS:
        return _reject(events, run_id, start + 1, "UNSUPPORTED_EXTENSION", output_path)
    if arcpy_module.Exists(output_path):
        return _reject(events, run_id, start + 1, "OUTPUT_EXISTS", output_path)
    if _await_cancel(cancel_watch):
        events.append(_event("CANCEL_ACK", run_id, start + 1, {}))
        events.append(_event("CLEANUP", run_id, start + 2,
                             {"status": "nothing_to_clean", "removed": [], "retained": []}))
        events.append(_event("FINISHED", run_id, start + 3, {"status": "cancelled"}))
        return events

    events.append(_event("STARTED", run_id, start + 1, {}))
    events.append(_event("PROGRESS", run_id, start + 2,
                         {"kind": "STEP_BASED", "completed": 0, "total": 1}))
    try:
        adapter_module = _legacy_adapter_module()
        adapter = adapter_module.ArcMapLegacyAdapter(arcpy_module)
        mxd = arcpy_module.mapping.MapDocument(project_path)
        data_frames = arcpy_module.mapping.ListDataFrames(mxd)
        if not data_frames:
            raise RuntimeError("mxd 沒有 data frame：%s" % project_path)
        # _mxd_path 供 fallback 的 dataSource 修復（相對路徑汙染時同目錄找回）。
        change_spec = {"action": "kml_export", "layer": layer, "output_path": output_path,
                       "_mxd_path": project_path}
        summary = adapter_module._apply_kml_export(adapter, data_frames[0], change_spec)
        del mxd
        if isinstance(summary, dict) and summary.get("unsupported_options"):
            return _reject(events, run_id, start + 3, "UNSUPPORTED_OPTIONS",
                           str(summary["unsupported_options"]))
    except Exception as exc:
        events.append(_event("ERROR", run_id, start + 3,
                             {"normalized_error": "ARCPY_EXECUTION_ERROR", "raw_error": repr(exc)}))
        events.append(_event("FINISHED", run_id, start + 4, {"status": "failed"}))
        return events

    if _await_cancel(cancel_watch):
        removed = []
        try:
            if os.path.exists(output_path):
                os.remove(output_path)
                removed = [output_path]
        except OSError:
            pass
        events.append(_event("CANCEL_ACK", run_id, start + 3, {}))
        events.append(_event("CLEANUP", run_id, start + 4,
                             {"status": "cleaned", "removed": removed, "retained": []}))
        events.append(_event("FINISHED", run_id, start + 5, {"status": "cancelled"}))
        return events

    events.append(_event("RESULT", run_id, start + 3,
                         {"outputs": [{"path": output_path}],
                          "summary": summary.get("summary", "") if isinstance(summary, dict) else ""}))
    events.append(_event("FINISHED", run_id, start + 4, {"status": "succeeded"}))
    return events
