# -*- coding: utf-8 -*-
"""SPEC v2.5 §49 AI Evaluation / §50 Golden GIS Dataset / §51 Test Pyramid
的跑分管線（unit 等級）。

對外入口：golden 任務 fixtures、單任務計分器、聚合 runner、§40 回寫。
幻覺／schema 判定一律走 `tool_schemas` 單一真相（見 `schema_check`）。
"""
from __future__ import annotations

from arcgis_automation.eval.golden_tasks import (
    GOLDEN_TASKS,
    GoldenTask,
    dataset_version,
    supported_tasks,
    unsupported_tasks,
)
from arcgis_automation.eval.runner import EvalReport, record_to_profile, run_eval
from arcgis_automation.eval.schema_check import (
    is_known_action,
    is_unsupported_action,
    validate_params,
)
from arcgis_automation.eval.scorer import TaskScore, score_task

__all__ = [
    "GOLDEN_TASKS", "EvalReport", "GoldenTask", "TaskScore", "dataset_version",
    "is_known_action", "is_unsupported_action", "record_to_profile", "run_eval",
    "score_task", "supported_tasks", "unsupported_tasks", "validate_params",
]
