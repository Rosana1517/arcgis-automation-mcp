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
import locale
import os
import traceback
import time

from arcgis_automation.adapters.arcpy_adapter_utils import MissingSeedProjectError
from arcgis_automation.adapters.arcpy_legacy_adapter import ArcMapLegacyAdapter
from arcgis_automation.legacy_bridge_diagnostics import install as install_diagnostics


def _safe_repr(exc):
    """2026-08-20 實測抓到：繁體中文 Windows 上，str(exc)／traceback.format_exc()
    對含中文的例外訊息會在好幾個不同地方觸發隱式 ascii/utf-8 編碼轉換失敗（試過
    好幾種手動解碼方式都在不同位置炸開，判斷是 Python 2 + 中文 Windows 這個組合
    本身的坑，不值得繼續在這裡深究）。改用 repr()——Python 2 的 repr() 對 str 物件
    保證只輸出 ASCII（非 ASCII 位元組會被跳脫成 \\xXX），犧牲錯誤訊息的中文可讀性，
    換取「一定能序列化成功」這個更重要的保證，不讓錯誤回報這一步本身變成新的當機點。
    """
    try:
        return repr(exc)
    except Exception:  # 連 repr 都失敗的極端情況，保底用最陽春的表示法
        return "{0}(unrepresentable)".format(type(exc).__name__)


def _safe_text(value):
    """把 Python 2 的 CP950 bytes 安全轉成 unicode，供 JSON 輸出。"""
    try:
        unicode_type = unicode
    except NameError:
        unicode_type = str
    if isinstance(value, unicode_type):
        return value
    if isinstance(value, bytes):
        for encoding in ("utf-8", locale.getpreferredencoding() or "cp950", "cp950"):
            try:
                return value.decode(encoding)
            except (UnicodeDecodeError, LookupError):
                pass
        return repr(value)
    try:
        return unicode_type(value)
    except Exception:
        return repr(value)


