# -*- coding: utf-8 -*-
"""MCP 腳本路徑的 add_layer 來源守衛測試。

`_ADD_LYR_SOURCE_HELPERS` 是「嵌進 Py2.7 子行程執行的程式碼字串」，不是一般
函式，所以只能 exec 出來測。這裡守兩件真機 2026-10-20 證實的事：

  1) .accdb 在 ArcGIS Desktop 10.4.1 不存在（CreatePersonalGDB 傳 .accdb 會
     靜默產出 .mdb），任何 .accdb 路徑都解析不到資料集。
  2) 地理資料庫根目錄不是圖層，Layer() 對它必拋 invalid data source。

這兩條在適配器端（arcpy_legacy_data_sources.py）與 MCP 端各有一份實作，
必須同步——否則會出現「GUI 擋得住、MCP 擋不住」的落差。
"""
from __future__ import annotations

import os

import pytest

from arcmap_mcp_server.script_helpers import _ADD_LYR_SOURCE_HELPERS


def _load_helper():
    """把內嵌程式碼 exec 出來，模擬它在子行程裡的執行環境（需要 os）。"""
    namespace: dict = {"os": os}
    exec(_ADD_LYR_SOURCE_HELPERS, namespace)  # noqa: S102 -- 測的就是這段生成碼
    return namespace["_resolve_add_layer_source"]


resolve = _load_helper()


def test_accdb_root_is_rejected():
    with pytest.raises(IOError, match=r"does not support \.accdb"):
        resolve(None, r"C:\data\roads.accdb")


def test_accdb_fc_path_is_rejected_even_when_missing():
    """不存在的 .accdb\\fc 也要回「不支援」，不能變成一句看不懂的 Layer 錯誤。"""
    with pytest.raises(IOError, match=r"does not support \.accdb"):
        resolve(None, r"C:\data\roads.accdb\towns")


def test_accdb_forward_slash_path_is_rejected():
    with pytest.raises(IOError, match=r"does not support \.accdb"):
        resolve(None, "C:/data/roads.accdb/towns")


def test_mdb_root_is_rejected(tmp_path):
    mdb = tmp_path / "roads.mdb"
    mdb.write_bytes(b"fake")
    with pytest.raises(IOError, match="geodatabase root"):
        resolve(None, str(mdb))


def test_gdb_root_is_rejected(tmp_path):
    gdb = tmp_path / "roads.gdb"
    gdb.mkdir()
    with pytest.raises(IOError, match="geodatabase root"):
        resolve(None, str(gdb))


def test_gdb_feature_class_still_passes_through():
    """庫內要素類在磁碟上不存在，不能被誤判成根目錄。"""
    assert resolve(None, r"C:\data\roads.gdb\roads") == r"C:\data\roads.gdb\roads"


def test_mdb_feature_class_still_passes_through():
    assert resolve(None, r"C:\data\roads.mdb\pts") == r"C:\data\roads.mdb\pts"


def test_shp_still_passes_through(tmp_path):
    shp = tmp_path / "roads.shp"
    shp.write_bytes(b"fake")
    assert resolve(None, str(shp)) == str(shp)


def test_empty_path_is_returned_as_is():
    assert resolve(None, "") == ""
