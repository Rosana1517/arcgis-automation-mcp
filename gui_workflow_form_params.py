# -*- coding: utf-8 -*-
"""動態參數表單：節點類型下拉選單 + 參數欄位生成 + JSON 備用編輯器。"""
import json
import tkinter as tk
import tkinter.scrolledtext as tkst

from arcgis_automation.workflow.node_types import NODE_TYPE_INFO

from gui_theme import BG as _BG, FG as _FG, LIGHT as _LIT, MUTED as _MUT, RUST as _RUST, SURFACE as _SURFACE

_FIELD_LABELS: dict[str, str] = {
    "requirement_text": "需求描述",
    "layer": "圖層路徑 / 名稱",
    "data_path": "資料檔案路徑",
    "x_field": "X 欄位（經度）",
    "y_field": "Y 欄位（緯度）",
    "spatial_reference": "座標參考系統",
    "input_layer": "輸入圖層",
    "input_features": "輸入要素",
    "distance": "緩衝距離",
    "clip_layer": "裁切圖層",
    "clip_features": "裁切要素",
    "intersect_layer": "交集圖層",
    "output_path": "輸出路徑",
    "output_feature_class": "輸出要素類別",
    "output_dataset": "輸出資料集",
    "output_coordinate_system": "輸出座標系統",
    "geometry_type": "幾何類型",
    "field_name": "欄位名稱",
    "expression": "計算表達式",
    "field_type": "欄位型別",
    "fields": "欄位定義（JSON 字串）",
    "layer_name": "圖層名稱",
    "layer_type": "圖層類型",
    "geometry": "幾何資料（JSON 字串）",
    "attributes": "屬性資料（JSON 字串）",
    "symbology_layer_file": "符號化樣式檔路徑",
    "label_field": "標籤欄位",
    "label_expression": "標籤表達式",
    "where_clause": "WHERE 子句",
    "layer_path": "圖層路徑",
    "output_file": "輸出檔案路徑",
    "format": "輸出格式",
    "map_name": "地圖名稱",
    "x": "X 位置",
    "y": "Y 位置",
    "width": "寬度",
    "height": "高度",
    "workflow_json": "工作流 JSON",
    "items": "項目清單（JSON 字串）",
    "item_var": "項目變數名稱",
}


def _field_label(key: str) -> str:
    return _FIELD_LABELS.get(key, key.replace("_", " "))


def _all_action_types() -> list[tuple[str, str]]:
    options = []
    seen = set()
    for ntype, info in NODE_TYPE_INFO.items():
        if ntype in ("plan_operations", "read_state"):
            continue
        cat = info.get("category", "other")
        cat_label = {"llm": "AI 規劃", "data_input": "資料匯入",
                     "geoprocessing": "地理處理", "editing": "編輯操作",
                     "display": "圖層顯示", "layout": "版面輸出",
                     "utility": "工具節點", "agent": "專家驗證"}.get(cat, cat)
        key = (cat_label, ntype)
        if key not in seen:
            seen.add(key)
            label = info.get("label", ntype)
            options.append((ntype, cat_label + "  " + label))
    return options


def _schema_keys(ntype: str) -> list[str]:
    info = NODE_TYPE_INFO.get(ntype)
    if info is None:
        return []
    return list(info.get("params_schema", []))
