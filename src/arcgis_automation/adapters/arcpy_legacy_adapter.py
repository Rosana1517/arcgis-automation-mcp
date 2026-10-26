# -*- coding: utf-8 -*-
"""ArcMap Legacy Adapter — GISAdapter Protocol（read_state / propose_change / confirm_commit）。
Python 2/3 相容語法；測試用 Python 3.9 跑，整合測試需 ArcMap 10.3/10.4.1 機器。
"""
from __future__ import print_function
from __future__ import unicode_literals

import os
import shutil
import tempfile

from arcgis_automation.adapters import arcpy_legacy_data_sources as _data_sources
from arcgis_automation.adapters.arcpy_adapter_utils import ensure_legacy_mxd_path, find_layer_assets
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
from arcgis_automation.adapters.arcpy_legacy_editing import (
    _apply_add_feature,
    _apply_add_field,
    _apply_calculate_field,
    _apply_create_feature_class,
    _apply_export_to_excel,
    _apply_start_editing,
)

from arcgis_automation.adapters.arcpy_legacy_adapter_ops import (
    apply_symbology,
    calibrate_raster,
)
# KF-001 拆檔：RasterCalibrateError 定義搬到 arcpy_legacy_adapter_ops，
# 這裡重新匯出維持 bridge adapter / 測試的原有匯入路徑不變。
from arcgis_automation.adapters.arcpy_legacy_adapter_ops import RasterCalibrateError  # noqa: F401

# ⚠️ 這份清單會透過 read_state() 回報給 plan_operations 的 LLM prompt，
# 讓它只規劃本機引擎真的做得到的 action。Legacy 比 Pro 多了 arcpy.mapping
# 的三個版面元素 action，兩邊清單本來就不會一樣。
_SUPPORTED_ACTIONS = frozenset(
    ["add_layer", "add_xy_table", "set_symbology", "set_label", "export_layout",
     "calibrate_raster", "definition_query", "buffer", "clip", "intersection",
     "polygon_to_point", "kml_export",
     "set_legend", "set_north_arrow", "set_scale_bar",
     "create_feature_class", "start_editing", "add_feature",
     "add_field", "calculate_field", "export_to_excel", "add_legend"]
)

_EXPORT_FUNCS_BY_EXTENSION = {
    ".pdf": "ExportToPDF",
    ".png": "ExportToPNG",
    ".jpg": "ExportToJPEG",
    ".jpeg": "ExportToJPEG",
    ".tiff": "ExportToTIFF",
    ".tif": "ExportToTIFF",
}


# KF-023：change_spec 路徑邊界（實作拆到 arcpy_legacy_spec_paths.py 維持
# 本檔 300 行上限；policy 邏輯唯一來源是 arcgis_automation.workspace_paths）。
from arcgis_automation.adapters.arcpy_legacy_spec_paths import (  # noqa: E402
    ensure_change_spec_paths as _ensure_change_spec_paths,
)


def _import_arcpy():
    import arcpy
    return arcpy


class UnsupportedActionError(Exception):
    pass


class CommitWriteError(Exception):
    pass


