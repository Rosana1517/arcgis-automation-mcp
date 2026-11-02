# -*- coding: utf-8 -*-
"""SPEC §50 golden fixtures 的契約測試：釘住 fixtures 不跟 tool_schemas 漂移，
也不跟 GOLDEN_DATASET_SPEC.md 的 case 衝突。
"""
from __future__ import annotations

from arcgis_automation.eval.golden_tasks import (
    GOLDEN_TASKS,
    dataset_version,
    supported_tasks,
    unsupported_tasks,
)
from arcgis_automation.eval.schema_check import is_unsupported_action
from arcgis_automation.tool_schemas import catalog_actions


def test_task_ids_are_unique() -> None:
    ids = [t.task_id for t in GOLDEN_TASKS]
    assert len(ids) == len(set(ids))


def test_supported_expected_actions_exist_in_catalog() -> None:
    catalog = catalog_actions()
    for task in supported_tasks():
        assert task.expected_actions, "supported 任務必須有期望 action"
        for action in task.expected_actions:
            assert action in catalog, "%s 的期望 action %s 不在目錄" % (
                task.task_id, action)


def test_expected_params_length_matches_actions() -> None:
    for task in GOLDEN_TASKS:
        if task.expected_params:
            assert len(task.expected_params) == len(task.expected_actions)


def test_unsupported_tasks_have_no_runnable_expected_actions() -> None:
    for task in unsupported_tasks():
        # unsupported 任務不應期望任何「有引擎支援」的 action。
        for action in task.expected_actions:
            assert is_unsupported_action(action)


def test_dataset_version_is_content_addressed() -> None:
    assert dataset_version().startswith("golden-gis-v1+")


def test_covers_core_golden_cases() -> None:
    # 對齊 GOLDEN_DATASET_SPEC：至少涵蓋 Buffer / Intersect / Clip / Unicode / unsupported。
    ids = {t.task_id for t in GOLDEN_TASKS}
    for required in ("G-01-buffer", "G-02-intersect", "G-02b-clip",
                     "G-06-unicode-load-buffer"):
        assert required in ids
    assert unsupported_tasks(), "必須有 unsupported 任務（§49 unsupported correctness）"
