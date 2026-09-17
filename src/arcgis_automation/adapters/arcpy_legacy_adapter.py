# -*- coding: utf-8 -*-
"""ArcMap Legacy Adapter，實作跟 GISAdapter Protocol 相同的三個方法。

spec: arcgis-automation-v1-spec.md Child Issue #5。

此檔案必須是 Python 2/3 相容語法（不用型別註解、不用 f-string），因為它最終要跑在
ArcMap 內建的 Python 2.7 環境下。開發機沒有 Python 2.7，本檔案的測試用 Python 3.9 跑
（語法相容），驗證的是邏輯本身；真正對著 arcpy.mapping 的 Integration 測試需要
ArcMap 10.3/10.4.1 機器。

✅ 已驗證（2026-08-20）：read_state／propose_change 在真實 ArcMap 10.3 機器上端到端通
過，跨行程橋接（legacy_bridge_worker.py）運作正常。

⚠️ 已知限制：Python 2.7 沒有 os.replace()，Windows 上 os.rename() 遇已存在目標會
拋例外，改用「先刪除目標、再 rename」——中間有極短暫的空窗。等不再需要 Python 2.7
支援就能換回 os.replace()。

✅ 已解除（2026-08-29）：add_layer 已從 .lyr-only 放寬至 .lyr/.lyrx/.shp/.kml/.kmz/.gdb/.mdb/.accdb；
KML/KMZ 先轉成 .lyr（見 _data_sources.resolve_add_layer_source）。GDB/MDB/ACCDB
由 arcpy.mapping.Layer() 自動解析為 feature class。

geoprocessing + layout element 方法已拆出至 arcpy_legacy_geoprocessing.py。
"""
from __future__ import print_function
from __future__ import unicode_literals

import os
import shutil
import tempfile

from arcgis_automation.adapters import arcpy_legacy_data_sources as _data_sources
from arcgis_automation.adapters.arcpy_adapter_utils import ensure_legacy_mxd_path
from arcgis_automation.adapters.arcpy_legacy_data_sources import (
    SpatialReferenceRequiredError,  # noqa: F401 -- 重新匯出方便呼叫端引用
)
from arcgis_automation.adapters.arcpy_legacy_geoprocessing import (
    _apply_buffer,
    _apply_clip,
    _apply_intersection,
    _apply_kml_export,
    _apply_layout_element,
    _apply_polygon_to_point,
)

# ⚠️ 這份清單會透過 read_state() 回報給 plan_operations 的 LLM prompt，
# 讓它只規劃本機引擎真的做得到的 action。Legacy 比 Pro 多了 arcpy.mapping
# 的三個版面元素 action，兩邊清單本來就不會一樣。
_SUPPORTED_ACTIONS = frozenset(
    ["add_layer", "add_xy_table", "set_symbology", "set_label", "export_layout",
     "calibrate_raster", "definition_query", "buffer", "clip", "intersection",
     "polygon_to_point", "kml_export",
     "set_legend", "set_north_arrow", "set_scale_bar"]
)

_EXPORT_FUNCS_BY_EXTENSION = {
    ".pdf": "ExportToPDF",
    ".png": "ExportToPNG",
    ".jpg": "ExportToJPEG",
    ".jpeg": "ExportToJPEG",
    ".tiff": "ExportToTIFF",
    ".tif": "ExportToTIFF",
}

_SUPPORTED_SYMBOLOGY_PARAM = "symbology_layer_file"


def _import_arcpy():
    import arcpy
    return arcpy


class UnsupportedActionError(Exception):
    pass


class CommitWriteError(Exception):
    pass


class LayerNotFoundError(Exception):
    pass


class RasterCalibrateError(Exception):
    pass


