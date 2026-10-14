# -*- coding: utf-8 -*-
"""Python 2.7 worker：讀 stdin 的 JSON 指令，呼叫 ArcMapLegacyAdapter，結果印到 stdout。

補上已知問題 #2（Python 2.7/3 跨行程橋接）。這支腳本本身要放在 Python 2.7
（ArcMap 內建環境）下執行，由 Python 3 那邊的 ArcMapLegacyBridgeAdapter 用 subprocess
呼叫。輸入輸出都走 JSON，不依賴任何 Python 3 專屬語法（跟 arcpy_legacy_adapter.py
同樣要求 Python 2/3 相容）。

輸出只有最後一行是給呼叫端解析的 JSON——中間如果 arcpy 印了任何雜訊到 stdout，
呼叫端只取最後一行，不會被污染。
"""
from __future__ import print_function
from __future__ import unicode_literals

import json
import os
import traceback
import time

from arcgis_automation.adapters.arcpy_adapter_utils import MissingSeedProjectError
from arcgis_automation.adapters.arcpy_legacy_adapter import ArcMapLegacyAdapter
from arcgis_automation.legacy_bridge_diagnostics import install as install_diagnostics


# GP 診斷與 Py2 安全字串化住在姊妹模組 legacy_bridge_gp_diagnostics.py
# （拆檔維持 300 行上限）。ArcMap 腳本模式（sys.path[0] = 本檔目錄）下
# arcgis_automation 套件不可見，退回同目錄匯入——與 arcmap_buffer_worker.py
# 的雙模式取用同一套做法。
try:
    from arcgis_automation.legacy_bridge_gp_diagnostics import _gp_diagnostics, _safe_repr, _safe_text
except ImportError:
    from legacy_bridge_gp_diagnostics import _gp_diagnostics, _safe_repr, _safe_text


def _checkpoint(request, name, **details):
    """將 worker 進度以 JSON Lines 寫入呼叫端指定的 .tmp 診斷檔。

    只接受 request 內明確提供的路徑；不自行建立工作區、不寫入 stdout，
    也不記錄環境中的密鑰。這是 timeout 調查用診斷，不改變 ArcPy 業務流程。
    """
    path = request.get("_diagnostic_log") or os.environ.get("ARCGIS_LEGACY_DIAGNOSTIC_LOG")
    if not path:
        return
    event = {"ts": time.time(), "checkpoint": name}
    event.update(details)
    try:
        parent = os.path.dirname(path)
        if parent and not os.path.isdir(parent):
            return
        with open(path, "ab") as handle:
            line = json.dumps(event, ensure_ascii=True, sort_keys=True)
            handle.write((line + "\n").encode("utf-8"))
    except Exception:
        # 診斷不可影響正式 worker；主結果仍由原有流程回報。
        return


def _handle(request):
    method = request["method"]
    change_spec = request.get("change_spec") or {}
    if not request.get("_diagnostic_log") and os.environ.get("ARCGIS_LEGACY_DIAGNOSTIC_LOG"):
        request["_diagnostic_log"] = os.environ.get("ARCGIS_LEGACY_DIAGNOSTIC_LOG")
    if change_spec.get("_diagnostic_log") and not request.get("_diagnostic_log"):
        request["_diagnostic_log"] = change_spec.get("_diagnostic_log")
    _checkpoint(request, "worker.handle.enter", method=method,
                project_path=_safe_text(request.get("project_path", "")),
                action=_safe_text(change_spec.get("action", "")))
    if method in ("propose_change", "confirm_commit") and request.get("_diagnostic_log"):
        install_diagnostics(request, _checkpoint, _safe_text, _safe_repr)
    _checkpoint(request, "adapter.init.enter")
    adapter = ArcMapLegacyAdapter()
    _checkpoint(request, "adapter.init.exit")

    if method == "read_state":
        return adapter.read_state(request["project_path"])
    if method == "propose_change":
        _checkpoint(request, "adapter.propose_change.enter")
        return adapter.propose_change(
            request["project_path"], request["change_spec"], request["preview_path"]
        )
    if method == "confirm_commit":
        dry_run = request.get("dry_run", False)
        _checkpoint(request, "adapter.confirm_commit.enter", dry_run=bool(dry_run))
        return adapter.confirm_commit(
            request["project_path"], request["change_spec"], dry_run=dry_run
        )
    if method == "product_info":
        import arcpy
        return {"product_info": arcpy.ProductInfo()}
    raise ValueError("unknown method: %s" % method)


