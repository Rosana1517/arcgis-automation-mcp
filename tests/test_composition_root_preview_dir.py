"""缺陷 B 修復：預設預覽目錄衍生自工作區根（方案 1）＋ 落 ROOT 外護欄（方案 2）。

背景（incident-gp-engine-hang-2026-10-26 §缺陷 B）：未設 ARCGIS_PREVIEW_DIR 時，
預覽重導向會把輸出改寫到 DEFAULT_PREVIEW_DIR（使用者家目錄），該路徑必在
ARCGIS_WORKSPACE_ROOT 之外，於是 workspace_paths 的邊界政策拒絕了產品自己產生
的路徑——任何會產出檔案的動作在預設配置下都在預覽階段失敗。本檔鎖住修復行為。

（獨立成檔，避免 test_composition_root.py 超過 300 行硬紅線 test_file_size_limit。）
"""
from __future__ import annotations

import pytest

from arcgis_automation import composition_root
from arcgis_automation.workspace_paths import is_path_within


def test_default_preview_dir_derives_from_workspace_root_when_unset(tmp_path, monkeypatch):
    """方案 1 主修：未設 ARCGIS_PREVIEW_DIR 時，預設值＝<ROOT>/.previews，
    且天生落在邊界內——否則預覽重導向寫出的路徑會被自己的政策拒絕（缺陷 B）。"""
    monkeypatch.setenv("ARCGIS_WORKSPACE_ROOT", str(tmp_path))
    monkeypatch.delenv("ARCGIS_PREVIEW_DIR", raising=False)

    preview = composition_root._configured_default_preview_dir()

    assert preview.name == ".previews"
    assert is_path_within(str(tmp_path), str(preview))  # 自洽：預覽路徑在政策根內


def test_default_preview_dir_falls_back_to_home_when_root_unset(tmp_path, monkeypatch):
    """政策根未設定時維持舊行為（家目錄預設），不在此處改寫 fail-closed 語義。"""
    monkeypatch.delenv("ARCGIS_WORKSPACE_ROOT", raising=False)
    monkeypatch.delenv("ARCGIS_PREVIEW_DIR", raising=False)

    preview = composition_root._configured_default_preview_dir()

    assert preview == composition_root.DEFAULT_PREVIEW_DIR


def test_explicit_preview_dir_inside_root_is_accepted(tmp_path, monkeypatch):
    monkeypatch.setenv("ARCGIS_WORKSPACE_ROOT", str(tmp_path))
    inside = tmp_path / "previews"
    monkeypatch.setenv("ARCGIS_PREVIEW_DIR", str(inside))

    preview = composition_root._configured_default_preview_dir()

    assert preview == inside


def test_explicit_preview_dir_outside_root_raises(tmp_path, monkeypatch):
    """方案 2 護欄：使用者把 ARCGIS_PREVIEW_DIR 設到工作區外，組裝階段就明確報錯，
    而不是晚到預覽階段才以難懂的 WorkspaceBoundaryError 失敗。"""
    root = tmp_path / "ws"
    root.mkdir()
    outside = tmp_path / "elsewhere" / "previews"
    monkeypatch.setenv("ARCGIS_WORKSPACE_ROOT", str(root))
    monkeypatch.setenv("ARCGIS_PREVIEW_DIR", str(outside))

    with pytest.raises(composition_root.PreviewDirOutsideWorkspaceError):
        composition_root._configured_default_preview_dir()


def test_explicit_preview_dir_outside_root_allowed_when_root_unset(tmp_path, monkeypatch):
    """政策根未設定時無根可比，不在組裝階段擋（交由邊界政策 root_unset 處置）。"""
    monkeypatch.delenv("ARCGIS_WORKSPACE_ROOT", raising=False)
    outside = tmp_path / "anywhere"
    monkeypatch.setenv("ARCGIS_PREVIEW_DIR", str(outside))

    preview = composition_root._configured_default_preview_dir()

    assert preview == outside
