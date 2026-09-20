# -*- coding: utf-8 -*-
"""SPEC 11 — errors.py 錯誤類別層次的單元測試。"""
from __future__ import annotations

import pytest

from arcgis_automation.errors import (
    AdapterError,
    ArcGISAutomationError,
    GeoprocessingError,
    LicensingError,
    LLMPlanningError,
    ProjectNotFoundError,
)


_ERROR_CLASSES = [
    ProjectNotFoundError,
    LicensingError,
    GeoprocessingError,
    LLMPlanningError,
    AdapterError,
]


@pytest.mark.parametrize("cls", _ERROR_CLASSES)
def test_subclass_of_arcgis_automation_error(cls: type[Exception]) -> None:
    assert issubclass(cls, ArcGISAutomationError)
    assert issubclass(cls, Exception)


@pytest.mark.parametrize("cls", _ERROR_CLASSES)
def test_instantiate_with_message(cls: type[Exception]) -> None:
    msg = f"custom {cls.__name__} message"
    exc = cls(msg)
    assert str(exc) == msg
    assert exc.message_key == cls.__name__


@pytest.mark.parametrize("cls", _ERROR_CLASSES)
def test_instantiate_without_message(cls: type[Exception]) -> None:
    exc = cls()
    assert str(exc) == ""
    assert exc.message_key == cls.__name__


@pytest.mark.parametrize("cls", _ERROR_CLASSES)
def test_user_hint_not_empty(cls: type[Exception]) -> None:
    exc = cls("test")
    assert exc.user_hint  # non-empty string
    assert isinstance(exc.user_hint, str)