class LayerNotFoundError(Exception):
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
            "supported_actions": sorted(_SUPPORTED_ACTIONS),
            "data_frames": [{"name": d.name, "spatial_reference": getattr(d.spatialReference, "latestWkid", None)} for d in data_frames],
            "spatial_reference": getattr(default_df.spatialReference, "latestWkid", None),
            "layer_spatial_references": [{"name": layer.name, "spatial_reference": getattr(getattr(layer, "spatialReference", None), "latestWkid", None)} for layer in default_layers],
            "disk_available_layers": find_layer_assets(project_path),
        }

    def propose_change(self, project_path, change_spec, preview_path):
        ensure_legacy_mxd_path(self._arcpy, project_path)
        _ensure_change_spec_paths(change_spec)  # KF-023：宣告期的輸出路徑先過邊界
        mxd = self._arcpy.mapping.MapDocument(project_path)
        apply_spec = change_spec
        if change_spec.get("_preview_mode"):
            # 隔離鐵律：預覽模式一律不得寫正式 output_path。若呼叫端只帶
            # _preview_mode 而缺 _preview_output_path（繞過 MCPTools 的直接
            # 呼叫），派生一個隔離的 preview 輸出路徑，避免 preview 直寫正式
            # 路徑（2026-10-26 修 kml_export 隔離缺口，case4）。
            apply_spec = dict(change_spec)
            preview_target = change_spec.get("_preview_output_path")
            if not preview_target:
                formal_out = change_spec.get("output_path") or ""
                ext = os.path.splitext(formal_out)[1] or ".out"
                if preview_path:
                    pdir = os.path.dirname(preview_path) or tempfile.gettempdir()
                    stem = os.path.splitext(os.path.basename(preview_path))[0]
                else:
                    pdir = tempfile.gettempdir()
                    stem = "preview"
                preview_target = os.path.join(pdir, stem + "_preview" + ext)
            apply_spec["output_path"] = preview_target
        if change_spec.get("action") == "export_layout":
            if not preview_path:
                raise ValueError("export_layout preview requires an isolated preview_path")
            formal_extension = os.path.splitext(change_spec.get("output_path", ""))[1].lower()
            if formal_extension not in _EXPORT_FUNCS_BY_EXTENSION:
                raise ValueError(
                    "export_layout 的 output_path 副檔名不支援（只接受 .pdf/.png/.jpg/.jpeg/.tiff/.tif）：%s"
                    % change_spec.get("output_path")
                )
            apply_spec = dict(change_spec)
            apply_spec["output_path"] = preview_path
        result = self._apply_change(mxd, apply_spec)
        if isinstance(result, dict) and result.get("unsupported_options"):
            return {
                "diff_summary": "",
                "unsupported_options": result["unsupported_options"],
                "success": False,
            }
        if change_spec.get("action") != "export_layout":
            self._arcpy.mapping.ExportToPNG(mxd, preview_path)
        return {"diff_summary": result["summary"], "unsupported_options": [], "success": True}

    def confirm_commit(self, project_path, change_spec, dry_run=False):
        ensure_legacy_mxd_path(self._arcpy, project_path)
        _ensure_change_spec_paths(change_spec)  # KF-023：正式寫入前再確認一次
        mxd = self._arcpy.mapping.MapDocument(project_path)
        result = self._apply_change(mxd, change_spec)
        if isinstance(result, dict) and result.get("unsupported_options"):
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
            mxd.relativePaths = False  # 2026-10-23 真機實證：saveACopy 到暫存目錄會污染 dataSource，見 demo 報告 §4.2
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

        if action == "add_xy_table": return _data_sources.add_xy_table(self._arcpy, df, change_spec)
        if action == "buffer": return _apply_buffer(self, df, change_spec)
        if action == "clip": return _apply_clip(self, df, change_spec)
        if action == "intersection": return _apply_intersection(self, df, change_spec)
        if action == "polygon_to_point": return _apply_polygon_to_point(self, df, change_spec)
        if action == "kml_export": return _apply_kml_export(self, df, change_spec)
        if action == "create_feature_class": return _apply_create_feature_class(self, df, change_spec)
        if action == "start_editing": return _apply_start_editing(self, df, change_spec)
        if action == "add_feature": return _apply_add_feature(self, df, change_spec)
        if action == "add_field": return _apply_add_field(self, df, change_spec)
        if action == "calculate_field": return _apply_calculate_field(self, df, change_spec)
        if action == "export_to_excel": return _apply_export_to_excel(self, df, change_spec)

        if action == "add_legend":
            return {"summary": "", "unsupported_options": ["arcpy_mapping_no_add_legend"]}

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
            return _apply_layout_element(self, mxd, change_spec)

        layer_name = change_spec["layer"]
        layers = self._arcpy.mapping.ListLayers(mxd, layer_name, df)
        if not layers:
            raise LayerNotFoundError("找不到圖層：%s" % layer_name)
        layer = layers[0]

        if action == "set_symbology":
            return apply_symbology(self._arcpy, df, layer, change_spec)

        if action == "calibrate_raster":
            return calibrate_raster(self._arcpy, layer, change_spec)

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
