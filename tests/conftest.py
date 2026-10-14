# -*- coding: utf-8 -*-
"""測試全域夾具（pytest 會自動載入，不需要在各測試檔案匯入）。"""
from __future__ import annotations

import os

import pytest


@pytest.fixture(autouse=True)
def _blank_mxd_seed(tmp_path_factory, monkeypatch):
    """讓 ensure_legacy_mxd_path() 在測試中有種子檔案可用。

    2026-09-03 起 ensure_legacy_mxd_path 不再呼叫 arcpy.mapping.MapDocument("NEW")
    （真機上不合法，見 arcpy_adapter_utils.py 的 MissingSeedProjectError 說明），
    改成真的用 shutil.copy2 複製一份種子 .mxd。這是真實檔案系統操作，不像
    mock 掉的 arcpy 呼叫那樣可以憑空成功——大量測試用的 project_path
    （例如 "C:\\proj\\a.mxd"）本來就不存在，需要一份真的種子檔案可複製，
    否則會直接撞上 MissingSeedProjectError。

    這裡不需要一份「真的」.mxd（內容不重要，測試裡 arcpy 都是 mock，不會真的
    解析檔案內容），只要 shutil.copy2 找得到來源檔案即可。autouse=True 讓
    所有測試都自動套用，不必逐一在測試檔案裡處理。
    """
    seed_dir = tmp_path_factory.mktemp("blank_mxd_seed")
    seed_path = seed_dir / "blank_seed.mxd"
    seed_path.write_bytes(b"")
    monkeypatch.setenv("ARCGIS_BLANK_MXD_SEED", str(seed_path))


@pytest.fixture(autouse=True, scope="session")
def _workspace_root_env(tmp_path_factory):
    """KF-015/SA-01：為整個 session 設定工作區路徑邊界政策根。

    ARCGIS_WORKSPACE_ROOT 未設定時預設拒絕（fail closed），沒有這個 fixture
    整個 suite 會被預設拒絕全擋。pytest 的 tmp_path 一律位於 basetemp 之下，
    因此所有以 tmp_path 為基礎的測試路徑都在政策根內。
    """
    os.environ["ARCGIS_WORKSPACE_ROOT"] = str(tmp_path_factory.getbasetemp())
    yield
    os.environ.pop("ARCGIS_WORKSPACE_ROOT", None)
