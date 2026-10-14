# -*- coding: utf-8 -*-
"""Worker 的 ArcPy GP 診斷支援（從 legacy_bridge_worker.py 拆出維持 300 行上限）。

這支模組會被 legacy_bridge_worker.py 匯入，兩邊最終都要跑在 ArcMap 內建的
Python 2.7 環境下，因此保持 Python 2/3 相容語法（不用型別註解、不用 f-string、
不用 pathlib）——語法錯了會在 ArcMap 真機直接炸開。

內容：_safe_repr／_safe_text（Py2 中文 Windows 的安全字串化）與
_gp_diagnostics（GP 錯誤訊息、arcpy.env、KML／編輯 datasource 探測）。
原模組重匯出這三個名字，呼叫端與測試零修改。
"""
from __future__ import print_function
from __future__ import unicode_literals

import locale
import os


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
