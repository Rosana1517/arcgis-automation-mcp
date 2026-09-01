# -*- coding: utf-8 -*-
"""GUI 設定資料的一致性檢查。

這些是靜態資料之間的契約，壞掉時不會拋例外，只會讓使用者看到錯的東西
（進度條卡住、選了必定失敗的任務、對話框顯示不出來），只能靠測試擋。
2026-09-01 review 抓到的四個問題都屬於這一類：
  • STEP_MARKERS 有一個 run_flow 根本不會輸出的 "GIS 質檢"，那一格永遠不亮
  • STEP_LABELS 跟 STEP_MARKERS 長度關係沒有人在維護
  • 有四張任務卡對應的後端 action 不存在，選了必定失敗
  • RESULT_MESSAGES["partial"] 沒有任何程式碼會用到
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

# real_flow_core.py 在專案根目錄，不在 src/ 套件邊界內（見該檔案的模組說明）。
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from arcgis_automation.gui_presets import (  # noqa: E402
    HELP_TEXTS,
    RESULT_MESSAGES,
    STEP_LABELS,
    STEP_MARKERS,
    TASK_FIELDS,
    TASKS,
)

_REQUIRED_TASK_KEYS = {
    "id", "label", "icon", "desc", "example_text", "example_image",
    "needs_project", "needs_image", "needs_sources",
}


def test_step_labels_has_exactly_one_more_entry_than_markers():
    """每個 marker 對到一個 label，最後多一個是「跑完了」的文案。"""
    assert len(STEP_LABELS) == len(STEP_MARKERS) + 1


def test_every_step_marker_is_actually_emitted_by_run_flow():
    """marker 必須真的出現在 run_flow 的原始碼裡，否則那一格進度永遠不會亮。"""
    source = (_PROJECT_ROOT / "real_flow_core.py").read_text(encoding="utf-8")
    missing = [marker for marker in STEP_MARKERS if marker not in source]
    assert not missing, f"這些 STEP_MARKERS 在 real_flow_core.py 裡找不到：{missing}"


def test_result_messages_cover_every_flow_outcome():
    from real_flow_core import FlowOutcome

    missing = [o.value for o in FlowOutcome if o.value not in RESULT_MESSAGES]
    assert not missing, f"RESULT_MESSAGES 少了這些 FlowOutcome：{missing}"


def test_result_messages_has_no_unused_entry():
    from real_flow_core import FlowOutcome

    known = {o.value for o in FlowOutcome}
    extra = sorted(set(RESULT_MESSAGES) - known)
    assert not extra, f"RESULT_MESSAGES 有沒人會用到的條目：{extra}"


def test_task_ids_are_unique():
    ids = [task["id"] for task in TASKS]
    assert len(ids) == len(set(ids))


@pytest.mark.parametrize("task", TASKS, ids=[t["id"] for t in TASKS])
def test_task_has_all_required_keys(task):
    missing = _REQUIRED_TASK_KEYS - set(task)
    assert not missing, f"任務 {task['id']} 缺少欄位：{sorted(missing)}"
    extra = set(task) - _REQUIRED_TASK_KEYS
    assert not extra, f"任務 {task['id']} 有沒人讀取的欄位：{sorted(extra)}"


def test_task_fields_and_tasks_are_in_sync():
    assert {task["id"] for task in TASKS} == set(TASK_FIELDS)


def test_every_task_field_has_help_text():
    fields = {field for fields in TASK_FIELDS.values() for field in fields}
    missing = fields - set(HELP_TEXTS)
    assert not missing, f"這些欄位沒有對應的 HELP_TEXTS：{sorted(missing)}"


def test_tasks_needing_image_say_so_in_their_fields():
    for task in TASKS:
        if task["needs_image"]:
            assert "image" in TASK_FIELDS[task["id"]], task["id"]
        if task["needs_sources"]:
            assert "sources" in TASK_FIELDS[task["id"]], task["id"]
