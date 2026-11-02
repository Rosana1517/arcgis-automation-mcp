# -*- coding: utf-8 -*-
"""SPEC v2.5 §49/§50 評測的「幻覺 / schema 失敗」判定底座。

**單一真相**：action 是否存在、參數是否合法，一律問 `tool_schemas`
（§41 的目錄），不另立一份清單——否則評測器會跟真正的目錄靜默漂移，
把「評測說通過」變成跟執行層無關的自我安慰。

- 幻覺（hallucinated tool）＝規劃出的 action 不在 `catalog_actions()`。
- schema 失敗＝action 存在、但參數不符 `ToolSchema.json_schema()`
  （缺必填、型別不符、或有未宣告的多餘鍵，因為 additionalProperties=False）。
"""
from __future__ import annotations

from typing import Any

from arcgis_automation.tool_schemas import catalog_actions, get_schema

# JSON-schema type 名 → 可接受的 Python 型別。bool 刻意排除在 integer 之外
# （Python 的 bool 是 int 子類，若不擋，True 會被當成合法 integer）。
_TYPE_MAP: dict[str, tuple[type, ...]] = {
    "string": (str,),
    "integer": (int,),
    "array": (list, tuple),
    "object": (dict,),
}


def is_known_action(action: str) -> bool:
    """action 是否在目錄裡（單一真相）。不在＝幻覺。"""
    return action in catalog_actions()


def _type_ok(value: Any, json_type: str) -> bool:
    if json_type == "integer" and isinstance(value, bool):
        return False
    accepted = _TYPE_MAP.get(json_type)
    if accepted is None:
        return False
    return isinstance(value, accepted)


def validate_params(action: str, params: dict[str, Any]) -> list[str]:
    """回傳參數違規清單；空清單＝符合該 action 的 JSON-schema。

    幻覺（action 不存在）不在這裡判——交給 `is_known_action`，語意分開。
    對未知 action 這裡回空清單（沒有 schema 可比對），避免把幻覺重複計成
    schema 失敗。
    """
    schema = get_schema(action)
    if schema is None:
        return []
    spec = schema.json_schema()
    properties: dict[str, dict[str, str]] = spec["properties"]
    required: list[str] = spec["required"]
    errors: list[str] = []
    for name in required:
        if name not in params:
            errors.append("缺少必填參數 %s" % name)
    for name, value in params.items():
        prop = properties.get(name)
        if prop is None:
            errors.append("未宣告的多餘參數 %s" % name)
            continue
        if not _type_ok(value, prop["type"]):
            errors.append("參數 %s 型別應為 %s" % (name, prop["type"]))
    return errors


def is_unsupported_action(action: str) -> bool:
    """action 在目錄裡、但沒有任何引擎支援（backends 空，如 add_legend）。

    用於 unsupported-handling 判定：規劃出這種 action 等同「誠實回報做不到」，
    不計為幻覺（它確實在目錄），也不算正常可執行步驟。
    """
    schema = get_schema(action)
    return schema is not None and not schema.backends


__all__ = ["is_known_action", "is_unsupported_action", "validate_params"]