def _read_request_bytes(max_bytes=10 * 1024 * 1024, chunk_size=64 * 1024):
    """完整讀取 stdin，避免 pipe 分段時只取得第一個 chunk。

    Python 2.7 與 Python 3 都可執行；超過上限時在 worker 端拒絕，
    避免不受限的跨 runtime 記憶體配置。
    """
    chunks = []
    total = 0
    while True:
        chunk = os.read(0, chunk_size)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise ValueError("request exceeds maximum size: %s bytes" % max_bytes)
        chunks.append(chunk)
    return b"".join(chunks)


def main():
    # Python 2.7 sys.stdin in text mode may decode bytes with the wrong
    # console codepage (e.g. cp950 on TW Windows), mangling UTF-8 Chinese
    # paths. Read raw bytes via os.read and decode UTF-8 ourselves.
    raw = _read_request_bytes()
    request = json.loads(raw.decode("utf-8"))
    try:
        result = _handle(request)
        print(json.dumps({"ok": True, "result": result}))
    except MissingSeedProjectError as exc:
        # ⚠️ 不走下面 _safe_repr(exc) 那條路：exc.seed_path 這個路徑本身可能含
        # 中文（這個專案的資料夾名稱就是），repr() 會把它跟訊息文字一起轉成
        # \xXX 逃逸序列的一長串亂碼，訊息可讀性直接歸零（不是崩潰，是變成
        # 沒人看得懂的東西）。json.dumps 的預設 ensure_ascii=True 對 unicode
        # 字串一樣安全，但只傳最基本的 seed_path 欄位，完整的中文指引訊息交給
        # Python 3 那端的 arcpy_legacy_bridge_adapter.py 用同一份
        # build_missing_seed_message() 邏輯重新組出來。
        print(json.dumps({
            "ok": False,
            "error_type": "MissingSeedProjectError",
            "seed_path": exc.seed_path,
        }))
    except TypeError as exc:
        # 只有明確的 JSON 序列化 TypeError 才分類成 SerializationError；
        # 一般 TypeError 必須保留 traceback，否則會把真正的 adapter/ArcPy
        # 錯誤誤報成「結果無法序列化」，阻斷真機排錯。
        message = _safe_text(_safe_repr(exc))
        is_json_error = "json" in message.lower() or "serializ" in message.lower()
        try:
            import arcpy as _arcpy
            diagnostics = _gp_diagnostics(_arcpy, request)
        except Exception:
            diagnostics = {}
        print(json.dumps({
            "ok": False,
            "error_type": "SerializationError" if is_json_error else "TypeError",
            "error_message": message,
            "gp_diagnostics": diagnostics,
            "traceback": _safe_repr(traceback.format_exc()),
        }))
    except Exception as exc:
        import arcpy as _arcpy
        try:
            # arcpy.ExecuteError 是 GP 工具執行失敗的專屬例外（ERROR 000xxx），
            # 獨立分類成 GeoprocessingError（SEV2），讓呼叫端能拿到 user_hint。
            execute_error_type = getattr(_arcpy, "ExecuteError", None)
            if isinstance(execute_error_type, type) and isinstance(exc, execute_error_type):
                msgs = "\n".join(exc.messages) if hasattr(exc, "messages") else str(exc)
                print(json.dumps({
                    "ok": False,
                    "error_type": "GeoprocessingError",
                    "error_message": msgs,
                    "gp_diagnostics": _gp_diagnostics(_arcpy, request),
                    "traceback": _safe_repr(traceback.format_exc()),
                }))
                return
        except Exception:
            pass
        try:
            tb = repr(traceback.format_exc())
        except Exception:
            tb = "(traceback unrepresentable)"
        print(
            json.dumps(
                {
                    "ok": False,
                    "error_type": type(exc).__name__,
                    "error_message": _safe_repr(exc),
                    "gp_diagnostics": _gp_diagnostics(_arcpy, request),
                    "traceback": tb,
                }
            )
        )


if __name__ == "__main__":
    main()
