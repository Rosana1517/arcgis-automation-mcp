"""spec: arcgis-automation-v1-spec.md Child Issue #6.

analyze_requirement/translate_revision 的實際準確度（5 份範例圖 + 3 個續改指令的人工驗收）
不是這裡的範圍——沒有真的接 LLM API，這裡只驗證協調邏輯：輸入驗證、跟 #1/#2/#3 的整合。
"""
from __future__ import annotations

from typing import Any
from unittest import mock

import pytest

from arcgis_automation.engine_router import DetectedEnvironment
from arcgis_automation.engine_selection import select_engine
from arcgis_automation.jobs_store import (
    ADAPTER_ARCPY_LEGACY,
    ADAPTER_ARCPY_PRO,
    ADAPTER_QGIS,
    JobsStore,
)
from arcgis_automation.mcp_tools import MCPTools
from arcgis_automation.requirement_intake import RequirementIntake


class FakeLLMClient:
    def __init__(self) -> None:
        self.translate_calls: list[tuple[str, dict[str, Any]]] = []
        self.plan_calls: list[tuple[dict[str, Any], dict[str, Any]]] = []

    def analyze_requirement(
        self, text_input: str | None, reference_image_path: str | None
    ) -> dict[str, Any]:
        return {"layers_needed": ["roads"], "scale": "1:5000"}

    def translate_revision(self, instruction: str, current_state: dict[str, Any]) -> dict[str, Any]:
        self.translate_calls.append((instruction, current_state))
        return {"action": "set_symbology", "layer": "roads", "params": {}}

    def plan_operations(
        self, requirement_spec: dict[str, Any], current_state: dict[str, Any]
    ) -> list[dict[str, Any]]:
        self.plan_calls.append((requirement_spec, current_state))
        return [{"action": "export_layout", "output_path": "out.pdf"}]


class FakeAdapter:
    def read_state(self, project_path: str) -> dict[str, Any]:
        return {"layers": ["roads"], "disk_available_layers": []}

    def propose_change(self, project_path, change_spec, preview_path):  # pragma: no cover
        return {"diff_summary": ""}

    def confirm_commit(self, project_path, change_spec):  # pragma: no cover
        return {"success": True}


@pytest.fixture()
def intake(tmp_path):
    store = JobsStore(tmp_path / "jobs.db")
    mcp_tools = MCPTools(
        store=store,
        adapters={ADAPTER_ARCPY_PRO: FakeAdapter()},
        preview_dir=tmp_path / "previews",
    )
    llm = FakeLLMClient()
    detect_adapter = mock.Mock(return_value=ADAPTER_ARCPY_PRO)
    return RequirementIntake(store, llm, mcp_tools, detect_adapter=detect_adapter), store, llm


def test_analyze_requirement_with_text_only_returns_structured_spec(intake):
    ri, _, _ = intake
    spec = ri.analyze_requirement(text_input="畫一張市區道路圖")

    assert spec["layers_needed"] == ["roads"]
    assert spec["scale"] == "1:5000"
    assert spec["source"] == {"text": "畫一張市區道路圖", "image": None}


def test_analyze_requirement_with_no_input_raises():
    ri = RequirementIntake(mock.Mock(), mock.Mock(), mock.Mock(), detect_adapter=mock.Mock())
    with pytest.raises(ValueError):
        ri.analyze_requirement()


def test_start_new_job_uses_detected_adapter_not_manual_input(intake):
    ri, store, _ = intake
    job_id = ri.start_new_job({"layers_needed": ["roads"]}, "C:\\proj\\a.aprx")

    job = store.get_job(job_id)
    assert job is not None
    assert job["adapter_used"] == ADAPTER_ARCPY_PRO


def _dual_selector():
    """以注入替身的 select_engine：arcpy 偵測回 legacy、QGIS 視為已安裝。"""
    return lambda project_path: select_engine(
        project_path,
        detect_environment=lambda: DetectedEnvironment(ADAPTER_ARCPY_LEGACY, "C:\\py.exe"),
        detect_qgis_fn=lambda: "C:\\QGIS",
    )


def test_start_new_job_routes_qgis_project_to_qgis_engine(tmp_path):
    store = JobsStore(tmp_path / "jobs.db")
    mcp_tools = MCPTools(store=store, adapters={ADAPTER_QGIS: FakeAdapter()},
                         preview_dir=tmp_path / "previews")
    ri = RequirementIntake(store, FakeLLMClient(), mcp_tools, detect_adapter=_dual_selector())
    job_id = ri.start_new_job({}, str(tmp_path / "proj.qgs"))
    assert store.get_job(job_id)["adapter_used"] == ADAPTER_QGIS


def test_start_new_job_routes_mxd_project_to_arcpy_engine(tmp_path):
    store = JobsStore(tmp_path / "jobs.db")
    mcp_tools = MCPTools(store=store, adapters={ADAPTER_ARCPY_LEGACY: FakeAdapter()},
                         preview_dir=tmp_path / "previews")
    ri = RequirementIntake(store, FakeLLMClient(), mcp_tools, detect_adapter=_dual_selector())
    job_id = ri.start_new_job({}, str(tmp_path / "map.mxd"))
    assert store.get_job(job_id)["adapter_used"] == ADAPTER_ARCPY_LEGACY


def test_translate_revision_reads_state_then_asks_llm(intake):
    ri, store, llm = intake
    job_id = store.create_job("C:\\proj\\a.aprx", ADAPTER_ARCPY_PRO, {})

    change_spec = ri.translate_revision(job_id, "把道路圖層改成紅色")

    assert change_spec == {"action": "set_symbology", "layer": "roads", "params": {}}
    assert llm.translate_calls == [("把道路圖層改成紅色", {"layers": ["roads"], "disk_available_layers": []})]


def test_plan_operations_reads_state_then_asks_llm(intake):
    ri, store, llm = intake
    job_id = store.create_job("C:\\proj\\a.aprx", ADAPTER_ARCPY_PRO, {})
    requirement_spec = {"layers_needed": ["roads"], "scale": "1:5000"}

    operations = ri.plan_operations(job_id, requirement_spec)

    assert operations == [{"action": "export_layout", "output_path": "out.pdf"}]
    assert llm.plan_calls == [(requirement_spec, {"layers": ["roads"], "disk_available_layers": []})]
