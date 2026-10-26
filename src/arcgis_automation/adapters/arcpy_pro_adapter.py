"""ArcGIS Pro Adapter，實作 GISAdapter Protocol。spec: arcgis-automation-v1-spec.md Child Issue #4。
⚠️ 已知限制：只能用注入的假 arcpy module 做 Unit 測試（本機無 ArcGIS Pro 授權），真正對著
arcpy.mp 的 Integration 測試要等有授權的機器；之前沒驗證過的地方是 propose_change 匯出預覽
時對記憶體中 CIM 物件的暫時性修改會不會被 ArcGIS Pro 的背景行為（如自動儲存）意外持久化。
另：confirm_commit 保存前設 relativePaths=False（saveACopy 到暫存目錄會污染數據來源路徑，
Legacy/MCP 兩路已真機實證，見 cadastral-10km-demo-2026-10-23.md §4.2）。
"""
from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import Any

from arcgis_automation.adapters.arcpy_adapter_utils import (
    ensure_pro_aprx_path, find_layer_assets, _validate_where_clause,
)
from arcgis_automation.adapters.arcpy_pro_data_sources import (
    _gdb_dir_name,  # noqa: F401 -- 重新匯出方便呼叫端引用
    _resolve_gdb_fc_path,  # noqa: F401 -- 重新匯出方便呼叫端引用
    resolve_add_layer_source,
)
from arcgis_automation.adapters.arcpy_pro_geoprocessing import (
    PRO_EDITING_ACTIONS,
    PRO_GEOPROCESSING_ACTIONS,
    apply_geoprocessing,
)
from arcgis_automation.adapters.arcpy_pro_editing import apply_editing
from arcgis_automation.errors import AdapterError, ProjectNotFoundError

# ⚠️ 這份清單會透過 read_state() 回報給 plan_operations 的 LLM prompt，
# 讓它只規劃本機引擎真的做得到的 action——Pro 沒有 arcpy.mapping 的版面元素
# API（set_legend / set_north_arrow / set_scale_bar），那三個只有 Legacy 有。
_SUPPORTED_ACTIONS = frozenset(
    {"add_layer", "add_xy_table", "set_symbology", "set_label", "export_layout",
     "calibrate_raster", "definition_query"}
) | PRO_GEOPROCESSING_ACTIONS | PRO_EDITING_ACTIONS

_EXPORT_METHODS_BY_EXTENSION = {
    ".pdf": "exportToPDF",
    ".png": "exportToPNG",
    ".jpg": "exportToJPEG",
    ".jpeg": "exportToJPEG",
    ".tiff": "exportToTIFF",
    ".tif": "exportToTIFF",
}

# add_layer 認得的副檔名清單住在 arcpy_pro_data_sources.resolve_add_layer_source()，
# 這裡不再留一份會漂移的副本。
_XY_TABLE_EXTENSIONS = (".xlsx", ".xls", ".csv")

# arcpy.mp 的符號化能力比 Legacy 強，但支援的子選項仍有限——v1 只允許透過 CIM 物件
# 直接設定已知屬性，不接受任意 key；未知參數要明確回報而不是靜默忽略。
_SUPPORTED_SYMBOLOGY_PARAMS = frozenset(["renderer"])


def _import_arcpy() -> Any:
    import arcpy  # type: ignore[import-not-found]

    return arcpy


class UnsupportedActionError(AdapterError):
    """change_spec 的 action 不在 v1 支援範圍內。"""


class LayerNotFoundError(AdapterError):
    """change_spec 指定的 layer 名稱在目前地圖裡找不到。"""


class LayoutNotFoundError(AdapterError):
    """change_spec 指定的 layout 名稱在目前專案裡找不到。"""


class SpatialReferenceRequiredError(AdapterError):
    """add_xy_table 沒有指定 spatial_reference（座標系統），同步
    arcpy_legacy_adapter.py 的說明：座標系統不能用猜的，猜錯會讓每個點位都
    偏移到錯的地方，且技術上匯入不會報錯，比不匯入更危險。"""


class RasterCalibrateError(AdapterError):
    """calibrate_raster 執行失敗（找不到圖層、座標系統無法取得等）。"""


