# -*- coding: utf-8 -*-
"""預設工作流：把手冊中的步驟串成完整流程。

每個工作流是一個 JSON 結構，對應「手冊中的一整串操作」。
"""
from __future__ import annotations

from arcgis_automation.workflow.models import Workflow, WorkflowNode, WorkflowEdge, NodePosition


def make_sample_workflows() -> list[Workflow]:
    """產出範例工作流清單（手冊步驟的完整組合）。"""
    return [
        _workflow_import_data(),
        _workflow_buffer_clip_export(),
        _workflow_xy_to_points(),
        _workflow_create_edit_export(),
        _workflow_image_overlay_calibrate(),
        _workflow_geometry_analysis(),
        _workflow_map_styling(),
        _workflow_validated_export(),
        _workflow_batch_buffer_export(),
    ]


def _make_read_node(x: float, y: float) -> WorkflowNode:
    return WorkflowNode(id="n_read", type="read_state", label="讀取地圖狀態", position=NodePosition(x=x, y=y))


def _workflow_import_data() -> Workflow:
    nodes = [
        _make_read_node(50, 50),
        WorkflowNode(id="n_add1", type="add_layer", label="匯入 roads.shp",
                     params={"layer": "roads", "data_path": "C:\\data\\roads.shp"},
                     position=NodePosition(x=50, y=200)),
        WorkflowNode(id="n_add2", type="add_layer", label="匯入 districts.shp",
                     params={"layer": "districts", "data_path": "C:\\data\\districts.shp"},
                     position=NodePosition(x=250, y=200)),
        WorkflowNode(id="n_add3", type="add_layer", label="匯入 rivers.kml",
                     params={"layer": "rivers", "data_path": "C:\\data\\rivers.kml"},
                     position=NodePosition(x=450, y=200)),
        WorkflowNode(id="n_export", type="export_layout", label="匯出 PDF",
                     params={"output_path": "C:\\output\\imported_map.pdf"},
                     position=NodePosition(x=250, y=380)),
    ]
    edges = [
        WorkflowEdge(id="e1", source="n_read", target="n_add1"),
        WorkflowEdge(id="e2", source="n_read", target="n_add2"),
        WorkflowEdge(id="e3", source="n_read", target="n_add3"),
        WorkflowEdge(id="e4", source="n_add1", target="n_export"),
        WorkflowEdge(id="e5", source="n_add2", target="n_export"),
        WorkflowEdge(id="e6", source="n_add3", target="n_export"),
    ]
    return Workflow(id="import_data", name="匯入資料到地圖",
                    description="讀取狀態 → 匯入多個圖層 → 匯出 PDF",
                    nodes=nodes, edges=edges, version=1)


def _workflow_buffer_clip_export() -> Workflow:
    nodes = [
        _make_read_node(50, 50),
        WorkflowNode(id="n_buffer", type="buffer", label="buffer schools 500m",
                     params={"input_layer": "schools", "distance": "500 Meters",
                             "output_path": "C:\\output\\school_buffer.shp"},
                     position=NodePosition(x=50, y=200)),
        WorkflowNode(id="n_clip", type="clip", label="clip population with buffer",
                     params={"input_features": "population", "clip_features": "C:\\output\\school_buffer.shp",
                             "output_path": "C:\\output\\clipped_population.shp"},
                     position=NodePosition(x=250, y=200)),
        WorkflowNode(id="n_export", type="export_layout", label="匯出 PNG",
                     params={"output_path": "C:\\output\\buffer_clip_result.png"},
                     position=NodePosition(x=450, y=200)),
    ]
    edges = [
        WorkflowEdge(id="e1", source="n_read", target="n_buffer"),
        WorkflowEdge(id="e2", source="n_buffer", target="n_clip"),
        WorkflowEdge(id="e3", source="n_clip", target="n_export"),
    ]
    return Workflow(id="buffer_clip_export", name="緩衝區裁切分析",
                    description="buffer schools → clip population → 匯出結果",
                    nodes=nodes, edges=edges, version=1)


