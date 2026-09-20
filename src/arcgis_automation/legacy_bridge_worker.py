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

from arcgis_automation.adapters.arcpy_adapter_utils import MissingSeedProjectError
from arcgis_automation.adapters.arcpy_legacy_adapter import ArcMapLegacyAdapter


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


def _handle(request):
    method = request["method"]
    adapter = ArcMapLegacyAdapter()

    if method == "read_state":
        return adapter.read_state(request["project_path"])
    if method == "propose_change":
        return adapter.propose_change(
            request["project_path"], request["change_spec"], request["preview_path"]
        )
    if method == "confirm_commit":
        dry_run = request.get("dry_run", False)
        return adapter.confirm_commit(
            request["project_path"], request["change_spec"], dry_run=dry_run
        )
    if method == "product_info":
        import arcpy
        return {"product_info": arcpy.ProductInfo()}
    raise ValueError("unknown method: %s" % method)


def main():
    # Python 2.7 sys.stdin in text mode may decode bytes with the wrong
    # console codepage (e.g. cp950 on TW Windows), mangling UTF-8 Chinese
    # paths. Read raw bytes via os.read and decode UTF-8 ourselves.
    raw = os.read(0, 10 * 1024 * 1024)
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
        # ArcPy 物件（Geometry / Cursor / Row）無法 JSON 序列化時，
        # 不要讓 traceback 吞掉結構化訊息。傳回自訂錯誤型別與簡短說明，
        # 讓 Python 3 端的 _call() 可以包裝成 BridgeError 而不只是 dump traceback。
        print(json.dumps({
            "ok": False,
            "error_type": "SerializationError",
            "error_message": "結果無法序列化為 JSON: %s" % _safe_repr(exc),
        }))
    except Exception as exc:
        import arcpy as _arcpy
        try:
            # arcpy.ExecuteError 是 GP 工具執行失敗的專屬例外（ERROR 000xxx），
            # 獨立分類成 GeoprocessingError（SEV2），讓呼叫端能拿到 user_hint。
            if isinstance(exc, _arcpy.ExecuteError):
                msgs = "\n".join(exc.messages) if hasattr(exc, "messages") else str(exc)
                print(json.dumps({
                    "ok": False,
                    "error_type": "GeoprocessingError",
                    "error_message": msgs,
                    "traceback": "(arcpy ExecuteError)",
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
                    "traceback": tb,
                }
            )
        )


if __name__ == "__main__":
    main()
