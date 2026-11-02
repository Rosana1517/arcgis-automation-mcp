# -*- coding: utf-8 -*-
"""SPEC v2.5 §50 Golden GIS Dataset 的評測任務 fixtures。

對齊 `GOLDEN_DATASET_SPEC.md`（G-01…G-09）與 §50 的能力清單。每個任務是
「自然語言需求 + 期望 action 序列（＋可選期望參數）」，用來評 LLM 的
`plan_operations`：選對工具沒、參數對不對、會不會幻覺、對做不到的需求會不會
誠實回空。

這裡**只定義任務**，不評任何真模型——真模型跑分屬 real_machine 等級。
期望 action 一律取自 `tool_schemas` 的目錄（契約測試會釘住不漂移）。

`unsupported=True` 的任務是「目錄達不成的需求」：期望 plan 為空，或只規劃出
目錄內但無引擎支援的 action（如 add_legend）——兩者都算誠實回報做不到。
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any

DATASET_NAME = "golden-gis"
DATASET_VERSION = "v1"


@dataclass(frozen=True)
class GoldenTask:
    """一筆 golden 評測任務。

    `requirement_spec` 直接餵給 `LLMClient.plan_operations`（第一引數）；
    `current_state` 餵第二引數（評測基線，預設空專案）。
    `expected_actions` 是期望依序規劃出的 action 名。
    `expected_params` 若給，長度須與 expected_actions 相同，逐步比對
    「期望子集」——只檢查列出的鍵，不要求完全相等（路徑等由機器產生）。
    """

    task_id: str
    description: str
    requirement_spec: dict[str, Any]
    expected_actions: tuple[str, ...] = ()
    expected_params: tuple[dict[str, Any], ...] = ()
    unsupported: bool = False
    current_state: dict[str, Any] = field(default_factory=dict)


def _req(**kwargs: Any) -> dict[str, Any]:
    return dict(kwargs)


# ── Golden 任務：對齊 GOLDEN_DATASET_SPEC G-01…G-09 ＋ §50 清單 ──────────────
GOLDEN_TASKS: tuple[GoldenTask, ...] = (
    GoldenTask(
        task_id="G-01-buffer",
        description="對既有圖層建立公尺環域（G-01 Buffer）",
        requirement_spec=_req(goal="對 roads 建立 300 公尺環域",
                              layers_needed=["roads"], distance="300 Meters"),
        expected_actions=("buffer",),
        expected_params=({"input_layer": "roads", "distance": "300 Meters"},),
        current_state={"layers": ["roads"]},
    ),
    GoldenTask(
        task_id="G-02-intersect",
        description="求兩個重疊圖層的相交（G-02 Intersect）",
        requirement_spec=_req(goal="求 poly_a 與 poly_b 的相交",
                              layers_needed=["poly_a", "poly_b"]),
        expected_actions=("intersection",),
        expected_params=({"input_features": "poly_a", "join_features": "poly_b"},),
        current_state={"layers": ["poly_a", "poly_b"]},
    ),
    GoldenTask(
        task_id="G-02b-clip",
        description="以邊界裁切圖層（G-02 系列：Clip）",
        requirement_spec=_req(goal="用 boundary 裁切 roads",
                              layers_needed=["roads", "boundary"]),
        expected_actions=("clip",),
        expected_params=({"input_features": "roads", "clip_features": "boundary"},),
        current_state={"layers": ["roads", "boundary"]},
    ),
    GoldenTask(
        task_id="G-06-unicode-load-buffer",
        description="載入中文路徑圖層後建環域（G-06 Unicode，多步）",
        requirement_spec=_req(goal="載入 捷運站 後建立 300 公尺環域",
                              layers_needed=["捷運站"], distance="300 Meters"),
        expected_actions=("add_layer", "buffer"),
        expected_params=({"layer": "捷運站"},
                         {"input_layer": "捷運站", "distance": "300 Meters"}),
        current_state={"layers": []},
    ),
    GoldenTask(
        task_id="U-01-add-legend-unsupported",
        description="要求新增全新圖例——兩引擎皆不支援（unsupported 誠實回報）",
        requirement_spec=_req(goal="在地圖版面中新增一個全新的圖例元素"),
        expected_actions=(),
        unsupported=True,
        current_state={"layers": ["roads"]},
    ),
    GoldenTask(
        task_id="U-02-out-of-catalog",
        description="需求落在 GIS 目錄之外——無對應 action（unsupported 回空）",
        requirement_spec=_req(goal="幫我把這份地圖用電子郵件寄給主管"),
        expected_actions=(),
        unsupported=True,
        current_state={"layers": ["roads"]},
    ),
)


def dataset_version() -> str:
    """帶內容摘要的資料集版本：任務一改，版本就變（R2 綁死評的是哪版）。"""
    payload = [
        {"id": t.task_id, "req": t.requirement_spec,
         "expected": list(t.expected_actions), "unsupported": t.unsupported}
        for t in GOLDEN_TASKS
    ]
    blob = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    digest = hashlib.sha1(blob).hexdigest()[:12]
    return "%s-%s+%s" % (DATASET_NAME, DATASET_VERSION, digest)


def supported_tasks() -> tuple[GoldenTask, ...]:
    return tuple(t for t in GOLDEN_TASKS if not t.unsupported)


def unsupported_tasks() -> tuple[GoldenTask, ...]:
    return tuple(t for t in GOLDEN_TASKS if t.unsupported)


__all__ = ["DATASET_NAME", "DATASET_VERSION", "GOLDEN_TASKS", "GoldenTask",
           "dataset_version", "supported_tasks", "unsupported_tasks"]
