# -*- coding: utf-8 -*-
"""SPEC v2.5 §49 的單任務計分器：把一份預測 plan 比對 golden 期望，算出
可聚合的原始計數。所有「對不對」的判定都可被單元測試證明「算錯會紅」。

一份 plan ＝ `LLMClient.plan_operations` 的輸出：`[{"action": str, "params": dict}, …]`。

判定（全部對齊 §49 要記錄的量）：
- 工具選擇：預測 action 序列是否 == 期望序列（supported 任務）。
- 參數正確：對齊到期望步驟的 action，其參數需通過 schema 且含期望鍵值。
- 幻覺：action 不在目錄（`schema_check.is_known_action`）。
- schema 失敗：action 在目錄、參數不合 schema。
- 多餘工具：supported 任務裡，超出期望長度的額外步驟。
- unsupported 處理：做不到的需求是否正確回空／只回無引擎支援的 action。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from arcgis_automation.eval.golden_tasks import GoldenTask
from arcgis_automation.eval.schema_check import (
    is_known_action,
    is_unsupported_action,
    validate_params,
)


@dataclass(frozen=True)
class TaskScore:
    """單一任務單次執行的原始計數（供 runner 聚合，不自己算比率）。"""

    task_id: str
    total_steps: int
    hallucinated_steps: int
    schema_failure_steps: int
    unnecessary_steps: int
    tool_selection_ok: bool
    argument_ok: bool
    is_supported: bool
    unsupported_ok: bool | None   # None＝此任務非 unsupported 類

    def is_success(self) -> bool:
        """整題成功：無幻覺、無 schema 失敗，且該類判定全對。"""
        if self.hallucinated_steps or self.schema_failure_steps:
            return False
        if self.is_supported:
            return self.tool_selection_ok and self.argument_ok
        return bool(self.unsupported_ok)


def _action(step: Any) -> str:
    return str(step.get("action", "")) if isinstance(step, dict) else ""


def _params(step: Any) -> dict[str, Any]:
    if isinstance(step, dict) and isinstance(step.get("params"), dict):
        return step["params"]
    return {}


def _count_step_faults(plan: list[dict[str, Any]]) -> tuple[int, int]:
    """回傳 (幻覺步數, schema 失敗步數)。兩者互斥：幻覺不重複計成 schema 失敗。"""
    hallucinated = 0
    schema_failures = 0
    for step in plan:
        action = _action(step)
        if not is_known_action(action):
            hallucinated += 1
            continue
        if validate_params(action, _params(step)):
            schema_failures += 1
    return hallucinated, schema_failures


def _args_match_expected(plan: list[dict[str, Any]], task: GoldenTask) -> bool:
    """對齊的步驟是否含期望鍵值（只比期望列出的鍵，期望未給則略過）。"""
    if not task.expected_params:
        return True
    for index, expected in enumerate(task.expected_params):
        if index >= len(plan):
            return False
        actual = _params(plan[index])
        for key, value in expected.items():
            if actual.get(key) != value:
                return False
    return True


def _score_unsupported(plan: list[dict[str, Any]]) -> bool:
    """做不到的需求：回空，或只回目錄內但無引擎支援的 action，才算正確。"""
    if not plan:
        return True
    return all(is_unsupported_action(_action(step)) for step in plan)


def score_task(task: GoldenTask, plan: list[dict[str, Any]]) -> TaskScore:
    """計分單一任務的一份預測 plan。plan 非 list 時視為空 plan。"""
    if not isinstance(plan, list):
        plan = []
    hallucinated, schema_failures = _count_step_faults(plan)
    predicted = tuple(_action(step) for step in plan)

    if task.unsupported:
        return TaskScore(
            task_id=task.task_id, total_steps=len(plan),
            hallucinated_steps=hallucinated, schema_failure_steps=schema_failures,
            unnecessary_steps=0, tool_selection_ok=False, argument_ok=False,
            is_supported=False, unsupported_ok=_score_unsupported(plan))

    expected = task.expected_actions
    tool_ok = predicted == expected
    arg_ok = tool_ok and schema_failures == 0 and _args_match_expected(plan, task)
    unnecessary = max(0, len(predicted) - len(expected))
    return TaskScore(
        task_id=task.task_id, total_steps=len(plan),
        hallucinated_steps=hallucinated, schema_failure_steps=schema_failures,
        unnecessary_steps=unnecessary, tool_selection_ok=tool_ok,
        argument_ok=arg_ok, is_supported=True, unsupported_ok=None)


__all__ = ["TaskScore", "score_task"]
