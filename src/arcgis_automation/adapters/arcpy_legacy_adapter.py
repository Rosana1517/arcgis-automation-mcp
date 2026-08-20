# -*- coding: utf-8 -*-
"""ArcMap Legacy Adapter，實作跟 GISAdapter Protocol 相同的三個方法。

spec: arcgis-automation-v1-spec.md Child Issue #5。

此檔案必須是 Python 2/3 相容語法（不用型別註解、不用 f-string），因為它最終要跑在
ArcMap 內建的 Python 2.7 環境下，不能跟 #4 共用直譯器。開發機沒有 Python 2.7 可測，
本檔案的測試在這台開發機上用 Python 3.9 跑（語法相容所以能 import），驗證的是邏輯
本身；真正對著 arcpy.mapping 的 Integration 測試需要 ArcMap 10.3/10.4.1 機器。

⚠️ 已知限制（尚未解決，記在這裡避免被遺忘）：這個 Adapter 實際部署時跑在跟 MCPTools
（#3，Python 3）不同的直譯器裡，兩者之間需要一個跨行程的橋接機制（例如透過 subprocess
呼叫 python2.7 執行這支腳本、用 JSON 走 stdin/stdout），這座橋本輪規劃沒有涵蓋，
需要另開一個 issue 補上——不能假裝 MCPTools 可以直接 in-process 呼叫這個類別。

⚠️ 已知限制：os.replace() 是 Python 3.3+ 才有的原子覆蓋寫入，Python 2.7 沒有這個
API；Windows 上 os.rename() 對已存在的目標檔案會直接丟例外（不像 POSIX 會覆蓋），
所以這裡改用「先刪除目標、再 rename」，中間會有極短暫的檔案不存在空窗，不是真正原子的
——這是 Python 2.7 + Windows 這個組合下的已知限制，等哪天不再需要支援 Python 2.7
就能換回 os.replace() 徹底解決。
"""
from __future__ import print_function

import os
import shutil
import tempfile

_SUPPORTED_ACTIONS = frozenset(["add_layer", "set_symbology", "set_label", "export_layout"])

# arcpy.mapping 的符號化能力遠不如 arcpy.mp（Pro），v1 只支援透過整份 .lyr 檔案替換樣式，
# 不支援單一屬性微調——這是 arcpy.mapping.UpdateLayer 這個 API 本身的能力上限，不是刻意閹割。
_SUPPORTED_SYMBOLOGY_PARAM = "symbology_layer_file"


def _import_arcpy():
    import arcpy

    return arcpy


class UnsupportedActionError(Exception):
    """change_spec 的 action 完全不在 v1 支援範圍內。"""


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
                os.remove(project_path)
            os.rename(tmp_path, project_path)
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)

        return {"success": True, "unsupported_options": []}

    def _apply_change(self, mxd, change_spec):
        action = change_spec.get("action")
        if action not in _SUPPORTED_ACTIONS:
            raise UnsupportedActionError(
                "action '%s' 不在 v1 支援範圍內：%s" % (action, sorted(_SUPPORTED_ACTIONS))
            )

        df = self._arcpy.mapping.ListDataFrames(mxd)[0]

        if action == "add_layer":
            # 2026-08-20 在真實 ArcMap 10.3 機器上實測抓到：data_path 指到不存在的檔案時,
            # arcpy.mapping.Layer() 不會乾淨地丟例外,而是整個進程卡死(推測是底層 COM
            # 物件在等待一個永遠不會出現的對話框)。先自己檢查檔案存在,不要把這個風險
            # 丟給 arcpy 自己處理。
            data_path = change_spec["data_path"]
            if not os.path.exists(data_path):
                raise IOError("add_layer 的 data_path 不存在：%s" % data_path)
            new_layer = self._arcpy.mapping.Layer(data_path)
            self._arcpy.mapping.AddLayer(df, new_layer)
            return {
                "summary": "added layer from %s" % change_spec["data_path"],
                "unsupported_options": [],
            }

        if action == "export_layout":
            self._arcpy.mapping.ExportToPDF(mxd, change_spec["output_path"])
            return {
                "summary": "exported layout to %s" % change_spec["output_path"],
                "unsupported_options": [],
            }

        layers = self._arcpy.mapping.ListLayers(mxd, change_spec["layer"], df)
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