def _gp_diagnostics(arcpy_module, request):
    """回傳 ArcPy GP 原始訊息與最小執行上下文；診斷失敗時不遮蔽原錯誤。"""
    diagnostics = {}
    for level, key in ((2, "messages_severe"), (0, "messages_all")):
        try:
            diagnostics[key] = _safe_text(arcpy_module.GetMessages(level) or "")
        except Exception as exc:
            diagnostics[key] = _safe_text("GetMessages(%s) failed: %s" % (level, _safe_repr(exc)))
    try:
        diagnostics["cwd"] = _safe_text(os.getcwd())
    except Exception:
        diagnostics["cwd"] = "(unavailable)"
    try:
        env = arcpy_module.env
        diagnostics["arcpy_env"] = {
            "workspace": _safe_text(getattr(env, "workspace", "")),
            "scratchWorkspace": _safe_text(getattr(env, "scratchWorkspace", "")),
            "scratchGDB": _safe_text(getattr(env, "scratchGDB", "")),
            "overwriteOutput": bool(getattr(env, "overwriteOutput", False)),
        }
    except Exception as exc:
        diagnostics["arcpy_env_error"] = _safe_text(_safe_repr(exc))
    try:
        diagnostics["install_info"] = arcpy_module.GetInstallInfo()
    except Exception:
        diagnostics["install_info"] = {}
    try:
        diagnostics["project_path"] = _safe_text(request.get("project_path", ""))
        change = request.get("change_spec") or {}
        diagnostics["action"] = _safe_text(change.get("action", ""))
        diagnostics["output_path"] = _safe_text(change.get("output_path", ""))
        diagnostics["data_path"] = _safe_text(change.get("data_path", ""))
        diagnostics["output_dir"] = _safe_text(change.get("output_dir", ""))
        diagnostics["bridge_xy_output_dir"] = _safe_text(
            change.get("_arcgis_bridge_xy_output_dir", "")
        )
    except Exception:
        diagnostics["request_context"] = "unavailable"
    if request.get("_listfields_probe") is not None:
        diagnostics["listfields_probe"] = request.get("_listfields_probe")
    if request.get("_copyfeatures_probe") is not None:
        diagnostics["copyfeatures_probe"] = request.get("_copyfeatures_probe")
    if request.get("_featuretopoint_probe") is not None:
        diagnostics["featuretopoint_probe"] = request.get("_featuretopoint_probe")
    # KML 診斷：確認 datasource 是在 MXD 載入、mapping layer，還是
    # fallback SearchCursor 階段失效；只讀取狀態，不改動 MXD 或資料集。
    try:
        change = request.get("change_spec") or {}
        if change.get("action") == "kml_export":
            import arcpy as _arcpy
            project = request.get("project_path", "")
            layer_name = change.get("layer", "")
            kml_probe = {"project_path": _safe_text(project), "layer_name": _safe_text(layer_name), "layers": []}
            mxd = _arcpy.mapping.MapDocument(project)
            try:
                for frame in _arcpy.mapping.ListDataFrames(mxd):
                    for layer in _arcpy.mapping.ListLayers(mxd, layer_name, frame):
                        ds = getattr(layer, "dataSource", "")
                        item = {"name": _safe_text(getattr(layer, "name", "")),
                                "data_source": _safe_text(ds)}
                        try:
                            item["os_path_exists"] = bool(os.path.exists(ds))
                        except Exception:
                            item["os_path_exists"] = False
                        try:
                            item["arcpy_exists"] = bool(_arcpy.Exists(ds))
                        except Exception as exc:
                            item["arcpy_exists_error"] = _safe_text(_safe_repr(exc))
                        # 只讀候選：若 MXD datasource 指向不存在位置，測試同名
                        # dataset 是否存在於 MXD 所在目錄，並以 SearchCursor 驗證可讀性。
                        try:
                            candidate = os.path.join(os.path.dirname(project), os.path.basename(ds))
                            candidate_item = {"path": _safe_text(candidate),
                                              "os_path_exists": bool(os.path.exists(candidate)),
                                              "arcpy_exists": bool(_arcpy.Exists(candidate))}
                            if candidate_item["arcpy_exists"]:
                                count = 0
                                with _arcpy.da.SearchCursor(candidate, ["OID@"]) as cursor:
                                    for _row in cursor:
                                        count += 1
                                candidate_item["search_cursor_readable"] = True
                                candidate_item["row_count"] = count
                            else:
                                candidate_item["search_cursor_readable"] = False
                            item["same_directory_candidate"] = candidate_item
                        except Exception as exc:
                            item["same_directory_candidate_error"] = _safe_text(_safe_repr(exc))
                        kml_probe["layers"].append(item)
            finally:
                del mxd
            diagnostics["kml_datasource_probe"] = kml_probe
    except Exception as exc:
        diagnostics["kml_datasource_probe_error"] = _safe_text(_safe_repr(exc))
    # 編輯／欄位診斷：只讀取目標 layer 的 datasource 與欄位，協助分離
    # datasource 解析失敗、欄位不存在與 adapter 後續錯誤。
    try:
        change = request.get("change_spec") or {}
        if change.get("action") in ("add_field", "calculate_field", "add_feature", "start_editing"):
            import arcpy as _arcpy
            project = request.get("project_path", "")
            layer_name = change.get("layer", "")
            probe = {"project_path": _safe_text(project), "layer_name": _safe_text(layer_name), "layers": []}
            mxd = _arcpy.mapping.MapDocument(project)
            try:
                for frame in _arcpy.mapping.ListDataFrames(mxd):
                    for layer in _arcpy.mapping.ListLayers(mxd, layer_name, frame):
                        ds = getattr(layer, "dataSource", "")
                        item = {"name": _safe_text(getattr(layer, "name", "")),
                                "data_source": _safe_text(ds),
                                "os_path_exists": bool(os.path.exists(ds)),
                                "arcpy_exists": bool(_arcpy.Exists(ds))}
                        try:
                            item["fields"] = [_safe_text(f.name) for f in _arcpy.ListFields(ds)]
                        except Exception as exc:
                            item["list_fields_error"] = _safe_text(_safe_repr(exc))
                        probe["layers"].append(item)
            finally:
                del mxd
            diagnostics["editing_datasource_probe"] = probe
    except Exception as exc:
        diagnostics["editing_datasource_probe_error"] = _safe_text(_safe_repr(exc))
    return diagnostics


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
