# -*- coding: utf-8 -*-
"""SPEC 11 — real_flow_cli.py 的 _validate_project 前置驗證測試。"""
from __future__ import annotations

from unittest import mock

import pytest

from real_flow_cli import _validate_project


def test_valid_mxd_path_passes(tmp_path, capsys):
    project = tmp_path / "project.mxd"
    project.write_text("", encoding="utf-8")
    args = mock.Mock(project_path=str(project))
    _validate_project(args)
    captured = capsys.readouterr()
    assert captured.err == ""


def test_valid_aprx_path_passes(tmp_path, capsys):
    project = tmp_path / "project.aprx"
    project.write_text("", encoding="utf-8")
    args = mock.Mock(project_path=str(project))
    _validate_project(args)
    captured = capsys.readouterr()
    assert captured.err == ""


def test_nonexistent_path_exits_with_error(tmp_path, monkeypatch, capsys):
    fake_path = tmp_path / "nonexistent.mxd"
    args = mock.Mock(project_path=str(fake_path))

    with pytest.raises(SystemExit) as exc_info:
        _validate_project(args)
    assert exc_info.value.code == 1

    captured = capsys.readouterr()
    assert "[錯誤]" in captured.err
    assert "找不到專案檔案" in captured.err


def test_bad_extension_emits_warning_not_exit(tmp_path, capsys):
    project = tmp_path / "project.xyz"
    project.write_text("", encoding="utf-8")
    args = mock.Mock(project_path=str(project))
    _validate_project(args)

    captured = capsys.readouterr()
    assert "[警告]" in captured.err
    assert "副檔名" in captured.err
