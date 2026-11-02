# -*- coding: utf-8 -*-
"""SPEC v2.5 §41 Portable Agent Feature Baseline 的單一真相：GIS action 目錄。

為什麼要這個檔（handoff §5.3 的結論）：先前「LLM prompt 的 prose 清單」、
「tool_registry 的 6 個 ToolDefinition」、「node_actions 的參數別名表」、
「adapter 的 _SUPPORTED_ACTIONS」四處各自維護同一批 action，彼此會**靜默漂移**
（prompt 曾出現 `arpy_mapping_no_add_legend` 的 typo、registry 只列 6 個卻有 22 個
可執行）。本模組把「有哪些 action、各需要哪些 JSON-schema 參數、哪些引擎支援、
節點參數別名」收斂成**一個**來源，其餘模組一律從這裡取，並由契約測試釘住。

§41 核心能力「JSON-schema arguments」「typed workflow draft」就建立在這裡：
`ToolSchema.json_schema()` 直接輸出可餵給（未來的）原生 function calling 的
參數 schema，現在也先用於驗證與 prompt 一致性。**本模組不切換 tool calling**
（那是另一個決策），只提供單一真相。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

# 引擎分組。COMMON＝ArcMap 與 ArcGIS Pro 都有；ARCMAP_ONLY＝arcpy.mapping 版面
# 專屬（Pro 沒有）；QGIS_OK＝連 QGIS worker 都已實作並真機驗證（目前只有 buffer）。
COMMON = ("arcmap", "arcgis_pro")
ARCMAP_ONLY = ("arcmap",)
QGIS_OK = ("arcmap", "arcgis_pro", "qgis")
NONE: tuple[str, ...] = ()               # 文件化但兩引擎都不支援（add_legend）

_STR, _INT, _ARR, _OBJ = "string", "integer", "array", "object"


@dataclass(frozen=True)
class ToolSchema:
    """一個 GIS action 的權威描述。`required`/`optional` 是 {參數名: JSON type}。"""

    name: str
    summary: str
    backends: tuple[str, ...]
    required: dict[str, str] = field(default_factory=dict)
    optional: dict[str, str] = field(default_factory=dict)
    aliases: dict[str, str] = field(default_factory=dict)   # 節點參數名 → 正式名

    def required_args(self) -> list[str]:
        return list(self.required)

    def supports(self, backend: str) -> bool:
        return backend in self.backends

    def json_schema(self) -> dict[str, Any]:
        """標準 JSON-schema（object）：§41「JSON-schema arguments」的落地輸出。"""
        properties = {name: {"type": typ}
                      for name, typ in {**self.required, **self.optional}.items()}
        return {"type": "object", "required": list(self.required),
                "properties": properties, "additionalProperties": False}


def _s(name: str, summary: str, backends: tuple[str, ...],
       required: dict[str, str] | None = None,
       optional: dict[str, str] | None = None,
       aliases: dict[str, str] | None = None) -> ToolSchema:
    return ToolSchema(name=name, summary=summary, backends=backends,
                      required=required or {}, optional=optional or {},
                      aliases=aliases or {})


# ── 單一真相：22 個 action（與 adapter._SUPPORTED_ACTIONS 等量，由契約測試釘住）──
_SCHEMAS: tuple[ToolSchema, ...] = (
    _s("add_layer", "將既有圖層加入專案", COMMON,
       {"layer": _STR, "data_path": _STR}),
    _s("add_xy_table", "由座標表格（X/Y 或經緯度）建立點圖層", COMMON,
       {"layer": _STR, "data_path": _STR, "x_field": _STR, "y_field": _STR,
        "spatial_reference": _INT}),
    _s("set_symbology", "套用符號化設定", COMMON,
       {"layer": _STR, "params": _OBJ}),
    _s("set_label", "套用標註設定", COMMON, {"layer": _STR, "params": _OBJ}),
    _s("export_layout", "匯出版面（PDF/PNG…）", ARCMAP_ONLY, {"output_path": _STR}),
    _s("calibrate_raster", "為有 world file 的底圖補投影定義（僅 DefineProjection）",
       COMMON, {"layer": _STR, "spatial_reference": _INT}),
    _s("definition_query", "以 SQL WHERE 篩選圖層顯示內容", COMMON,
       {"layer": _STR, "where_clause": _STR}),
    _s("buffer", "建立輸入圖層的環域輸出", QGIS_OK,
       {"input_layer": _STR, "output_path": _STR, "distance": _STR}),
    _s("clip", "以裁切圖層產生輸出", COMMON,
       {"input_features": _STR, "clip_features": _STR, "output_path": _STR},
       aliases={"input_layer": "input_features", "clip_layer": "clip_features"}),
    _s("intersection", "產生兩圖層的相交輸出（帶兩者屬性）", COMMON,
       {"input_features": _STR, "join_features": _STR, "output_path": _STR},
       aliases={"input_layer": "input_features", "intersect_layer": "join_features"}),
    _s("polygon_to_point", "面圖層轉代表點圖層", COMMON,
       {"input_layer": _STR, "output_path": _STR}, {"point_location": _STR}),
    _s("kml_export", "將圖層匯出為 KML/KMZ", ARCMAP_ONLY,
       {"layer": _STR, "output_path": _STR}),
    _s("set_legend", "調整版面既有圖例（不能新增）", ARCMAP_ONLY,
       {"params": _OBJ}, {"element_name": _STR}),
    _s("set_north_arrow", "調整版面既有指北針（不能新增）", ARCMAP_ONLY,
       {"params": _OBJ}, {"element_name": _STR}),
    _s("set_scale_bar", "調整版面既有比例尺（不能新增）", ARCMAP_ONLY,
       {"params": _OBJ}, {"element_name": _STR}),
    _s("create_feature_class", "從零建立新 shapefile 圖層", COMMON,
       {"output_path": _STR},
       {"geometry_type": _STR, "spatial_reference": _INT, "fields": _ARR}),
    _s("start_editing", "開啟現有圖層的編輯模式", COMMON, {"layer": _STR}),
    _s("add_feature", "向圖層加入新要素", COMMON,
       {"layer": _STR, "points": _ARR}, {"geometry_type": _STR, "attributes": _OBJ}),
    _s("add_field", "在既有圖層新增欄位", COMMON, {"layer": _STR, "fields": _ARR}),
    _s("calculate_field", "計算欄位值", COMMON,
       {"layer": _STR, "field": _STR, "expression": _STR}, {"expression_type": _STR}),
    _s("export_to_excel", "將圖層匯出為 Excel（.xls）", COMMON,
       {"layer": _STR, "output_path": _STR}, {"where_clause": _STR}),
    _s("add_legend", "新增圖例（兩引擎皆不支援，回報 unsupported）", NONE),
)

TOOL_SCHEMAS: dict[str, ToolSchema] = {schema.name: schema for schema in _SCHEMAS}


def get_schema(action: str) -> ToolSchema | None:
    return TOOL_SCHEMAS.get(action)


def catalog_actions() -> frozenset[str]:
    """目錄裡所有 action 名稱（單一真相）。"""
    return frozenset(TOOL_SCHEMAS)


def actions_for_backend(backend: str) -> list[str]:
    return sorted(name for name, schema in TOOL_SCHEMAS.items()
                  if schema.supports(backend))


def param_aliases(action: str) -> dict[str, str]:
    """節點參數名 → adapter 正式名；node_actions 從這裡取，不再自維護一份。"""
    schema = TOOL_SCHEMAS.get(action)
    return dict(schema.aliases) if schema else {}


def all_param_aliases() -> dict[str, dict[str, str]]:
    return {name: dict(schema.aliases) for name, schema in TOOL_SCHEMAS.items()
            if schema.aliases}


__all__ = ["ARCMAP_ONLY", "COMMON", "NONE", "QGIS_OK", "TOOL_SCHEMAS", "ToolSchema",
           "actions_for_backend", "all_param_aliases", "catalog_actions",
           "get_schema", "param_aliases"]
