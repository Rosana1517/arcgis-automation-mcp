# -*- coding: utf-8 -*-
"""output_commit 的工作區邊界測試（SA-01 / KF-015 / D-018）。

session fixture 會把 ARCGIS_WORKSPACE_ROOT 指到 pytest basetemp，因此以
tmp_path 為基礎的既有測試都在政策根內；這裡補上越界拒絕、root 未設定預設
拒絕、注入 root、以及「被拒絕的路徑不得建出任何目錄」。
"""
from __future__ import annotations

import pytest

from arcgis_automation.output_commit import FileCommitStrategy, OutputCommitError
from arcgis_automation.workspace_paths import WorkspaceBoundaryError


def test_file_commit_promotes_valid_temporary_output_without_overwrite(tmp_path):
    temporary, output = tmp_path / "temp.bin", tmp_path / "out.bin"
    temporary.write_bytes(b"result")
    result = FileCommitStrategy().promote(temporary, output)
    assert result.status == "promoted"
    assert output.read_bytes() == b"result"
    assert not temporary.exists()


def test_file_commit_rejects_missing_or_existing_output(tmp_path):
    strategy = FileCommitStrategy()
    with pytest.raises(OutputCommitError, match="missing"):
        strategy.promote(tmp_path / "missing", tmp_path / "out")
    temporary, output = tmp_path / "temp", tmp_path / "out"
    temporary.write_bytes(b"new")
    output.write_bytes(b"old")
    with pytest.raises(OutputCommitError, match="already exists"):
        strategy.promote(temporary, output)
    assert temporary.read_bytes() == b"new"


def test_promote_denies_output_outside_workspace_root(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    outside_parent = tmp_path / "outside"
    temporary = root / "temp.bin"
    temporary.write_bytes(b"result")
    strategy = FileCommitStrategy(workspace_root=str(root))
    with pytest.raises(WorkspaceBoundaryError) as exc_info:
        strategy.promote(temporary, outside_parent / "out.bin")
    assert exc_info.value.reason == "outside_workspace"
    assert exc_info.value.role == "output_path"
    # 被拒絕的路徑不得建出任何目錄（邊界檢查在所有 mkdir 之前）
    assert not outside_parent.exists()
    assert temporary.read_bytes() == b"result"


def test_promote_denies_when_workspace_root_unset(tmp_path, monkeypatch):
    monkeypatch.delenv("ARCGIS_WORKSPACE_ROOT", raising=False)
    temporary, output = tmp_path / "temp.bin", tmp_path / "out.bin"
    temporary.write_bytes(b"result")
    with pytest.raises(WorkspaceBoundaryError) as exc_info:
        FileCommitStrategy().promote(temporary, output)
    assert exc_info.value.reason == "root_unset"


def test_promote_allows_output_inside_injected_root(tmp_path):
    root = tmp_path / "root"
    (root / "nested").mkdir(parents=True)
    temporary, output = root / "nested" / "temp.bin", root / "nested" / "out.bin"
    temporary.write_bytes(b"result")
    result = FileCommitStrategy(workspace_root=str(root)).promote(temporary, output)
    assert result.status == "promoted"
    assert output.read_bytes() == b"result"
