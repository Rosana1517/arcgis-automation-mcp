# -*- coding: utf-8 -*-
"""驗證 CommitWriteError 透過 bridge 時被正確分類為 ProjectNotFoundError。"""
from __future__ import annotations

import json
from unittest import mock

import pytest

from arcgis_automation.adapters.arcpy_legacy_bridge_adapter import ArcMapLegacyBridgeAdapter, ProjectNotFoundError


def test_commit_write_error_classified_as_project_not_found() -> None:
    """worker 回傳 error_type=CommitWriteError 時，bridge 應轉成 ProjectNotFoundError
    （SEV4），不被 BridgeError（SEV3）吞掉。"""
    import subprocess as _subprocess

    error_response = json.dumps({
        "ok": False,
        "error_type": "CommitWriteError",
        "error_message": "寫入最終檔案失敗",
        "traceback": "...",
    }).encode("utf-8")

    def _fake_completed(stdout: bytes, stderr: bytes = b"") -> _subprocess.CompletedProcess:
        return _subprocess.CompletedProcess(args=["fake"], returncode=0, stdout=stdout, stderr=stderr)

    with mock.patch(
        "arcgis_automation.adapters.arcpy_legacy_bridge_adapter.subprocess.run",
        return_value=_fake_completed(error_response),
    ):
        adapter = ArcMapLegacyBridgeAdapter(python27_exe="C:\\fake\\python.exe")
        with pytest.raises(ProjectNotFoundError) as exc_info:
            adapter.confirm_commit("C:\\proj\\a.mxd", {"action": "add_layer"})
    exc = exc_info.value
    assert isinstance(exc, ProjectNotFoundError)
    assert exc.severity == "SEV4"
    assert "檔案" in exc.user_hint or "路徑" in exc.user_hint
