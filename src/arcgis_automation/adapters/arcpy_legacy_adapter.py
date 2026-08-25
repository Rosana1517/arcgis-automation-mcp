# -*- coding: utf-8 -*-
"""ArcMap Legacy Adapter，實作跟 GISAdapter Protocol 相同的三個方法。

spec: arcgis-automation-v1-spec.md Child Issue #5。

此檔案必須是 Python 2/3 相容語法（不用型別註解、不用 f-string），因為它最終要跑在
ArcMap 內建的 Python 2.7 環境下，不能跟 #4 共用直譯器。開發機沒有 Python 2.7 可測，
本檔案的測試在這台開發機上用 Python 3.9 跑（語法相容所以能 import），驗證的是邏輯
本身；真正對著 arcpy.mapping 的 Integration 測試需要 ArcMap 10.3/10.4.1 機器。

✅ 已解決：這個 Adapter 實際部署時跑在跟 MCPTools（#3，Python 3）不同的直譯器裡，
兩者之間的跨行程橋接見 legacy_bridge_worker.py（Python 2.7 端）與
adapters/arcpy_legacy_bridge_adapter.py（Python 3 端，實作同一個 GISAdapter Protocol，
內部透過 subprocess + JSON 呼叫這支 worker），2026-08-20 已在真實 ArcMap 10.3 機器上
端到端驗證過 read_state／propose_change 都能正確跨行程往返。

⚠️ 已知限制（2026-08-20 實測抓到並修正）：JSON 解碼在 Python 2 底下一律產生 unicode
字串；本檔案原本的中文錯誤訊息用的是 str（UTF-8 位元組）字面量，跟從 JSON 進來的
unicode 參數用 % 格式化混在一起時，Python 2 會用預設的 ascii 編碼去解碼 str 那一側，
遇到中文位元組就炸 UnicodeDecodeError。已加上 `from __future__ import unicode_literals`
讓整個檔案的字串常值統一是 unicode，從根本解決這個混型問題，不是繞過症狀。

⚠️ 已知限制：os.replace() 是 Python 3.3+ 才有的原子覆蓋寫入，Python 2.7 沒有這個
API；Windows 上 os.rename() 對已存在的目標檔案會直接丟例外（不像 POSIX 會覆蓋），
所以這裡改用「先刪除目標、再 rename」，中間會有極短暫的檔案不存在空窗，不是真正原子的
——這是 Python 2.7 + Windows 這個組合下的已知限制，等哪天不再需要支援 Python 2.7
就能換回 os.replace() 徹底解決。

⚠️ 已知限制（2026-08-20 在真實 ArcMap 10.3 機器上完整根查過）：add_layer 只接受
.lyr 檔案，不接受原始資料集（.shp 等）。原因：對原始資料集呼叫 arcpy.mapping.Layer()
或 arcpy.MakeFeatureLayer_management() 在這台機器上會讓進程無限期卡死（實測 150 秒
無回應），依序排除了資料本身、window station／互動桌面、殘留鎖定程序這幾種可能，
鎖定在這台機器的 ArcGIS Desktop 安裝在「幫原始資料自動產生預設符號」這一步本身壞掉，
不是我們程式碼邏輯的問題。已確認 .lyr 檔案（符號化已內建）不會觸發這個問題，
Layer() 建構＋AddLayer()＋完整 propose_change 流程都能在 1 秒內正常跑完，因此 v1
直接把這個限制收斂進 API 合約，見下方 _apply_change 的檢查。
"""
from __future__ import print_function
from __future__ import unicode_literals

import os
import shutil
import tempfile

_SUPPORTED_ACTIONS = frozenset(["add_layer", "set_symbology", "set_label", "export_layout"])

# export_layout 依 output_path 副檔名決定呼叫哪個 arcpy.mapping 匯出函式——2026-08-22
# 實測抓到：原本不管副檔名一律呼叫 ExportToPDF，要求 .png 的步驟會靜默不產生任何檔案
# （ArcMap 對副檔名不符的路徑不丟例外，只是不寫檔），confirm_commit 卻照樣回報成功。
_EXPORT_FUNCS_BY_EXTENSION = {".pdf": "ExportToPDF", ".png": "ExportToPNG"}

# arcpy.mapping 的符號化能力遠不如 arcpy.mp（Pro），v1 只支援透過整份 .lyr 檔案替換樣式，
# 不支援單一屬性微調——這是 arcpy.mapping.UpdateLayer 這個 API 本身的能力上限，不是刻意閹割。
_SUPPORTED_SYMBOLOGY_PARAM = "symbology_layer_file"


def _import_arcpy():
    import arcpy

    return arcpy


class UnsupportedActionError(Exception):
    """change_spec 的 action 完全不在 v1 支援範圍內。"""


