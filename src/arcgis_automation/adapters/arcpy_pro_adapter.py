"""ArcGIS Pro Adapter，實作 GISAdapter Protocol。

spec: arcgis-automation-v1-spec.md Child Issue #4。

⚠️ 已知限制：本檔案的邏輯只能用注入的假 arcpy module 做 Unit 測試（本機沒有 ArcGIS Pro
授權可跑）。真正對著 arcpy.mp 的 Integration 測試要等有授權的機器才能跑，之前沒驗證過
的地方是 propose_change 匯出預覽時,對記憶體中的 CIM 物件做的暫時性修改會不會被
ArcGIS Pro 的其他背景行為（如自動儲存）意外持久化——這點要在真實環境驗證。
"""
from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import Any

_SUPPORTED_ACTIONS = frozenset({"add_layer", "set_symbology", "set_label", "export_layout"})

# 同 arcpy_legacy_adapter.py 的修正：依 output_path 副檔名決定呼叫 exportToPDF 還是
# exportToPNG，不能不管副檔名一律匯出 PDF。
_EXPORT_METHODS_BY_EXTENSION = {".pdf": "exportToPDF", ".png": "exportToPNG"}


def _import_arcpy() -> Any:
    import arcpy  # type: ignore[import-not-found]

    return arcpy


class UnsupportedActionError(Exception):
    """change_spec 的 action 不在 v1 支援範圍內。"""


class LayerNotFoundError(Exception):
    """change_spec 指定的 layer 名稱在目前地圖裡找不到。

    2026-08-22 code review 抓到：原本用 next(... ) 找不到會丟沒有任何訊息的
    StopIteration，看不出是哪個圖層名稱找錯——跟 arcpy_legacy_adapter.py 的
    LayerNotFoundError 是同一類問題，這裡是 Pro 這條路徑的對應修正。
    """


class LayoutNotFoundError(Exception):
    """change_spec 指定的 layout 名稱在目前專案裡找不到。"""


class ArcPyProAdapter:
    """實作 adapters.protocol.GISAdapter，底層呼叫 arcpy.mp。

    建構子接受注入的 arcpy module，方便測試用假物件取代真正的 arcpy
    （本機沒有 ArcGIS Pro，import arcpy 一定失敗，預設值走 lazy import 只在真正建立
    實例時才觸發，不會拖累其他不需要 arcpy 的模組被 import/型別檢查）。
    """

    def __init__(self, arcpy_module: Any = None) -> None:
        self._arcpy = arcpy_module if arcpy_module is not None else _import_arcpy()

    def read_state(self, project_path: str) -> dict[str, Any]:
        project = self._arcpy.mp.ArcGISProject(project_path)
        active_map = project.listMaps()[0]
        return {
            "layers": [layer.name for layer in active_map.listLayers()],
            "layouts": [layout.name for layout in project.listLayouts()],
        }

    def propose_change(
        self, project_path: str, change_spec: dict[str, Any], preview_path: str
    ) -> dict[str, Any]:
        project = self._arcpy.mp.ArcGISProject(project_path)
        summary = self._apply_change(project, change_spec)

        # 只匯出預覽，刻意不呼叫 project.save()／saveACopy()——.aprx 檔案在這一步
        # 之後應該完全沒被動過，這是 propose_change 的核心承諾（AC #2）。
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
        project = self._arcpy.mp.ArcGISProject(project_path)
        self._apply_change(project, change_spec)

        # 先寫暫存檔、成功才覆蓋原檔，確保原子性——寫到一半失敗不會留下損毀的 .aprx。
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = str(Path(tmp_dir) / "commit.aprx")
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
            # 2026-08-20 在真實 ArcMap 10.3 機器上根查到：對原始資料集（如 .shp）觸發
            # 「自動產生預設符號」這個步驟會讓進程無限期卡死，改用已符號化的 .lyr/.lyrx
            # 檔案能穩定跑通（詳見 arcpy_legacy_adapter.py 的完整診斷記錄）。這台機器沒
            # 有 ArcGIS Pro，還沒驗證 arcpy.mp.addDataFromPath 是否有同樣問題，但為求
            # 一致與保守，先套用同一條限制，等有 Pro 機器時再驗證能不能放寬。
            data_path = change_spec["data_path"]
            if not data_path.lower().endswith((".lyr", ".lyrx")):
                raise ValueError(
                    f"add_layer 的 data_path 必須是已符號化的 .lyr/.lyrx 檔案，不能是"
                    f"原始資料集——ArcMap Legacy 上已確認原始資料集會讓進程卡死，Pro 上"
                    f"尚未驗證但保守套用同一限制：{data_path}"
                )
            if not os.path.exists(data_path):
                raise FileNotFoundError(f"add_layer 的 data_path 不存在：{data_path}")
            active_map.addDataFromPath(data_path)
            return f"added layer from {data_path}"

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
                    f"export_layout 的 output_path 副檔名不支援（只接受 .pdf/.png）：{output_path}"
                )
            getattr(layout, export_method_name)(output_path)
            return f"exported layout {layout.name} to {output_path}"

        # 只有 set_symbology / set_label 需要先找到目標圖層。
        layer_name = change_spec["layer"]
        try:
            layer = next(
                layer for layer in active_map.listLayers() if layer.name == layer_name
            )
        except StopIteration:
            raise LayerNotFoundError(f"找不到圖層：{layer_name}") from None

        if action == "set_symbology":
            symbology = layer.symbology
            for key, value in change_spec["params"].items():
                setattr(symbology, key, value)
            layer.symbology = symbology
            return f"set_symbology on {change_spec['layer']}: {change_spec['params']}"

        # action == "set_label"
        layer.showLabels = True
        for key, value in change_spec["params"].items():
            setattr(layer.labelClasses[0], key, value)
        return f"set_label on {change_spec['layer']}: {change_spec['params']}"
