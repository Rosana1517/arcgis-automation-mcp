# -*- coding: utf-8 -*-
"""P1-10：統一配置載入器 ＋ 統一 `license.key` 路徑。

改動前同一個問題有三個答案：

* `.env` 只有 `real_flow_core` 讀，橋接與 MCP 完全不讀；
* `workspace_root.txt` 只有 `arcmap_mcp_server.env_bootstrap` 讀；
* `license.key` 有兩份候選清單——橋接認得 `ARCGIS_LICENSE_PATH` 與 repo 根，
  CLI 只認可執行檔同目錄。結果是同一台機器上「橋接過得了授權、CLI 過不了」。

現在解析器只有一份（`arcgis_automation.config` ＋
`arcgis_automation.licensing.candidate_license_paths`），本檔釘住三件事：
載入語義（OS 環境變數永遠贏）、安全開關不得由 `.env` 設定、兩個入口給出同一個
授權檔答案。
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

from arcgis_automation import config, licensing

BRIDGE_DIR = Path(__file__).resolve().parents[1] / "gui-redesign" / "bridge"
if str(BRIDGE_DIR) not in sys.path:
    sys.path.insert(0, str(BRIDGE_DIR))

import license_gate  # noqa: E402


# ── read_first_value：單行設定檔的三態 ──────────────────────────────────────

def test_read_first_value_skips_comments_and_blank_lines(tmp_path):
    p = tmp_path / "workspace_root.txt"
    p.write_text("# 註解\n\n   \nC:\\ws\n第二行不算\n", encoding="utf-8")
    assert config.read_first_value(p) == ("ok", "C:\\ws")


def test_read_first_value_reports_missing(tmp_path):
    """「檔案不存在」與「檔案在但沒內容」的補救方式不同，不能混為一談。"""
    assert config.read_first_value(tmp_path / "nope.txt") == ("missing", None)


def test_read_first_value_reports_empty(tmp_path):
    p = tmp_path / "qgis_root.txt"
    p.write_text("# 只有註解\n\n", encoding="utf-8")
    assert config.read_first_value(p) == ("empty", None)


# ── load_env_file：setdefault 語義 ＋ 安全開關否決 ──────────────────────────

def test_env_file_does_not_override_existing_env(tmp_path):
    p = tmp_path / ".env"
    p.write_text("LLM_MODEL=from-file\nLLM_AGENT=planner\n", encoding="utf-8")
    env = {"LLM_MODEL": "from-os"}
    report = config.load_env_file(p, env=env)
    assert env["LLM_MODEL"] == "from-os"          # OS 環境變數永遠贏
    assert env["LLM_AGENT"] == "planner"
    assert report["applied"] == ["LLM_AGENT"]


def test_env_file_cannot_set_security_keys(tmp_path):
    """`.env` 是隨產品發出的檔案；它能寫 ARCGIS_LICENSE_REQUIRED=0 就等於閘門可關。"""
    p = tmp_path / ".env"
    p.write_text(
        "ARCGIS_LICENSE_REQUIRED=0\nARCGIS_LICENSE_PATH=C:\\fake.key\nLLM_MODEL=m\n",
        encoding="utf-8")
    env: dict = {}
    report = config.load_env_file(p, deny_keys=config.SECURITY_KEYS, env=env)
    assert "ARCGIS_LICENSE_REQUIRED" not in env
    assert "ARCGIS_LICENSE_PATH" not in env
    assert env["LLM_MODEL"] == "m"
    assert set(report["denied"]) == {"ARCGIS_LICENSE_REQUIRED", "ARCGIS_LICENSE_PATH"}


def test_security_keys_cover_every_license_switch():
    """授權相關的鍵一個都不能漏——漏一個就是一條可以從檔案關掉的閘門。"""
    assert config.SECURITY_KEYS == {
        "ARCGIS_LICENSE_REQUIRED", "ARCGIS_LICENSE_PATH", "ARCGIS_LICENSE_SECRET_PATH"}


def test_missing_env_file_is_not_an_error(tmp_path):
    """配置缺失不該讓進程死在載入階段——呼叫端才有能力給可行動的訊息。"""
    report = config.load_env_file(tmp_path / "nope.env", env={})
    assert report["applied"] == [] and report["denied"] == []


# ── apply_project_config：三軌一次套用 ─────────────────────────────────────

def test_apply_project_config_reads_both_files(tmp_path):
    (tmp_path / ".env").write_text("LLM_MODEL=m\n", encoding="utf-8")
    (tmp_path / "workspace_root.txt").write_text("C:\\ws\n", encoding="utf-8")
    (tmp_path / "qgis_root.txt").write_text("C:\\qgis\n", encoding="utf-8")
    env: dict = {}
    report = config.apply_project_config(tmp_path, env=env)
    assert env["LLM_MODEL"] == "m"
    assert env["ARCGIS_WORKSPACE_ROOT"] == "C:\\ws"
    assert env["ARCGIS_QGIS_ROOT"] == "C:\\qgis"
    assert report["ARCGIS_WORKSPACE_ROOT"] == "file"


def test_os_env_wins_over_workspace_root_file(tmp_path):
    """部署環境設定的工作區根不得被專案內的檔案覆寫。"""
    (tmp_path / "workspace_root.txt").write_text("C:\\from-file\n", encoding="utf-8")
    env = {"ARCGIS_WORKSPACE_ROOT": "C:\\from-os"}
    report = config.apply_project_config(tmp_path, env=env)
    assert env["ARCGIS_WORKSPACE_ROOT"] == "C:\\from-os"
    assert report["ARCGIS_WORKSPACE_ROOT"] == "env"


def test_apply_project_config_reports_missing_without_raising(tmp_path):
    env: dict = {}
    report = config.apply_project_config(tmp_path, env=env)
    assert report["ARCGIS_WORKSPACE_ROOT"] == "missing"
    assert "ARCGIS_WORKSPACE_ROOT" not in env


def test_allow_prefixes_limits_what_env_file_can_set(tmp_path):
    """橋接只從 `.env` 取 `LLM_`：它的路徑佈局是自己的，不能繼承使用者的設定。

    否則 `.env` 填了 `ARCGIS_PREVIEW_DIR=<專案根>\\previews`，而橋接把政策根
    換成 `gui-redesign/bridge/workspace`，組裝階段就拋
    `PreviewDirOutsideWorkspaceError`——照文件填反而起不來。
    """
    p = tmp_path / ".env"
    p.write_text("LLM_MODEL=m\nARCGIS_PREVIEW_DIR=C:\\previews\n", encoding="utf-8")
    env: dict = {}
    config.load_env_file(p, allow_prefixes=("LLM_",), env=env)
    assert env == {"LLM_MODEL": "m"}


def test_bridge_skips_root_files(tmp_path):
    """`root_files=False` 時不得寫入 ARCGIS_WORKSPACE_ROOT / ARCGIS_QGIS_ROOT。

    橋接若吃到 `qgis_root.txt` 補的 `ARCGIS_QGIS_ROOT`，引擎偵測結果會改變
    （可能從 arcmap 變成 qgis）——那是不該繼承的設定。
    """
    (tmp_path / "workspace_root.txt").write_text("C:\\ws\n", encoding="utf-8")
    (tmp_path / "qgis_root.txt").write_text("C:\\qgis\n", encoding="utf-8")
    env: dict = {}
    config.apply_project_config(tmp_path, root_files=False, env=env)
    assert env == {}


# ── license.key：兩個入口必須給同一個答案 ──────────────────────────────────

def test_explicit_license_path_wins(tmp_path, monkeypatch):
    key = tmp_path / "license.key"
    key.write_text("abc", encoding="utf-8")
    monkeypatch.setenv("ARCGIS_LICENSE_PATH", str(key))
    assert licensing.candidate_license_paths()[0] == key
    assert licensing.resolve_license_path() == key


def test_bridge_and_cli_resolve_the_same_license_file(tmp_path, monkeypatch):
    """P1-10 的核心回歸：舊版橋接與 CLI 各有一份候選清單，答案會不一致。"""
    key = tmp_path / "license.key"
    key.write_text("abc", encoding="utf-8")
    monkeypatch.setenv("ARCGIS_LICENSE_PATH", str(key))

    cli_answer = licensing.resolve_license_path()
    bridge_answer = license_gate.candidate_paths()[0]
    assert cli_answer == bridge_answer == key


def test_bridge_candidate_list_is_the_shared_one():
    """橋接不得再自己維護第二份清單——它只能往共用清單前面插自己的目錄。"""
    assert license_gate.candidate_paths() == licensing.candidate_license_paths(
        extra_dirs=[license_gate.BRIDGE_DIR])


def test_bridge_dir_is_a_candidate_after_env(tmp_path, monkeypatch):
    monkeypatch.delenv("ARCGIS_LICENSE_PATH", raising=False)
    paths = license_gate.candidate_paths()
    assert paths[0] == license_gate.BRIDGE_DIR / "license.key"


def test_resolve_returns_none_when_nothing_exists(tmp_path, monkeypatch):
    monkeypatch.delenv("ARCGIS_LICENSE_PATH", raising=False)
    monkeypatch.chdir(tmp_path)
    assert licensing.resolve_license_path(extra_dirs=[tmp_path / "nowhere"]) is None


def test_candidate_paths_are_deduplicated():
    """CWD 常等於 repo 根，重複項會讓錯誤訊息列出同一個路徑兩次。"""
    paths = licensing.candidate_license_paths()
    assert len(paths) == len({str(p) for p in paths})


@pytest.mark.parametrize("name", ["executable_dir", "candidate_license_paths",
                                  "resolve_license_path"])
def test_licensing_exposes_the_shared_resolver(name):
    assert callable(getattr(licensing, name))
