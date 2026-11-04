# -*- coding: utf-8 -*-
"""`executable_dir()` 一名兩義的收斂測試（FINDING-002，2026-10-30）。

審查發現三份同名 `executable_dir()`：兩份語意相同（licensing、structured_logger），
一份語意不同（real_flow_core 原本那份在 repo 根，其餘在 `src/arcgis_automation`）。
frozen 之後三者收斂成 exe 同目錄，所以分岔只在開發機現形。

本檔把「兩種語意」釘成**明確且可驗證**的關係：
- 開發機：`dotenv_dir()`（讀 `.env` 用）與 `licensing.executable_dir()`（模組目錄）
  **刻意不同**，差異有理由、有測試。
- frozen：兩者收斂成 exe 同目錄。
- `structured_logger.executable_dir()` 委派 licensing，值必須永遠相同。
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

import real_flow_core
from arcgis_automation import config, licensing, structured_logger

ROOT = Path(__file__).resolve().parent.parent


def test_real_flow_core_no_longer_exposes_the_ambiguous_name():
    """舊名 `executable_dir()` 必須消失——留著就等於留下兩義的入口。"""
    assert not hasattr(real_flow_core, "executable_dir"), (
        "real_flow_core 重新長出 executable_dir()：它與 licensing.executable_dir() "
        "同名不同義，見 FINDING-002。請用 config.dotenv_dir()。"
    )
    assert callable(config.dotenv_dir)


def test_dev_machine_semantics_differ_on_purpose():
    """開發機：`.env` 在 repo 根，模組在 `src/arcgis_automation`——兩者刻意不同。

    這不是 bug，是兩個不同概念（見 FINDING-002 的理由）。若哪天收斂成同一個
    目錄，代表 `.env` 或模組位置變了，這條測試會提醒人回頭看。
    """
    assert config.dotenv_dir() == ROOT
    assert licensing.executable_dir() == ROOT / "src" / "arcgis_automation"
    assert config.dotenv_dir() != licensing.executable_dir()


def test_frozen_mode_converges_on_the_exe_directory(tmp_path, monkeypatch):
    """frozen 之後兩種語意收斂成 exe 同目錄——這是交付形態的實際情況。"""
    exe_dir = tmp_path / "dist"
    exe_dir.mkdir()
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(exe_dir / "app.exe"))

    assert config.dotenv_dir() == exe_dir
    assert licensing.executable_dir() == exe_dir
    assert config.dotenv_dir() == licensing.executable_dir()


def test_structured_logger_delegates_to_licensing():
    """第三份實作已委派——三份同名函式不得再各自漂移。"""
    assert structured_logger.executable_dir() == licensing.executable_dir()


def test_license_candidate_list_already_covers_repo_root(tmp_path, monkeypatch):
    """CLI 的候選清單已含 repo 根，所以 `run_flow` 的 fallback 只是錯誤訊息用。"""
    monkeypatch.delenv("ARCGIS_LICENSE_PATH", raising=False)
    monkeypatch.chdir(tmp_path)
    paths = licensing.candidate_license_paths()
    assert (ROOT / licensing.DEFAULT_LICENSE_FILE_NAME) in paths


def test_dotenv_dir_is_where_the_env_file_actually_lives():
    """`.env` 實際所在＝`dotenv_dir()`；沒有它 `run_flow` 讀不到 LLM 設定。

    環境前置：`.env` 不進版控（gitignore），乾淨 checkout（例如 CI）根本沒有
    `.env`，本測試無從驗證「dotenv_dir() 指向真正的 .env」。因此在 repo 根沒有
    `.env` 時 skip（比照 KF-009 的環境可用性 skip）——開發機有 `.env` 時照常斷言；
    即使 dotenv_dir() 誤指到別處，repo 根的 .env 仍在、前置成立、斷言照抓回歸。
    """
    if not (ROOT / ".env").exists():
        pytest.skip("此 checkout 無 .env（gitignore；例如 CI），無從驗證 dotenv_dir 指向真 .env")
    assert (config.dotenv_dir() / ".env").exists(), (
        "dotenv_dir() 指向的目錄裡沒有 .env——CLI 會讀不到 LLM 設定。"
    )


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(pytest.main([__file__]))
