# -*- coding: utf-8 -*-
"""工作流 UI 共用元件：節點類型下拉選單的選項清單。

2026-10-30 第二次重設計：`WorkflowCard`（Canvas 自繪卡片、150px 高、
按鈕用座標命中測試）已移除——工作流清單改由 `gui_workflow_tabs` 的
`ttk.Treeview` 呈現，點選、鍵盤操作、欄寬調整都由原生元件負責。
本檔只剩「節點型別 → 分類中文名」的對照，供表單下拉與清單預覽共用。
"""
from __future__ import annotations

from arcgis_automation.workflow.node_types import NODE_TYPE_INFO

CATEGORY_LABEL = {
    "llm": "AI 規劃", "data_input": "資料匯入", "geoprocessing": "地理處理",
    "editing": "編輯操作", "display": "圖層顯示", "layout": "版面輸出",
    "utility": "工具節點", "agent": "專家驗證",
}


def make_node_type_options() -> list:
    """回傳 [(型別, "分類  名稱"), ...]，供節點表單的下拉選單使用。"""
    items = []
    seen = set()
    for ntype, info in NODE_TYPE_INFO.items():
        cat = info.get("category", "other")
        cat_label = CATEGORY_LABEL.get(cat, cat)
        key = (cat_label, ntype)
        if key not in seen:
            seen.add(key)
            items.append((ntype, cat_label + "  " + info.get("label", ntype)))
    return items


__all__ = ["make_node_type_options", "CATEGORY_LABEL"]