def _workflow_xy_to_points() -> Workflow:
    nodes = [
        _make_read_node(50, 50),
        WorkflowNode(id="n_xy", type="add_xy_table", label="sites.xlsx 點位化",
                     params={"layer": "調查站點", "data_path": "C:\\data\\sites.xlsx",
                             "x_field": "Longitude", "y_field": "Latitude", "spatial_reference": 4326},
                     position=NodePosition(x=250, y=200)),
        WorkflowNode(id="n_export", type="export_layout", label="匯出 PDF",
                     params={"output_path": "C:\\output\\sites_map.pdf"},
                     position=NodePosition(x=450, y=200)),
    ]
    edges = [WorkflowEdge(id="e1", source="n_read", target="n_xy"),
             WorkflowEdge(id="e2", source="n_xy", target="n_export")]
    return Workflow(id="xy_to_points", name="座標表格點位化",
                    description="讀取狀態 → XY 表格轉點位 → 匯出地圖",
                    nodes=nodes, edges=edges, version=1)


def _workflow_create_edit_export() -> Workflow:
    nodes = [
        WorkflowNode(id="n_create", type="create_feature_class", label="建立 zones.shp",
                     params={"output_path": "C:\\output\\zones.shp", "geometry_type": "POLYGON",
                             "spatial_reference": 3826,
                             "fields": [{"name": "zone_name", "type": "TEXT", "length": 50},
                                        {"name": "area_sqm", "type": "DOUBLE"}]},
                     position=NodePosition(x=50, y=50)),
        WorkflowNode(id="n_edit", type="start_editing", label="啟動編輯",
                     params={"layer": "zones"}, position=NodePosition(x=250, y=50)),
        WorkflowNode(id="n_addfeat", type="add_feature", label="新增要素",
                     params={"layer": "zones", "geometry_type": "POLYGON",
                             "points": [[[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]]],
                             "attributes": {"zone_name": "A"}},
                     position=NodePosition(x=450, y=50)),
        WorkflowNode(id="n_addfield", type="add_field", label="新增 area_sqm 欄位",
                     params={"layer": "zones", "fields": [{"name": "area_sqm", "type": "DOUBLE"}]},
                     position=NodePosition(x=650, y=50)),
        WorkflowNode(id="n_calc", type="calculate_field", label="計算面積",
                     params={"layer": "zones", "field": "area_sqm", "expression": "!SHAPE.area!"},
                     position=NodePosition(x=850, y=50)),
        WorkflowNode(id="n_excel", type="export_to_excel", label="匯出 Excel",
                     params={"layer": "zones", "output_path": "C:\\output\\zones.xlsx"},
                     position=NodePosition(x=850, y=200)),
    ]
    edges = [WorkflowEdge(id="e1", source="n_create", target="n_edit"),
             WorkflowEdge(id="e2", source="n_edit", target="n_addfeat"),
             WorkflowEdge(id="e3", source="n_addfeat", target="n_addfield"),
             WorkflowEdge(id="e4", source="n_addfield", target="n_calc"),
             WorkflowEdge(id="e5", source="n_calc", target="n_excel")]
    return Workflow(id="create_edit_export", name="新建圖層並計算面積",
                    description="建立圖層 → 啟動編輯 → 新增要素 → 新增欄位 → 計算面積 → 匯出 Excel",
                    nodes=nodes, edges=edges, version=1)


def _workflow_image_overlay_calibrate() -> Workflow:
    nodes = [
        _make_read_node(50, 50),
        WorkflowNode(id="n_add_img", type="add_layer", label="加入影像底圖",
                     params={"layer": "aerial", "data_path": "C:\\data\\aerial.jpg"},
                     position=NodePosition(x=50, y=200)),
        WorkflowNode(id="n_calibrate", type="calibrate_raster", label="校準座標系 TWD97",
                     params={"layer": "aerial", "spatial_reference": 3826},
                     position=NodePosition(x=250, y=200)),
        WorkflowNode(id="n_export", type="export_layout", label="匯出 PNG",
                     params={"output_path": "C:\\output\\overlay_map.png"},
                     position=NodePosition(x=450, y=200)),
    ]
    edges = [WorkflowEdge(id="e1", source="n_read", target="n_add_img"),
             WorkflowEdge(id="e2", source="n_add_img", target="n_calibrate"),
             WorkflowEdge(id="e3", source="n_calibrate", target="n_export")]
    return Workflow(id="image_overlay_calibrate", name="影像底圖套疊校準",
                    description="讀取狀態 → 加入影像 → 校準座標系 → 匯出",
                    nodes=nodes, edges=edges, version=1)


