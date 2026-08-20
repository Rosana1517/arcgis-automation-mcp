"""spec: arcgis-automation-v1-spec.md Child Issue #2."""
from __future__ import annotations

from unittest import mock

import pytest

from arcgis_automation import engine_router
from arcgis_automation.engine_router import AdapterNotFoundError
from arcgis_automation.jobs_store import ADAPTER_ARCPY_LEGACY, ADAPTER_ARCPY_PRO


def test_detects_pro_when_arcpy_mp_available_and_licensed():
    fake_arcpy = mock.Mock()
    fake_arcpy.mp = mock.Mock()
    fake_arcpy.ProductInfo.return_value = "ArcInfo"

    with mock.patch.object(engine_router, "_import_arcpy", return_value=fake_arcpy):
        assert engine_router.detect_adapter() == ADAPTER_ARCPY_PRO


def test_detects_legacy_when_only_arcpy_mapping_available():
    fake_arcpy = mock.Mock(spec=["mapping", "ProductInfo"])
    fake_arcpy.ProductInfo.return_value = "ArcInfo"

    with mock.patch.object(engine_router, "_import_arcpy", return_value=fake_arcpy):
        assert engine_router.detect_adapter() == ADAPTER_ARCPY_LEGACY


def test_raises_when_arcpy_not_installed():
    with mock.patch.object(engine_router, "_import_arcpy", return_value=None):
        with pytest.raises(AdapterNotFoundError):
            engine_router.detect_adapter()


def test_raises_when_arcpy_present_but_not_licensed():
    """授權過期的機器要被當成不可用，不能誤判為可用（spec AC #4）。"""
    fake_arcpy = mock.Mock()
    fake_arcpy.mp = mock.Mock()
    fake_arcpy.ProductInfo.return_value = "NotLicensed"

    with mock.patch.object(engine_router, "_import_arcpy", return_value=fake_arcpy):
        with pytest.raises(AdapterNotFoundError):
            engine_router.detect_adapter()
