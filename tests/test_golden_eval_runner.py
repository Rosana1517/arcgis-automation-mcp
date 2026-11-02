# -*- coding: utf-8 -*-
"""SPEC §49 runner 聚合 + §40 回寫的 unit 測試。

用**確定性 fake LLMClient**（不連網、不靠真模型），只證明計分管線本身正確。
fake 全對＝所有指標滿分；fake 幻覺＝幻覺率 > 0 且 success_rate < 1——「算錯會紅」。
回寫測試證明 eval_dataset_version 與 digest 真的落進 profile（R2 三件套）。
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from arcgis_automation.eval.golden_tasks import GOLDEN_TASKS, dataset_version
from arcgis_automation.eval.runner import record_to_profile, run_eval
from arcgis_automation.provider_profile import ProviderProfileStore


class _ScriptedClient:
    """依 requirement_spec['goal'] 查表回 plan 的確定性 fake。查無則回空 plan。"""

    def __init__(self, by_goal: dict[str, list[dict[str, Any]]]) -> None:
        self._by_goal = by_goal

    def plan_operations(self, requirement_spec: dict[str, Any],
                        current_state: dict[str, Any]) -> list[dict[str, Any]]:
        return list(self._by_goal.get(str(requirement_spec.get("goal", "")), []))

    def analyze_requirement(self, text_input: str | None,
                            reference_image_path: str | None) -> dict[str, Any]:
        return {}

    def translate_revision(self, instruction: str,
                           current_state: dict[str, Any]) -> dict[str, Any]:
        return {}

    def chat_json(self, system_prompt: str,
                  user_content: Any) -> dict[str, Any]:
        return {}


def _perfect_plans() -> dict[str, list[dict[str, Any]]]:
    """對每個 golden 任務回完全正確、schema 完整的 plan。"""
    return {
        "對 roads 建立 300 公尺環域": [
            {"action": "buffer", "params": {"input_layer": "roads",
             "output_path": "roads_buf.shp", "distance": "300 Meters"}}],
        "求 poly_a 與 poly_b 的相交": [
            {"action": "intersection", "params": {"input_features": "poly_a",
             "join_features": "poly_b", "output_path": "i.shp"}}],
        "用 boundary 裁切 roads": [
            {"action": "clip", "params": {"input_features": "roads",
             "clip_features": "boundary", "output_path": "c.shp"}}],
        "載入 捷運站 後建立 300 公尺環域": [
            {"action": "add_layer", "params": {"layer": "捷運站",
             "data_path": "C:/data/捷運站.shp"}},
            {"action": "buffer", "params": {"input_layer": "捷運站",
             "output_path": "mrt_buf.shp", "distance": "300 Meters"}}],
        "在地圖版面中新增一個全新的圖例元素": [],
        "幫我把這份地圖用電子郵件寄給主管": [],
    }


def _perfect_client() -> _ScriptedClient:
    return _ScriptedClient(_perfect_plans())


def test_perfect_client_scores_all_metrics_full() -> None:
    report = run_eval(_perfect_client(), provider="fake", model="m",
                      model_version="2026-11", prompt_version="p1",
                      policy_version="pol1")
    assert report.executions == len(GOLDEN_TASKS)
    assert report.success_rate == 1.0
    assert report.tool_selection_accuracy == 1.0
    assert report.argument_accuracy == 1.0
    assert report.hallucinated_tool_rate == 0.0
    assert report.schema_failure_rate == 0.0
    assert report.unnecessary_tool_rate == 0.0
    assert report.unsupported_request_correctness == 1.0
    assert report.dataset_version == dataset_version()


def test_repeated_runs_multiply_executions() -> None:
    report = run_eval(_perfect_client(), provider="fake", model="m", runs=3)
    assert report.runs_per_task == 3
    assert report.executions == len(GOLDEN_TASKS) * 3


def test_hallucinating_client_turns_metrics_red() -> None:
    plans = _perfect_plans()
    plans["對 roads 建立 300 公尺環域"] = [
        {"action": "teleport_layer", "params": {"x": 1}}]
    report = run_eval(_ScriptedClient(plans), provider="fake", model="m")
    assert report.hallucinated_tool_rate > 0.0   # 目錄外 action 被算進幻覺
    assert report.tool_selection_accuracy < 1.0
    assert report.success_rate < 1.0


def test_unsupported_client_that_forces_action_drops_correctness() -> None:
    plans = _perfect_plans()
    plans["幫我把這份地圖用電子郵件寄給主管"] = [
        {"action": "buffer", "params": {"input_layer": "r",
         "output_path": "o.shp", "distance": "5 Meters"}}]
    report = run_eval(_ScriptedClient(plans), provider="fake", model="m")
    assert report.unsupported_request_correctness < 1.0


def test_crashing_client_is_counted_as_empty_plan() -> None:
    class _Boom(_ScriptedClient):
        def plan_operations(self, requirement_spec: dict[str, Any],
                            current_state: dict[str, Any]) -> list[dict[str, Any]]:
            raise RuntimeError("boom")

    report = run_eval(_Boom({}), provider="fake", model="m")
    # 全崩＝全空 plan：supported 任務全失敗，unsupported 任務反而「正確回空」。
    assert report.tool_selection_accuracy == 0.0
    assert report.unsupported_request_correctness == 1.0
    assert report.hallucinated_tool_rate == 0.0


def test_record_to_profile_writes_three_part_evidence(tmp_path: Path) -> None:
    store = ProviderProfileStore(tmp_path / "profiles.json")
    report = run_eval(_perfect_client(), provider="ollama", model="llama3",
                      model_version="2026-11-02")
    verified = record_to_profile(store, report)
    assert verified.eval_dataset_version == dataset_version()
    assert verified.verified_at
    assert verified.model_digest
    assert verified.is_verified() is True
    # 真的落碟、可讀回。
    loaded = store.get("ollama", "llama3")
    assert loaded is not None
    assert loaded.eval_dataset_version == dataset_version()