def _workflow_geometry_analysis() -> Workflow:
    """交集分析 → 面轉點 → KML 匯出。"""
    nodes = [
        _make_read_node(50, 50),
        WorkflowNode(id="n_inter", type="intersection", label="zones ∩ parks",
                     params={"input_features": "zones", "join_features": "parks",
                             "output_path": "C:\\output\\zone_park_intersect.shp"},
                     position=NodePosition(x=50, y=200)),
        WorkflowNode(id="n_pt", type="polygon_to_point", label="轉為質心點",
                     params={"input_layer": "C:\\output\\zone_park_intersect.shp",
                             "output_path": "C:\\output\\zone_centroids.shp"},
                     position=NodePosition(x=250, y=200)),
        WorkflowNode(id="n_kml", type="kml_export", label="匯出 KML",
                     params={"layer": "C:\\output\\zone_centroids.shp",
                             "output_path": "C:\\output\\zone_centroids.kml"},
                     position=NodePosition(x=450, y=200)),
    ]
    edges = [WorkflowEdge(id="e1", source="n_read", target="n_inter"),
             WorkflowEdge(id="e2", source="n_inter", target="n_pt"),
             WorkflowEdge(id="e3", source="n_pt", target="n_kml")]
    return Workflow(id="geometry_analysis", name="幾何分析與 KML 匯出",
                    description="交集分析 → 面轉點 → KML 匯出",
                    nodes=nodes, edges=edges, version=1)


def _workflow_map_styling() -> Workflow:
    """圖層篩選 → 符號化 → 標籤 → 定義查詢 → 匯出。"""
    nodes = [
        _make_read_node(50, 50),
        WorkflowNode(id="n_add", type="add_layer", label="匯入 parcels.shp",
                     params={"layer": "parcels", "data_path": "C:\\data\\parcels.shp"},
                     position=NodePosition(x=50, y=200)),
        WorkflowNode(id="n_query", type="definition_query", label="定義查詢 owner='A'",
                     params={"layer": "parcels", "where_clause": "owner = 'A'"},
                     position=NodePosition(x=250, y=200)),
        WorkflowNode(id="n_sym", type="set_symbology", label="符號化顏色",
                     params={"layer": "parcels",
                             "params": {"symbology_layer_file": "C:\\data\\parcels.lyrx"}},
                     position=NodePosition(x=450, y=200)),
        WorkflowNode(id="n_label", type="set_label", label="加上 Owner 標籤",
                     params={"layer": "parcels", "params": {"expression": "[owner]"}},
                     position=NodePosition(x=650, y=200)),
        WorkflowNode(id="n_legend", type="set_legend", label="移動圖例",
                     params={"params": {"x": 50, "y": 50, "width": 200, "height": 150}},
                     position=NodePosition(x=650, y=350)),
        WorkflowNode(id="n_north", type="set_north_arrow", label="移動指北針",
                     params={"params": {"x": 750, "y": 50, "width": 50, "height": 50}},
                     position=NodePosition(x=750, y=350)),
        WorkflowNode(id="n_scale", type="set_scale_bar", label="移動比例尺",
                     params={"params": {"x": 50, "y": 650, "width": 200, "height": 30}},
                     position=NodePosition(x=50, y=500)),
        WorkflowNode(id="n_export", type="export_layout", label="匯出 PDF",
                     params={"output_path": "C:\\output\\styled_parcels.pdf"},
                     position=NodePosition(x=450, y=500)),
    ]
    edges = [
        WorkflowEdge(id="e1", source="n_read", target="n_add"),
        WorkflowEdge(id="e2", source="n_add", target="n_query"),
        WorkflowEdge(id="e3", source="n_query", target="n_sym"),
        WorkflowEdge(id="e4", source="n_sym", target="n_label"),
        WorkflowEdge(id="e5", source="n_label", target="n_export"),
        WorkflowEdge(id="e6", source="n_label", target="n_legend"),
        WorkflowEdge(id="e7", source="n_label", target="n_north"),
        WorkflowEdge(id="e8", source="n_label", target="n_scale"),
    ]
    return Workflow(id="map_styling", name="地圖圖層符號化與排版",
                    description="匯入圖層 → 定義查詢 → 符號化 → 標籤 → 圖例/指北針/比例尺 → 匯出",
                    nodes=nodes, edges=edges, version=1)


