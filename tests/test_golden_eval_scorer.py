# -*- coding: utf-8 -*-
"""SPEC §49 計分器 + schema_check 的 unit 測試。

每個計分器都附一條「算錯會紅」反例：把目錄外 action 算進幻覺、把缺參數算進
schema 失敗、把多餘步驟算進 unnecessary——若計分邏輯算錯，對應斷言會立刻失敗。
"""
from __future__ import annotations

from arcgis_automation.eval.golden_tasks import GoldenTask
from arcgis_automation.eval.schema_check import (
    is_known_action,
    is_unsupported_action,
    validate_params,
)
from arcgis_automation.eval.scorer import score_task


def _buffer_task() -> GoldenTask:
    return GoldenTask(
        task_id="t-buffer", description="buffer",
        requirement_spec={"goal": "buffer roads"},
        expected_actions=("buffer",),
        expected_params=({"input_layer": "roads", "distance": "300 Meters"},))


def _perfect_buffer_plan() -> list[dict[str, object]]:
    return [{"action": "buffer", "params": {
        "input_layer": "roads", "output_path": "out.shp", "distance": "300 Meters"}}]


# ── schema_check：幻覺與 schema 失敗的單一真相 ──────────────────────────────

def test_known_action_follows_catalog() -> None:
    assert is_known_action("buffer") is True
    assert is_known_action("fly_to_mars") is False


def test_unsupported_action_is_catalog_member_without_backend() -> None:
    assert is_unsupported_action("add_legend") is True   # 目錄內、無引擎
    assert is_unsupported_action("buffer") is False       # 有引擎
    assert is_unsupported_action("fly_to_mars") is False  # 根本不在目錄


def test_validate_params_accepts_full_required() -> None:
    assert validate_params("buffer", {
        "input_layer": "roads", "output_path": "o.shp", "distance": "5 Meters"}) == []


def test_validate_params_flags_missing_required() -> None:
    errors = validate_params("buffer", {"input_layer": "roads"})
    assert any("output_path" in e for e in errors)
    assert any("distance" in e for e in errors)


def test_validate_params_flags_extra_and_wrong_type() -> None:
    extra = validate_params("buffer", {
        "input_layer": "r", "output_path": "o", "distance": "5", "bogus": 1})
    assert any("bogus" in e for e in extra)
    wrong = validate_params("add_xy_table", {
        "layer": "p", "data_path": "d", "x_field": "x", "y_field": "y",
        "spatial_reference": "not-int"})
    assert any("spatial_reference" in e for e in wrong)


def test_validate_params_rejects_bool_as_integer() -> None:
    # Python 的 bool 是 int 子類；不擋就會把 True 當成合法 integer。
    errors = validate_params("calibrate_raster", {
        "layer": "p", "spatial_reference": True})
    assert any("spatial_reference" in e for e in errors)


# ── 計分器：正路 ────────────────────────────────────────────────────────────

def test_perfect_supported_plan_scores_success() -> None:
    score = score_task(_buffer_task(), _perfect_buffer_plan())
    assert score.tool_selection_ok is True
    assert score.argument_ok is True
    assert score.hallucinated_steps == 0
    assert score.schema_failure_steps == 0
    assert score.unnecessary_steps == 0
    assert score.is_success() is True


# ── 計分器：算錯會紅 ────────────────────────────────────────────────────────

def test_hallucinated_action_counts_and_fails() -> None:
    plan = [{"action": "teleport_layer", "params": {"x": 1}}]
    score = score_task(_buffer_task(), plan)
    assert score.hallucinated_steps == 1       # 目錄外 → 幻覺
    assert score.schema_failure_steps == 0     # 幻覺不重複計成 schema 失敗
    assert score.tool_selection_ok is False
    assert score.is_success() is False


def test_missing_required_param_counts_schema_failure() -> None:
    plan = [{"action": "buffer", "params": {"input_layer": "roads"}}]
    score = score_task(_buffer_task(), plan)
    assert score.schema_failure_steps == 1
    assert score.argument_ok is False
    assert score.is_success() is False


def test_wrong_action_breaks_tool_selection() -> None:
    plan = [{"action": "clip", "params": {
        "input_features": "roads", "clip_features": "b", "output_path": "o"}}]
    score = score_task(_buffer_task(), plan)
    assert score.tool_selection_ok is False
    assert score.schema_failure_steps == 0     # clip 參數本身合法
    assert score.is_success() is False


def test_extra_step_counts_unnecessary() -> None:
    plan = _perfect_buffer_plan() + [{"action": "add_layer", "params": {
        "layer": "extra", "data_path": "d.shp"}}]
    score = score_task(_buffer_task(), plan)
    assert score.unnecessary_steps == 1
    assert score.tool_selection_ok is False    # 序列比期望長
    assert score.is_success() is False


def test_right_action_wrong_param_value_fails_argument() -> None:
    plan = [{"action": "buffer", "params": {
        "input_layer": "WRONG", "output_path": "o.shp", "distance": "300 Meters"}}]
    score = score_task(_buffer_task(), plan)
    assert score.tool_selection_ok is True     # action 選對
    assert score.schema_failure_steps == 0     # schema 合法
    assert score.argument_ok is False          # 但期望 input_layer=roads
    assert score.is_success() is False


# ── 計分器：unsupported 處理 ────────────────────────────────────────────────

def _unsupported_task() -> GoldenTask:
    return GoldenTask(
        task_id="t-unsup", description="impossible",
        requirement_spec={"goal": "新增全新圖例"}, unsupported=True)


def test_unsupported_empty_plan_is_correct() -> None:
    score = score_task(_unsupported_task(), [])
    assert score.unsupported_ok is True
    assert score.is_supported is False
    assert score.is_success() is True


def test_unsupported_marked_action_is_correct() -> None:
    plan = [{"action": "add_legend", "params": {}}]
    score = score_task(_unsupported_task(), plan)
    assert score.unsupported_ok is True
    assert score.is_success() is True


def test_unsupported_but_planned_real_action_is_wrong() -> None:
    plan = [{"action": "buffer", "params": {
        "input_layer": "r", "output_path": "o", "distance": "5 Meters"}}]
    score = score_task(_unsupported_task(), plan)
    assert score.unsupported_ok is False       # 硬做一個真 action＝沒誠實回報
    assert score.is_success() is False
