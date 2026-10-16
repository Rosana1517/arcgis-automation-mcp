# -*- coding: utf-8 -*-
"""arcmap_mcp_server 測試的共用夾具。

KF-023（2026-10-15）後 MCP tool 入口會做工作區路徑邊界檢查，而
ARCGIS_WORKSPACE_ROOT 未設定時政策是預設拒絕（fail closed）。根目錄的
tests/conftest.py 有同樣的 fixture，但 pytest 的 conftest 只作用於自己
所在目錄樹——這裡補一份，讓 arcmap_mcp_server/tests 下的測試也在
basetemp 政策根內執行（tmp_path 一律位於 basetemp 之下）。
"""
from __future__ import annotations

import os

import pytest


@pytest.fixture(autouse=True, scope="session")
def _workspace_root_env(tmp_path_factory):
    os.environ["ARCGIS_WORKSPACE_ROOT"] = str(tmp_path_factory.getbasetemp())
    yield
    os.environ.pop("ARCGIS_WORKSPACE_ROOT", None)
