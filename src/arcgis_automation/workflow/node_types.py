# -*- coding: utf-8 -*-
"""工作流節點類型資訊與分類常數。

此模組獨立於資料模型，方便在模型檔案過長時單獨維護。
"""
from __future__ import annotations

from typing import Any

NODE_CATEGORIES: dict[str, str] = {
    "llm": "AI 規劃",
    "data_input": "資料匯入",
    "geoprocessing": "地理處理",
    "editing": "編輯操作",
    "display": "圖層顯示",
    "layout": "版面輸出",
    "utility": "工具節點",
    "agent": "專家驗證",
}

NODE_TYPE_INFO: dict[str, dict[str, Any]] = {
    "plan_operations": {
        "category": "llm",
        "label": "AI 規劃操作",
        "description": "用 LLM 把自然語言需求轉成可執行的 change_spec 串列",
        "params_schema": ["requirement_text"],
        "outputs": ["operations"],
    },
    "add_layer": {
        "category": "data_input",
        "label": "匯入圖層",
        "description": "把矢量圖層加入地圖（.shp / .lyr / .lyrx / .kml / .kmz）",
        "params_schema": ["layer", "data_path"],
        "outputs": ["layer_added"],
    },
    "add_xy_table": {
        "category": "data_input",
        "label": "座標表格點位化",
        "description": "把 Excel/CSV 經緯度欄位轉成點位圖層",
        "params_schema": ["layer", "data_path", "x_field", "y_field", "spatial_reference"],
        "outputs": ["xy_layer"],
    },
    "buffer": {
        "category": "geoprocessing",
        "label": "緩衝區分析",
        "description": "為指定圖層建立指定半徑的緩衝區",
        "params_schema": ["input_layer", "distance", "output_path"],
        "outputs": ["output_layer"],
    },
    "clip": {
        "category": "geoprocessing",
        "label": "裁切分析",
        "description": "以另一個圖層的範圍裁切目標圖層",
        "params_schema": ["input_layer", "clip_layer", "output_path"],
        "outputs": ["output_layer"],
    },
    "intersection": {
        "category": "geoprocessing",
        "label": "交集分析",
        "description": "計算兩個圖層的交集，保留兩者重疊部分屬性",
        "params_schema": ["input_layer", "intersect_layer", "output_path"],
        "outputs": ["output_layer"],
    },
    "polygon_to_point": {
        "category": "geoprocessing",
        "label": "面轉點",
        "description": "將面圖層的每個要素轉換為代表其質心的點位圖層",
        "params_schema": ["input_layer", "output_path"],
        "outputs": ["output_layer"],
    },
    "kml_export": {
        "category": "geoprocessing",
        "label": "KML 匯出",
        "description": "將點圖層座標轉換為 WGS84 並匯出為 KML",
        "params_schema": ["input_layer", "output_path"],
        "outputs": ["kml_file"],
    },
    "create_feature_class": {
        "category": "editing",
        "label": "新建圖層",
        "description": "從零建立新的點、線或面圖層",
        "params_schema": ["output_path", "geometry_type", "spatial_reference", "fields"],
        "outputs": ["new_layer"],
    },
    "start_editing": {
        "category": "editing",
        "label": "啟動編輯",
        "description": "對指定圖層啟動編輯工作階段",
        "params_schema": ["layer"],
        "outputs": ["edit_session"],
    },
    "add_feature": {
        "category": "editing",
        "label": "新增要素",
        "description": "在編輯中的圖層新增一個要素",
        "params_schema": ["layer", "geometry", "attributes"],
        "outputs": ["feature_added"],
    },
    "add_field": {
        "category": "editing",
        "label": "新增欄位",
        "description": "在既有圖層上增加新欄位",
        "params_schema": ["layer", "field_name", "field_type", "field_length"],
        "outputs": ["field_added"],
    },
    "calculate_field": {
        "category": "editing",
        "label": "計算欄位",
        "description": "用表達式計算欄位值",
        "params_schema": ["layer", "field_name", "expression"],
        "outputs": ["field_calculated"],
    },
    "export_to_excel": {
        "category": "editing",
        "label": "匯出到 Excel",
        "description": "把圖層屬性匯出成 Excel 檔案",
        "params_schema": ["layer", "output_path"],
        "outputs": ["excel_file"],
    },
    "set_symbology": {
        "category": "display",
        "label": "符號化設定",
        "description": "調整圖層的符號化（顏色、大小、分類）",
        "params_schema": ["layer", "symbology_layer_file"],
        "outputs": ["symbology_updated"],
    },
    "set_label": {
        "category": "display",
        "label": "標籤設定",
        "description": "為圖層加上文字標籤",
        "params_schema": ["layer", "label_field", "label_expression"],
        "outputs": ["labels_set"],
    },
    "definition_query": {
        "category": "display",
        "label": "定義查詢",
        "description": "用 SQL WHERE 條件篩選圖層顯示範圍",
        "params_schema": ["layer", "where_clause"],
        "outputs": ["query_applied"],
    },
    "calibrate_raster": {
        "category": "display",
        "label": "影像定位校準",
        "description": "為附有 world file 的影像補上投影定義",
        "params_schema": ["layer", "spatial_reference"],
        "outputs": ["raster_calibrated"],
    },
    "export_layout": {
        "category": "layout",
        "label": "匯出版面",
        "description": "把地圖版面匯出成 PDF/PNG/JPG/TIFF",
        "params_schema": ["output_path"],
        "outputs": ["exported_file"],
    },
    "set_legend": {
        "category": "layout",
        "label": "圖例位置",
        "description": "移動或縮放版面中現有的圖例（無法新增）",
        "params_schema": ["x", "y", "width", "height"],
        "outputs": ["legend_moved"],
    },
    "set_north_arrow": {
        "category": "layout",
        "label": "指北針位置",
        "description": "移動或縮放版面中現有的指北針（無法新增）",
        "params_schema": ["x", "y", "width", "height"],
        "outputs": ["north_arrow_moved"],
    },
    "set_scale_bar": {
        "category": "layout",
        "label": "比例尺位置",
        "description": "移動或縮放版面中現有的比例尺（無法新增）",
        "params_schema": ["x", "y", "width", "height"],
        "outputs": ["scale_bar_moved"],
    },
    "read_state": {
        "category": "utility",
        "label": "讀取狀態",
        "description": "讀取目前地圖專案的狀態（圖層清單、座標系統等）",
        "params_schema": [],
        "outputs": ["state"],
    },
    "code_review": {
        "category": "agent",
        "label": "程式碼審閱",
        "description": "用 Code Reviewer 專家人格審閱工作流定義的正確性、安全與可維護性",
        "params_schema": ["workflow_json"],
        "outputs": ["issues", "blocker_count"],
    },
    "security_audit": {
        "category": "agent",
        "label": "安全審視",
        "description": "用 Security Engineer 專家人格進行 STRIDE 威脅建模與脆弱點掃描",
        "params_schema": ["workflow_json"],
        "outputs": ["findings", "critical_count"],
    },
    "data_quality_check": {
        "category": "agent",
        "label": "資料品質檢查",
        "description": "用 Data Engineer 專家人格檢查資料管線的幂等性、Schema 合約與異常恢復",
        "params_schema": ["workflow_json"],
        "outputs": ["issues", "blocker_count"],
    },
    "workflow_validation": {
        "category": "agent",
        "label": "工作流驗證",
        "description": "用 Workflow Architect + GIS QA 專家人格驗證 DAG 結構、batch_loop 邏輯與 edge case 完整性",
        "params_schema": ["workflow_json"],
        "outputs": ["findings", "critical_count", "is_pass"],
    },
    "test_generation": {
        "category": "agent",
        "label": "測試情境生成",
        "description": "用 QA Testing Engineer 專家人格從工作流產生可執行測試情境與覆蓋缺口",
        "params_schema": ["workflow_json"],
        "outputs": ["test_cases", "coverage_gaps", "case_count"],
    },
    "batch_loop": {
        "category": "utility",
        "label": "批次循環",
        "description": "對 items 陣列逐項執行其下游子工作流（支援 {item} 字串替換）",
        "params_schema": ["items", "item_var"],
        "outputs": ["iteration_results", "success_count", "failure_count"],
    },
}


def get_node_type_info(node_type: str) -> dict[str, Any] | None:
    return NODE_TYPE_INFO.get(node_type)


def get_all_supported_actions() -> list[str]:
    """回傳所有支援的 action 名稱（不含 plan_operations / read_state）。"""
    return [t for t in NODE_TYPE_INFO if t not in ("plan_operations", "read_state")]