class ArcPyProAdapter:
    def __init__(self, arcpy_module: Any = None) -> None:
        self._arcpy = arcpy_module if arcpy_module is not None else _import_arcpy()

    def read_state(self, project_path: str) -> dict[str, Any]:
        ensure_pro_aprx_path(self._arcpy, project_path)
        project = self._arcpy.mp.ArcGISProject(project_path)
        active_map = project.listMaps()[0]
        map_sr = active_map.spatialReference
        return {
            "layers": [layer.name for layer in active_map.listLayers()],
            "layouts": [layout.name for layout in project.listLayouts()],
            # 讓 plan_operations 的 LLM 知道這台機器的引擎實際支援哪些 action，
            # 否則它會照 prompt 規劃出 Pro 沒有的版面元素步驟然後被 adapter 拒絕。
            "supported_actions": sorted(_SUPPORTED_ACTIONS),
            "spatial_reference": getattr(map_sr, "latestWkid", None),
            "layer_spatial_references": [
                {
                    "name": layer.name,
                    "spatial_reference": getattr(
                        getattr(layer, "spatialReference", None), "latestWkid", None
                    ),
                }
                for layer in active_map.listLayers()
            ],
            "disk_available_layers": find_layer_assets(project_path),
        }

    def propose_change(
        self, project_path: str, change_spec: dict[str, Any], preview_path: str
    ) -> dict[str, Any]:
        ensure_pro_aprx_path(self._arcpy, project_path)
        project = self._arcpy.mp.ArcGISProject(project_path)
        summary = self._apply_change(project, change_spec)
        if summary.startswith("UNSUPPORTED:"):
            options = summary[len("UNSUPPORTED:"):]
            return {"diff_summary": "", "unsupported_options": options.split(","), "success": False}
        layout = project.listLayouts()[0]
        layout.exportToPNG(preview_path)
        # 2026-08-22 code review 抓到：這裡原本只回傳 diff_summary，跟
        # ArcMapLegacyAdapter 的 propose_change（含 success/unsupported_options）
        # 形狀不對稱——MCPTools 用 result.get("unsupported_options", []) 判斷是否
        # 失敗，兩個 Adapter 的回傳形狀不一致是脆弱契約，明講成一致的形狀。
        # Pro 這條路徑目前沒有「部分失敗」的概念（_apply_change 失敗一律直接
        # raise，不會走到這裡），所以固定回傳 success=True/unsupported_options=[]。
        return {"diff_summary": summary, "success": True, "unsupported_options": []}

    def confirm_commit(self, project_path: str, change_spec: dict[str, Any]) -> dict[str, Any]:
        ensure_pro_aprx_path(self._arcpy, project_path)
        project = self._arcpy.mp.ArcGISProject(project_path)
        self._apply_change(project, change_spec)
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = str(Path(tmp_dir) / "commit.aprx")
            project.relativePaths = False
            project.saveACopy(tmp_path)
            os.replace(tmp_path, project_path)
        return {"success": True, "unsupported_options": []}

    def _apply_change(self, project: Any, change_spec: dict[str, Any]) -> str:
        action = change_spec.get("action")
        if action not in _SUPPORTED_ACTIONS:
            raise UnsupportedActionError(
                f"action '{action}' 不在 v1 支援範圍內：{sorted(_SUPPORTED_ACTIONS)}"
            )

        active_map = project.listMaps()[0]

        if action == "add_layer":
            data_path = change_spec["data_path"]
            resolved_path = self._resolve_add_layer_source(data_path)
            active_map.addDataFromPath(resolved_path)
            return f"added layer from {data_path}"

        if action == "add_xy_table":
            return self._add_xy_table(active_map, change_spec)

        if action in PRO_GEOPROCESSING_ACTIONS:
            return apply_geoprocessing(self, active_map, change_spec)

        if action in PRO_EDITING_ACTIONS:
            result = apply_editing(self, active_map, change_spec)
            if not isinstance(result, str):
                # editing actions return dict; wrap into str summary for uniform downstream
                if result.get("unsupported_options"):
                    return "UNSUPPORTED:%s" % ",".join(result["unsupported_options"])
                return result["summary"]
            return result

        if action == "export_layout":
            # plan_operations 的 LLM prompt 明講 export_layout 只需要 output_path，
            # 不會提供 layout 欄位（見 openai_compatible_client.py）；沒指定就取第一個
            # layout，跟 Legacy Adapter「隱含用唯一的 data frame」是同一種寬鬆策略，
            # 不能對缺 layout 欄位的 change_spec 直接 KeyError。
            layout_name = change_spec.get("layout")
            if layout_name is not None:
                try:
                    layout = next(
                        lo for lo in project.listLayouts() if lo.name == layout_name
                    )
                except StopIteration:
                    raise LayoutNotFoundError(f"找不到 layout：{layout_name}") from None
            else:
                layout = project.listLayouts()[0]

            output_path = change_spec["output_path"]
            extension = Path(output_path).suffix.lower()
            export_method_name = _EXPORT_METHODS_BY_EXTENSION.get(extension)
            if export_method_name is None:
                raise ValueError(
                    f"export_layout 的 output_path 副檔名不支援（只接受 .pdf/.png/.jpg/.jpeg/.tiff/.tif）：{output_path}"
                )
            getattr(layout, export_method_name)(output_path)
            return f"exported layout {layout.name} to {output_path}"

        layer_name = change_spec["layer"]
        try:
            layer = next(
                layer for layer in active_map.listLayers() if layer.name == layer_name
            )
        except StopIteration:
            raise LayerNotFoundError(f"找不到圖層：{layer_name}") from None

        if action == "set_symbology":
            params = change_spec["params"]
            unsupported = [k for k in params if k not in _SUPPORTED_SYMBOLOGY_PARAMS]
            if unsupported:
                raise ValueError(
                    "set_symbology 不支援的參數：%s（支援：%s）"
                    % (unsupported, sorted(_SUPPORTED_SYMBOLOGY_PARAMS))
                )
            symbology = layer.symbology
            for key, value in params.items():
                setattr(symbology, key, value)
            layer.symbology = symbology
            return f"set_symbology on {change_spec['layer']}: {change_spec['params']}"

        if action == "calibrate_raster":
            return self._calibrate_raster(layer, change_spec)

        if action == "definition_query":
            where_clause = change_spec.get("where_clause")
            if not where_clause:
                raise ValueError(
                    "definition_query 必須提供 where_clause（SQL WHERE 條件字串，例如 \"area > 1000\"）"
                )
            _validate_where_clause(where_clause)
            layer.definitionQuery = where_clause
            return f"definition_query on {change_spec['layer']}: {where_clause}"

        if not layer.labelClasses:
            raise ValueError(
                "圖層 %s 沒有配置任何 labelClasses，無法設定標籤" % change_spec["layer"]
            )
        layer.showLabels = True
        for key, value in change_spec["params"].items():
            setattr(layer.labelClasses[0], key, value)
        return f"set_label on {change_spec['layer']}: {change_spec['params']}"

    def _resolve_add_layer_source(self, data_path: str) -> str:
        """把 add_layer 的 data_path 轉成 addDataFromPath() 吃得下的路徑。

        實作在 arcpy_pro_data_sources.resolve_add_layer_source()——原本這裡有一份
        逐行重複的副本，兩份會各自漂移，改成單一實作。
        """
        return resolve_add_layer_source(self._arcpy, data_path)

    def _add_xy_table(self, active_map: Any, change_spec: dict[str, Any]) -> str:
        data_path = change_spec["data_path"]
        table_path = _xy_table_workbook_path(data_path)
        extension = Path(table_path).suffix.lower()
        if extension not in _XY_TABLE_EXTENSIONS:
            raise ValueError(
                f"add_xy_table 的 data_path 副檔名不支援（只接受 .xlsx/.xls/.csv）：{data_path}"
            )
        if not os.path.exists(table_path):
            raise ProjectNotFoundError(f"add_xy_table 的 data_path 不存在：{data_path}")

        spatial_reference = change_spec.get("spatial_reference")
        if not spatial_reference:
            raise SpatialReferenceRequiredError(
                "add_xy_table 必須指定 spatial_reference（座標系統，例如 WKID "
                f"整數 4326＝WGS84、3826＝TWD97 TM2），不接受任何預設值：{change_spec}"
            )

        layer_name = change_spec["layer"]
        out_dir = str(Path(table_path).parent / "_xy_converted")
        if not os.path.exists(out_dir):
            os.makedirs(out_dir)
        out_fc = str(Path(out_dir) / f"{layer_name}.shp")

        sr = self._arcpy.SpatialReference(spatial_reference)
        self._arcpy.management.XYTableToPoint(
            data_path, out_fc, change_spec["x_field"], change_spec["y_field"], None, sr
        )
        active_map.addDataFromPath(out_fc)
        return f"added xy table {data_path} as layer {layer_name}"

    def _calibrate_raster(self, layer, change_spec: dict[str, Any]) -> str:
        spatial_reference = change_spec.get("spatial_reference")
        if not spatial_reference:
            raise RasterCalibrateError(
                f"calibrate_raster 必須指定 spatial_reference（座標系統 WKID，"
                f"例如 4326=WGS84、3826=TWD97 TM2），不接受任何預設值：{change_spec}"
            )
        self._arcpy.management.DefineProjection(layer.dataSource, spatial_reference)
        return f"calibrate_raster on {change_spec['layer']} with WKID {spatial_reference}"


def _xy_table_workbook_path(data_path: str) -> str:
    lower = data_path.lower()
    for ext in (".xlsx", ".xls"):
        idx = lower.find(ext)
        if idx != -1:
            return data_path[: idx + len(ext)]
    return data_path
