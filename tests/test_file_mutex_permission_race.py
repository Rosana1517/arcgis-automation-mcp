# -*- coding: utf-8 -*-
"""D-041：`file_mutex.try_create` 的 Windows `O_EXCL` 競爭護欄。

背景：兩個行程同時 `O_EXCL` 建同一把鎖時，Windows 後到者除了
`FileExistsError` 還可能拿到 `PermissionError`（WinError 5／sharing
violation）。舊版只 catch `FileExistsError`，例外會冒泡讓子行程 crash——
`_acquire_cross_process` 與 `workspace_lock` 的 while 都只處理「回 False」。
CI run `42223102575` 的 `test_same_runtime_serialized_cross_process` 曾出現
`1 failed / 1557 passed`，本機連跑 8 次全綠，屬典型平台競爭（R5／R7：能修就修，
不登 flaky）。

⚠️ 覆蓋邊界：這批用 mock 模擬 `os.open` 的例外，**不重現真實 Windows
sharing violation**，不證明真機雙行程下不會再有其他 `OSError`；也不證明
目錄權限不足時會給出正確訊息（見 `try_create` docstring 的語意限制）。
紅綠負向驗證與 R2 三件套見 `DECISIONS.md` D-041 附錄。
"""
from __future__ import annotations

import json
import os
from unittest import mock

import pytest

import arcgis_automation.file_mutex as file_mutex
from arcgis_automation.errors import WorkspaceBusyError
from arcgis_automation.workspace_lock import workspace_lock


def test_permission_error_from_os_open_is_treated_as_lost_race(tmp_path):
    """Windows sharing violation 必須回 False，不得冒泡（本 bug 的核心）。"""
    path = tmp_path / "lane.lock"
    with mock.patch.object(file_mutex.os, "open",
                           side_effect=PermissionError(13, "Access denied")):
        assert file_mutex.try_create(path, {"pid": os.getpid()}) is False
    assert not path.exists()


def test_file_exists_error_still_returns_false(tmp_path):
    """修法不能破壞既有的 FileExistsError 語意。"""
    path = tmp_path / "lane.lock"
    path.write_text("{}", encoding="utf-8")
    assert file_mutex.try_create(path, {"pid": os.getpid()}) is False


def test_successful_create_still_writes_payload(tmp_path):
    """沒有競爭時仍要真的建檔並寫入 payload。"""
    path = tmp_path / "lane.lock"
    payload = {"pid": os.getpid(), "purpose": "D-041"}
    assert file_mutex.try_create(path, payload) is True
    assert json.loads(path.read_text(encoding="utf-8")) == payload


def test_other_oserror_still_propagates(tmp_path):
    """不能為了修競爭把所有 OSError 都吞掉（父目錄不存在要如實拋出）。"""
    path = tmp_path / "lane.lock"
    with mock.patch.object(file_mutex.os, "open",
                           side_effect=FileNotFoundError(2, "No such directory")):
        with pytest.raises(FileNotFoundError):
            file_mutex.try_create(path, {"pid": os.getpid()})


def test_workspace_lock_reports_busy_when_create_always_loses(tmp_path, monkeypatch):
    """回 False 不會讓上層無限轉：timeout=0 必須立刻報 WorkspaceBusyError。

    這條把「把 PermissionError 改成回 False」的安全性釘住——上層已有 deadline，
    不會因為多了一種 False 來源就掛死。鎖目錄導向 tmp_path，不污染
    %LOCALAPPDATA%。
    """
    monkeypatch.setenv("ARCGIS_LOCK_DIR", str(tmp_path / "locks"))
    with mock.patch.object(file_mutex, "try_create", return_value=False):
        with pytest.raises(WorkspaceBusyError):
            with workspace_lock(str(tmp_path / "project.mxd"), timeout=0.0):
                pass
