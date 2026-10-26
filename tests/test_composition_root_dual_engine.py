"""雙棲 Phase 3：build_mcp_tools 多引擎登記（從 test_composition_root 拆出維持 300 行）。"""
from __future__ import annotations

from unittest import mock

import pytest

from arcgis_automation import composition_root
from arcgis_automation.adapters.qgis_adapter import QgisAdapter
from arcgis_automation.engine_router import AdapterNotFoundError, DetectedEnvironment
from arcgis_automation.jobs_store import (
    ADAPTER_ARCPY_PRO,
    ADAPTER_QGIS,
    JobsStore,
)


def test_qgis_registered_alongside_arcpy_when_detected(tmp_path):
    """偵測到 QGIS 時，adapters 同時登記 arcpy 與 QgisAdapter。"""
    fake_env = DetectedEnvironment(adapter_used=ADAPTER_ARCPY_PRO, python_exe="C:\\fake\\pro.exe")
    with mock.patch("arcgis_automation.composition_root.ArcPyProAdapter", return_value=mock.Mock()):
        tools = composition_root.build_mcp_tools(
            store=JobsStore(tmp_path / "jobs.db"),
            preview_dir=tmp_path / "previews",
            detect_environment=lambda: fake_env,
            detect_qgis=lambda: "C:\\QGIS",
        )
    assert ADAPTER_ARCPY_PRO in tools._adapters
    assert isinstance(tools._adapters[ADAPTER_QGIS], QgisAdapter)


def test_qgis_only_machine_builds_qgis_adapter(tmp_path):
    """無 ArcGIS 但有 QGIS：不再整個失敗，只登記 QgisAdapter。"""
    def _no_arcgis():
        raise AdapterNotFoundError("none")

    tools = composition_root.build_mcp_tools(
        store=JobsStore(tmp_path / "jobs.db"),
        preview_dir=tmp_path / "previews",
        detect_environment=_no_arcgis,
        detect_qgis=lambda: "C:\\QGIS",
    )
    assert list(tools._adapters) == [ADAPTER_QGIS]


def test_no_engine_at_all_raises(tmp_path):
    """ArcGIS 與 QGIS 皆偵測不到 → fail-closed 拋 AdapterNotFoundError。"""
    def _no_arcgis():
        raise AdapterNotFoundError("none")

    with pytest.raises(AdapterNotFoundError):
        composition_root.build_mcp_tools(
            store=JobsStore(tmp_path / "jobs.db"),
            preview_dir=tmp_path / "previews",
            detect_environment=_no_arcgis,
            detect_qgis=lambda: None,
        )