class CommitWriteError(Exception):
    """confirm_commit 寫入最終檔案失敗時拋出（PRD 2026-08-25 錯誤復原機制）。

    見下方 confirm_commit 的實作註解：正常路徑是「saveACopy 到暫存檔 -> 刪除原檔
    -> rename 暫存檔到位」，如果 rename 這一步失敗、原檔又已經被刪除，沒有任何
    保護的話原檔會憑空消失——這個例外連同還原動作，保證呼叫端看到的最壞情況
    也只是「跟寫入前一樣的原檔」，而不是檔案不見。
    """


class LayerNotFoundError(Exception):
    """change_spec 指定的 layer 名稱在目前專案裡找不到。

    2026-08-22 code review 抓到：原本沒有這個例外類型，找不到圖層時
    ListLayers() 回傳空 list、直接 layers[0] 會丟 IndexError，沒有任何訊息
    看得出是哪個圖層名稱找錯——但這正是 plan_operations 已知會發生的情境
    （LLM 幻覺圖層名稱，見 project_state.md 已知問題 1a），不是理論風險。
    """


class ArcMapLegacyAdapter(object):
    def __init__(self, arcpy_module=None):
        self._arcpy = arcpy_module if arcpy_module is not None else _import_arcpy()

    def read_state(self, project_path):
        mxd = self._arcpy.mapping.MapDocument(project_path)
        data_frames = self._arcpy.mapping.ListDataFrames(mxd)
        df = data_frames[0]
        layers = self._arcpy.mapping.ListLayers(mxd, "", df)
        return {
            "layers": [layer.name for layer in layers],
            "data_frames": [d.name for d in data_frames],
        }

    def propose_change(self, project_path, change_spec, preview_path):
        mxd = self._arcpy.mapping.MapDocument(project_path)
        result = self._apply_change(mxd, change_spec)
        if result["unsupported_options"]:
            return {
                "diff_summary": "",
                "unsupported_options": result["unsupported_options"],
                "success": False,
            }

        # 只匯出預覽，不呼叫 mxd.save()——.mxd 檔案在這一步之後應該完全沒被動過。
        self._arcpy.mapping.ExportToPNG(mxd, preview_path)
        return {"diff_summary": result["summary"], "unsupported_options": [], "success": True}

    def confirm_commit(self, project_path, change_spec):
        mxd = self._arcpy.mapping.MapDocument(project_path)
        result = self._apply_change(mxd, change_spec)
        if result["unsupported_options"]:
            del mxd  # 見下方 ⚠️ 已知限制，不釋放的話 mxd 還握著 project_path 的檔案鎖
            return {"success": False, "unsupported_options": result["unsupported_options"]}

        tmp_dir = tempfile.mkdtemp()
        backup_path = project_path + ".bak"
        backed_up = False
        # 只有「還原成功」才清掉備份；還原失敗（極端情況）要留著當使用者最後
        # 的手動救援手段，不能被 finally 清掉。
        cleanup_backup = True
        try:
            tmp_path = os.path.join(tmp_dir, "commit.mxd")
            mxd.saveACopy(tmp_path)
            # ⚠️ 已知限制（2026-08-20 在真實 ArcMap 10.3 機器上實測抓到）：
            # arcpy.mapping.MapDocument() 開著的期間會一直鎖住 project_path 這個檔案，
            # 不先 del mxd 釋放，下面的 os.remove(project_path) 會丟
            # WindowsError: [Error 32] 檔案正由另一個程式使用。這是 arcpy.mapping 本身
            # 的行為，不是我們程式碼的邏輯錯誤，只有連真實 ArcMap 才測得出來。
            del mxd
            if os.path.exists(project_path):
                # 2026-08-25 補上：先把原檔備份起來，才刪除它。原本「刪除原檔 ->
                # rename 暫存檔到位」這兩步之間如果 rename 失敗（例如另一支程式
                # 剛好又搶著鎖住 project_path），原檔已經被刪光、暫存檔也還沒能
                # 佔到目標路徑，什麼都補救不回來——這正是 PRD 錯誤復原機制要堵的
                # 那個空窗。
                shutil.copy2(project_path, backup_path)
                backed_up = True
                os.remove(project_path)
            try:
                os.rename(tmp_path, project_path)
            except OSError as rename_error:
                if not backed_up:
                    raise CommitWriteError(
                        "寫入最終檔案失敗，原檔案本來就不存在無需還原：%s（原因：%s）"
                        % (project_path, rename_error)
                    )
                try:
                    shutil.copy2(backup_path, project_path)
                except OSError as restore_error:
                    # 還原也失敗是最壞情況：原檔可能真的遺失了，備份是唯一線索，
                    # 絕對不能被下面的 finally 清掉，訊息要講清楚備份還在哪。
                    cleanup_backup = False
                    raise CommitWriteError(
                        "寫入最終檔案失敗（%s），且還原備份也失敗（%s）："
                        "原檔可能已遺失，備份仍保留在 %s，請手動處理"
                        % (rename_error, restore_error, backup_path)
                    )
                raise CommitWriteError(
                    "寫入最終檔案失敗，已還原成寫入前的內容：%s（原因：%s）"
                    % (project_path, rename_error)
                )
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)
            if backed_up and cleanup_backup and os.path.exists(backup_path):
                # 成功或「已還原」都清掉備份——留著只會讓使用者誤以為 .bak 才是
                # 「安全版本」而手動去動它，備份的用途只在覆蓋那一瞬間的空窗。
                os.remove(backup_path)

        return {"success": True, "unsupported_options": []}

    def _apply_change(self, mxd, change_spec):
        action = change_spec.get("action")
        if action not in _SUPPORTED_ACTIONS:
            raise UnsupportedActionError(
                "action '%s' 不在 v1 支援範圍內：%s" % (action, sorted(_SUPPORTED_ACTIONS))
            )

        df = self._arcpy.mapping.ListDataFrames(mxd)[0]

        if action == "add_layer":
            # 2026-08-20 在真實 ArcMap 10.3 機器上實測抓到，且已根查到底：
            # 對「原始資料集」（例如一份沒有預先符號化的 .shp）呼叫 arcpy.mapping.Layer()
            # 或標準地理處理工具 arcpy.MakeFeatureLayer_management() 都會讓整個進程無限期
            # 卡死（不是丟例外，實測過 150 秒仍無回應）——診斷排除了資料本身、window
            # station／互動桌面、殘留鎖定程序這幾種可能，鎖定在「幫原始資料自動產生預設
            # 符號」這個步驟本身在這台機器的 ArcGIS Desktop 安裝上壞掉了（樣式快取或
            # 渲染元件層級的問題，不是我們程式碼能修的範圍）。
            #
            # 已確認的繞法：改用「已經包含符號化設定的 .lyr 檔案」，Layer() 建構、
            # AddLayer()、整條 propose_change 流程都能在 1 秒內正常跑完——所以 v1
            # 直接把這個限制收斂進 API 合約，data_path 必須是 .lyr，不接受原始資料集。
            data_path = change_spec["data_path"]
            if not data_path.lower().endswith(".lyr"):
                raise IOError(
                    "add_layer 的 data_path 必須是已符號化的 .lyr 檔案，不能是原始資料集"
                    "（如 .shp）——這台機器上對原始資料集呼叫 arcpy.mapping.Layer() 會讓"
                    "進程無限期卡死，已知限制，詳見 arcpy_legacy_adapter.py 開頭註解：%s"
                    % data_path
                )
            if not os.path.exists(data_path):
                raise IOError("add_layer 的 data_path 不存在：%s" % data_path)
            new_layer = self._arcpy.mapping.Layer(data_path)
            self._arcpy.mapping.AddLayer(df, new_layer)
            return {
                "summary": "added layer from %s" % change_spec["data_path"],
                "unsupported_options": [],
            }

        if action == "export_layout":
            output_path = change_spec["output_path"]
            extension = os.path.splitext(output_path)[1].lower()
            export_func_name = _EXPORT_FUNCS_BY_EXTENSION.get(extension)
            if export_func_name is None:
                raise ValueError(
                    "export_layout 的 output_path 副檔名不支援（只接受 .pdf/.png）：%s"
                    % output_path
                )
            getattr(self._arcpy.mapping, export_func_name)(mxd, output_path)
            return {
                "summary": "exported layout to %s" % output_path,
                "unsupported_options": [],
            }

        layer_name = change_spec["layer"]
        layers = self._arcpy.mapping.ListLayers(mxd, layer_name, df)
        if not layers:
            raise LayerNotFoundError("找不到圖層：%s" % layer_name)
        layer = layers[0]

        if action == "set_symbology":
            return self._apply_symbology(df, layer, change_spec)

        # action == "set_label"
        layer.showLabels = True
        for key, value in change_spec["params"].items():
            setattr(layer.labelClasses[0], key, value)
        return {
            "summary": "set_label on %s: %s" % (change_spec["layer"], change_spec["params"]),
            "unsupported_options": [],
        }

    def _apply_symbology(self, df, layer, change_spec):
        params = change_spec["params"]
        unsupported = sorted(k for k in params if k != _SUPPORTED_SYMBOLOGY_PARAM)
        if unsupported:
            # 整包失敗、不套用任何一部分——跟 Pro Adapter 用同一套「不能靜默降級」原則。
            return {"summary": "", "unsupported_options": unsupported}

        source_layer = self._arcpy.mapping.Layer(params[_SUPPORTED_SYMBOLOGY_PARAM])
        self._arcpy.mapping.UpdateLayer(df, layer, source_layer, True)
        return {
            "summary": "set_symbology on %s via %s"
            % (change_spec["layer"], params[_SUPPORTED_SYMBOLOGY_PARAM]),
            "unsupported_options": [],
        }