class ArcMapLegacyAdapter(object):
    def __init__(self, arcpy_module=None):
        self._arcpy = arcpy_module if arcpy_module is not None else _import_arcpy()

    def preprocess_change_spec(self, change_spec):
        """預處理變更規格。子類別可覆寫（例如橋接器把 Excel 路徑轉成 CSV）。
        預設不做任何修改，直接回傳原始 change_spec。"""
        return change_spec

    def read_state(self, project_path):
        ensure_legacy_mxd_path(self._arcpy, project_path)
        mxd = self._arcpy.mapping.MapDocument(project_path)
        data_frames = self._arcpy.mapping.ListDataFrames(mxd)
        default_df = data_frames[0]
        default_layers = self._arcpy.mapping.ListLayers(mxd, "", default_df)
        return {
            "layers": [layer.name for layer in default_layers],
            # 讓 plan_operations 的 LLM 知道這台機器的引擎實際支援哪些 action，
            # 否則它會照 prompt 規劃出本機引擎沒有的步驟然後被 adapter 拒絕。
            "supported_actions": sorted(_SUPPORTED_ACTIONS),
            "data_frames": [
                {"name": d.name, "spatial_reference": getattr(d.spatialReference, "latestWkid", None)}
                for d in data_frames
            ],
            "spatial_reference": getattr(default_df.spatialReference, "latestWkid", None),
            "layer_spatial_references": [
                {
                    "name": layer.name,
                    "spatial_reference": getattr(
                        getattr(layer, "spatialReference", None), "latestWkid", None
                    ),
                }
                for layer in default_layers
            ],
        }

    def propose_change(self, project_path, change_spec, preview_path):
        ensure_legacy_mxd_path(self._arcpy, project_path)
        mxd = self._arcpy.mapping.MapDocument(project_path)
        result = self._apply_change(mxd, change_spec)
        if result["unsupported_options"]:
            return {
                "diff_summary": "",
                "unsupported_options": result["unsupported_options"],
                "success": False,
            }
        self._arcpy.mapping.ExportToPNG(mxd, preview_path)
        return {"diff_summary": result["summary"], "unsupported_options": [], "success": True}

    def confirm_commit(self, project_path, change_spec, dry_run=False):
        ensure_legacy_mxd_path(self._arcpy, project_path)
        mxd = self._arcpy.mapping.MapDocument(project_path)
        result = self._apply_change(mxd, change_spec)
        if result["unsupported_options"]:
            del mxd
            return {"success": False, "unsupported_options": result["unsupported_options"]}
        if dry_run:
            del mxd
            return {
                "status": "dry_run",
                "preview": {"diff_summary": result["summary"]},
                "commit_required_operations": result.get("operations", []),
            }

        tmp_dir = tempfile.mkdtemp()
        backup_path = project_path + ".bak"
        backed_up = False
        cleanup_backup = True
        try:
            tmp_path = os.path.join(tmp_dir, "commit.mxd")
            mxd.saveACopy(tmp_path)
            del mxd
            if os.path.exists(project_path):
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
                os.remove(backup_path)

        return {"success": True, "unsupported_options": []}

    def _apply_change(self, mxd, change_spec):
        action = change_spec.get("action")
        if action not in _SUPPORTED_ACTIONS:
            raise UnsupportedActionError(
                "action '%s' 不在 v1 支援範圍內：%s" % (action, sorted(_SUPPORTED_ACTIONS))
            )

        df_name = change_spec.get("data_frame")
        data_frames = self._arcpy.mapping.ListDataFrames(mxd)
        if df_name is not None:
            matched = [df for df in data_frames if df.name == df_name]
            if not matched:
                raise LayerNotFoundError("找不到 data_frame：%s" % df_name)
            df = matched[0]
        else:
            df = data_frames[0]

        if action == "add_layer":
            data_path = change_spec["data_path"]
            resolved_path = _data_sources.resolve_add_layer_source(self._arcpy, data_path)
            new_layer = self._arcpy.mapping.Layer(resolved_path)
            self._arcpy.mapping.AddLayer(df, new_layer)
            return {"summary": "added layer from %s" % data_path, "unsupported_options": []}

        if action == "add_xy_table":
            return _data_sources.add_xy_table(self._arcpy, df, change_spec)

        if action == "buffer":
            return _apply_buffer(self, df, change_spec)

        if action == "clip":
            return _apply_clip(self, df, change_spec)

        if action == "intersection":
            return _apply_intersection(self, df, change_spec)

        if action == "polygon_to_point":
            return _apply_polygon_to_point(self, df, change_spec)

        if action == "kml_export":
            return _apply_kml_export(self, df, change_spec)

        if action == "export_layout":
            output_path = change_spec["output_path"]
            extension = os.path.splitext(output_path)[1].lower()
            export_func_name = _EXPORT_FUNCS_BY_EXTENSION.get(extension)
            if export_func_name is None:
                raise ValueError(
                    "export_layout 的 output_path 副檔名不支援（只接受 .pdf/.png/.jpg/.jpeg/.tiff/.tif）：%s"
                    % output_path
                )
            getattr(self._arcpy.mapping, export_func_name)(mxd, output_path)
            return {"summary": "exported layout to %s" % output_path, "unsupported_options": []}

        if action in ("set_legend", "set_north_arrow", "set_scale_bar"):
            return _apply_layout_element(self, mxd, df, change_spec)

        layer_name = change_spec["layer"]
        layers = self._arcpy.mapping.ListLayers(mxd, layer_name, df)
        if not layers:
            raise LayerNotFoundError("找不到圖層：%s" % layer_name)
        layer = layers[0]

        if action == "set_symbology":
            return self._apply_symbology(df, layer, change_spec)

        if action == "calibrate_raster":
            return self._calibrate_raster(layer, change_spec)

        if action == "definition_query":
            return _data_sources.apply_definition_query(layer, change_spec)

        if not layer.labelClasses:
            return {"summary": "", "unsupported_options": ["labelClasses_empty"]}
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
            return {"summary": "", "unsupported_options": unsupported}
        source_layer = self._arcpy.mapping.Layer(params[_SUPPORTED_SYMBOLOGY_PARAM])
        self._arcpy.mapping.UpdateLayer(df, layer, source_layer, True)
        return {
            "summary": "set_symbology on %s via %s"
            % (change_spec["layer"], params[_SUPPORTED_SYMBOLOGY_PARAM]),
            "unsupported_options": [],
        }

    def _calibrate_raster(self, layer, change_spec):
        spatial_reference = change_spec.get("spatial_reference")
        if not spatial_reference:
            raise RasterCalibrateError(
                "calibrate_raster 必須指定 spatial_reference（座標系統 WKID，例如 4326=WGS84、3826=TWD97 TM2），不接受預設值：%s"
                % change_spec
            )
        self._arcpy.management.DefineProjection(layer.dataSource, spatial_reference)
        return {
            "summary": "calibrate_raster on %s with WKID %s"
            % (change_spec["layer"], spatial_reference),
            "unsupported_options": [],
        }
