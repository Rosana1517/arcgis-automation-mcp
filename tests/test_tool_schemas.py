# -*- coding: utf-8 -*-
"""SPEC v2.5 §41 Portable Agent Baseline — tool_schemas 單一真相契約測試。

這批的用意是把 handoff §5.3 診斷的「六處各自維護 action 清單、靜默漂移」釘死：
- 目錄必須**恰好等於** adapter 的可執行 action 集（多一個少一個都紅）。
- 目錄每個 action（除了明示不支援的 add_legend）都必須出現在 LLM prompt（一旦
  prompt 漏寫或打錯字——如先前的 `arpy_mapping_no_add_legend`——立刻紅）。
- node_actions 的參數別名必須就是 tool_schemas 的別名（證明真的單源，沒有第二份）。
"""
from __future__ import annotations

from arcgis_automation import tool_schemas
from arcgis_automation.adapters.arcpy_legacy_adapter import _SUPPORTED_ACTIONS as LEGACY
from arcgis_automation.adapters.arcpy_pro_adapter import _SUPPORTED_ACTIONS as PRO
from arcgis_automation.llm_clients.openai_compatible_client import _PLAN_SYSTEM_PROMPT
from arcgis_automation.tool_registry import default_tool_definitions
from arcgis_automation.workflow import node_actions


def test_catalog_is_exactly_the_adapter_action_set():
    """目錄＝LEGACY ∪ PRO，恰好相等——這是『單一真相』的硬約束。"""
    assert tool_schemas.catalog_actions() == (LEGACY | PRO)


def test_every_catalog_action_is_documented_in_prompt():
    """每個 action（add_legend 除外，它本身就宣告不支援）都要在 prompt 裡有說明。"""
    for action in tool_schemas.catalog_actions():
        assert action in _PLAN_SYSTEM_PROMPT, action


def test_node_action_aliases_come_from_single_source():
    """node_actions 不再自維護別名表，必須就是 tool_schemas 的那一份。"""
    assert node_actions._ACTION_PARAM_ALIASES == tool_schemas.all_param_aliases()
    # 且內容正確（clip/intersection 的節點名 → adapter 正式名）。
    assert tool_schemas.param_aliases("clip") == {
        "input_layer": "input_features", "clip_layer": "clip_features"}


def test_layout_elements_are_arcmap_only():
    """arcpy.mapping 版面元素 Pro 沒有——這正是 PRO 比 LEGACY 少掉的三個。"""
    assert LEGACY - PRO == {"set_legend", "set_north_arrow", "set_scale_bar"}
    for action in ("set_legend", "set_north_arrow", "set_scale_bar"):
        assert tool_schemas.get_schema(action).backends == tool_schemas.ARCMAP_ONLY


def test_backend_execution_sets():
    """可執行集合：QGIS 目前只有 buffer；ArcMap 可執行＝全目錄減 add_legend。"""
    assert tool_schemas.actions_for_backend("qgis") == ["buffer"]
    arcmap = set(tool_schemas.actions_for_backend("arcmap"))
    assert arcmap == tool_schemas.catalog_actions() - {"add_legend"}


def test_add_legend_is_documented_but_unsupported():
    schema = tool_schemas.get_schema("add_legend")
    assert schema is not None
    assert schema.backends == tool_schemas.NONE
    assert schema.required_args() == []


def test_json_schema_shape_matches_required_args():
    """§41「JSON-schema arguments」：json_schema() 輸出標準 object schema。"""
    schema = tool_schemas.get_schema("clip").json_schema()
    assert schema["type"] == "object"
    assert schema["required"] == ["input_features", "clip_features", "output_path"]
    assert schema["properties"]["output_path"] == {"type": "string"}
    assert schema["additionalProperties"] is False
    # 整數型別要如實標出（spatial_reference 不是字串）。
    xy = tool_schemas.get_schema("add_xy_table").json_schema()
    assert xy["properties"]["spatial_reference"] == {"type": "integer"}


def test_registry_tools_are_a_subset_of_the_catalog():
    """tool_registry 是給 Application Service 的策畫子集，不得列出目錄沒有的 action。"""
    catalog = tool_schemas.catalog_actions()
    for definition in default_tool_definitions():
        assert definition.name in catalog, definition.name