def _workflow_validated_export() -> Workflow:
    """全驗證工作流：AI 規劃 → 地理處理 → 三專家人格審閱 → 匯出。"""
    nodes = [
        WorkflowNode(id="n_plan", type="plan_operations", label="AI 規劃操作",
                     params={"requirement_text": "匯入 roads.shp 並建立 500m 緩衝區，然後匯出 PDF"},
                     position=NodePosition(x=50, y=50)),
        WorkflowNode(id="n_buffer", type="buffer", label="緩衝區分析",
                     params={"input_layer": "roads", "distance": "500 Meters",
                             "output_path": "C:\\output\\roads_buffer.shp"},
                     position=NodePosition(x=50, y=200)),
        WorkflowNode(id="n_review", type="code_review", label="程式碼審閱",
                     params={"workflow_json": ""},
                     position=NodePosition(x=250, y=200)),
        WorkflowNode(id="n_security", type="security_audit", label="安全審視",
                     params={"workflow_json": ""},
                     position=NodePosition(x=450, y=200)),
        WorkflowNode(id="n_quality", type="data_quality_check", label="資料品質檢查",
                     params={"workflow_json": ""},
                     position=NodePosition(x=650, y=200)),
        WorkflowNode(id="n_validate", type="workflow_validation", label="結構驗證",
                     params={"workflow_json": ""},
                     position=NodePosition(x=850, y=200)),
        WorkflowNode(id="n_testgen", type="test_generation", label="測試情境生成",
                     params={"workflow_json": ""},
                     position=NodePosition(x=1050, y=200)),
        WorkflowNode(id="n_export", type="export_layout", label="匯出 PDF",
                     params={"output_path": "C:\\output\\validated_map.pdf"},
                     position=NodePosition(x=450, y=350)),
    ]
    edges = [
        WorkflowEdge(id="e1", source="n_plan", target="n_buffer"),
        WorkflowEdge(id="e2", source="n_buffer", target="n_review"),
        WorkflowEdge(id="e3", source="n_review", target="n_security"),
        WorkflowEdge(id="e4", source="n_security", target="n_quality"),
        WorkflowEdge(id="e5", source="n_quality", target="n_validate"),
        WorkflowEdge(id="e6", source="n_validate", target="n_testgen"),
        WorkflowEdge(id="e7", source="n_testgen", target="n_export"),
    ]
    return Workflow(id="validated_export", name="完整驗證匯出流程",
                    description="AI 規劃 → 緩衝區分析 → 程式碼審閱 → 安全審視 → 資料品質檢查 → 結構驗證 → 測試生成 → 匯出 PDF",
                    nodes=nodes, edges=edges, version=1)


def _workflow_batch_buffer_export() -> Workflow:
    """批量處理：對多個輸入檔案逐一建立緩衝區並匯出結果。"""
    nodes = [
        _make_read_node(50, 50),
        WorkflowNode(id="n_batch", type="batch_loop", label="批次緩衝區處理",
                     params={"items": ["schools.shp", "hospitals.shp", "parks.shp"],
                             "item_var": "file"},
                     position=NodePosition(x=50, y=200)),
        WorkflowNode(id="n_buffer", type="buffer", label="建立緩衝區",
                     params={"input_layer": "{file}", "distance": "500 Meters",
                             "output_path": "C:\\output\\buffer_{file}"},
                     position=NodePosition(x=50, y=350)),
        WorkflowNode(id="n_export", type="export_layout", label="匯出結果",
                     params={"output_path": "C:\\output\\batch_result_{file}.pdf"},
                     position=NodePosition(x=50, y=500)),
    ]
    edges = [
        WorkflowEdge(id="e1", source="n_read", target="n_batch"),
        WorkflowEdge(id="e2", source="n_batch", target="n_buffer"),
        WorkflowEdge(id="e3", source="n_buffer", target="n_export"),
    ]
    return Workflow(id="batch_buffer_export", name="批量緩衝區分析",
                    description="讀取狀態 → 批次循環：對每個輸入檔案建立緩衝區並匯出",
                    nodes=nodes, edges=edges, version=1)


def get_builtin_workflows() -> list[Workflow]:
    return make_sample_workflows()
