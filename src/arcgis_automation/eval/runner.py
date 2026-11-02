# -*- coding: utf-8 -*-
"""SPEC v2.5 §49 AI Evaluation 跑分管線：把一個 `LLMClient` 跑過 golden 任務，
每 case repeated runs，聚合成 §49 要記錄的指標，並把結果回寫 §40 的
`ProviderModelProfile`（帶 eval_dataset_version，落實 R2 三件套）。

**證據等級**：本管線本身是 unit 等級——它只忠實計分「你餵進來的 client 回了什麼」。
餵 fake client ＝證明計分邏輯正確，**不等於**驗證任何真模型的能力；真模型跑分
（Ollama／雲端）屬 real_machine 等級，須由 `realmachine_` 前綴腳本驅動。
"""
from __future__ import annotations

import math
import time
from dataclasses import asdict, dataclass, field
from typing import Any

from arcgis_automation.eval.golden_tasks import GOLDEN_TASKS, GoldenTask, dataset_version
from arcgis_automation.eval.scorer import TaskScore, score_task
from arcgis_automation.llm_client import LLMClient
from arcgis_automation.provider_profile import (
    ProviderModelProfile,
    ProviderProfileStore,
    compute_digest,
)


def _percentile(samples: list[float], fraction: float) -> float:
    """最近秩 percentile（無第三方依賴）。空樣本回 0。"""
    if not samples:
        return 0.0
    ordered = sorted(samples)
    rank = max(1, math.ceil(fraction * len(ordered)))
    return ordered[min(rank, len(ordered)) - 1]


def _ratio(numerator: int, denominator: int) -> float:
    return numerator / denominator if denominator else 0.0


@dataclass(frozen=True)
class EvalReport:
    """§49 的一份聚合報告。比率皆以執行次數／步數為分母，分母為 0 時回 0。"""

    provider: str
    model: str
    model_version: str
    prompt_version: str
    policy_version: str
    dataset_version: str
    n_tasks: int
    runs_per_task: int
    executions: int
    success_rate: float
    tool_selection_accuracy: float
    argument_accuracy: float
    hallucinated_tool_rate: float
    schema_failure_rate: float
    unnecessary_tool_rate: float
    unsupported_request_correctness: float
    latency_p50_ms: float
    latency_p95_ms: float
    task_ids: tuple[str, ...] = field(default_factory=tuple)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["task_ids"] = list(self.task_ids)
        return data


def _aggregate(scores: list[TaskScore], latencies_ms: list[float],
               meta: dict[str, str], tasks: tuple[GoldenTask, ...],
               runs: int) -> EvalReport:
    total_steps = sum(s.total_steps for s in scores)
    hallucinated = sum(s.hallucinated_steps for s in scores)
    schema_failures = sum(s.schema_failure_steps for s in scores)
    unnecessary = sum(s.unnecessary_steps for s in scores)
    known_steps = total_steps - hallucinated

    supported = [s for s in scores if s.is_supported]
    unsupported = [s for s in scores if not s.is_supported]
    successes = sum(1 for s in scores if s.is_success())

    return EvalReport(
        provider=meta["provider"], model=meta["model"],
        model_version=meta["model_version"], prompt_version=meta["prompt_version"],
        policy_version=meta["policy_version"], dataset_version=meta["dataset_version"],
        n_tasks=len(tasks), runs_per_task=runs, executions=len(scores),
        success_rate=_ratio(successes, len(scores)),
        tool_selection_accuracy=_ratio(
            sum(1 for s in supported if s.tool_selection_ok), len(supported)),
        argument_accuracy=_ratio(
            sum(1 for s in supported if s.argument_ok), len(supported)),
        hallucinated_tool_rate=_ratio(hallucinated, total_steps),
        schema_failure_rate=_ratio(schema_failures, known_steps),
        unnecessary_tool_rate=_ratio(unnecessary, total_steps),
        unsupported_request_correctness=_ratio(
            sum(1 for s in unsupported if s.unsupported_ok), len(unsupported)),
        latency_p50_ms=_percentile(latencies_ms, 0.50),
        latency_p95_ms=_percentile(latencies_ms, 0.95),
        task_ids=tuple(t.task_id for t in tasks),
    )


def run_eval(client: LLMClient, *, provider: str, model: str,
             tasks: tuple[GoldenTask, ...] = GOLDEN_TASKS, runs: int = 1,
             model_version: str = "", prompt_version: str = "",
             policy_version: str = "") -> EvalReport:
    """跑 client 過每個任務 `runs` 次，聚合成 §49 報告。

    `plan_operations` 丟例外時該次視為空 plan（schema 失敗／選錯會如實反映），
    不讓單一 case 的崩潰吞掉整輪——§49 要的是分佈，不是第一個錯就停。
    """
    runs = max(1, runs)
    scores: list[TaskScore] = []
    latencies_ms: list[float] = []
    for task in tasks:
        for _ in range(runs):
            start = time.perf_counter()
            try:
                plan = client.plan_operations(task.requirement_spec, task.current_state)
            except Exception:  # noqa: BLE001 - 崩潰即空 plan，見 docstring
                plan = []
            latencies_ms.append((time.perf_counter() - start) * 1000.0)
            scores.append(score_task(task, plan if isinstance(plan, list) else []))
    meta = {"provider": provider, "model": model, "model_version": model_version,
            "prompt_version": prompt_version, "policy_version": policy_version,
            "dataset_version": dataset_version()}
    return _aggregate(scores, latencies_ms, meta, tasks, runs)


def record_to_profile(store: ProviderProfileStore, report: EvalReport, *,
                      base_profile: ProviderModelProfile | None = None
                      ) -> ProviderModelProfile:
    """把報告回寫成 §40 已驗證 profile：蓋上 eval_dataset_version ＋ digest ＋ 時間。

    digest 綁住「評的是哪一版模型」（model + model_version）；eval_dataset_version
    綁住「用哪版資料集評的」。這是 R2 三件套在 profile 層的落地，不是能力宣稱——
    能力三態仍須各自的驗證來源決定。
    """
    profile = base_profile or ProviderModelProfile(
        provider=report.provider, model=report.model)
    digest = compute_digest(report.model, report.model_version)
    return store.record_verification(
        profile, eval_dataset_version=report.dataset_version, model_digest=digest)


__all__ = ["EvalReport", "record_to_profile", "run_eval"]
