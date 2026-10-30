# -*- coding: utf-8 -*-
"""license_gate 啟動閘門單測（商業化 A1：收費載體）。

對應 deliverables/gstack/commercialization-readiness-gap-2026-10-20.md 🔴-1：
橋接鏈原先 0 處授權檢查。本測試鎖住閘門的四個行為——
  1. 預設強制（fail closed）：未設定環境變數就必須驗證；
  2. 明確關閉才跳過，且跳過時要發出警告（不可假裝有授權）；
  3. 驗證不過就 exit 2（與一般錯誤區隔）；
  4. 授權模組的各類失敗都要收斂成「人話」而不是 traceback。

licensing 的函式一律 mock，不讀登錄檔、不讀真的授權檔。
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

BRIDGE_DIR = Path(__file__).resolve().parents[1] / "gui-redesign" / "bridge"
if str(BRIDGE_DIR) not in sys.path:
    sys.path.insert(0, str(BRIDGE_DIR))

import license_gate as lg  # noqa: E402
from arcgis_automation import licensing  # noqa: E402


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    """每個案例都從「未設定任何授權環境變數」開始，避免互相污染。"""
    for name in (lg.ENV_REQUIRED, lg.ENV_LICENSE_PATH):
        monkeypatch.delenv(name, raising=False)


# ── 1. 開關語意：預設必須驗證 ────────────────────────────────────────────────


def test_default_is_required():
    """未設定 ARCGIS_LICENSE_REQUIRED → 必須驗證（fail closed）。"""
    assert lg.license_required() is True


@pytest.mark.parametrize("value", ["0", "false", "FALSE", "No", "off"])
def test_explicit_disable_values_skip(monkeypatch, value):
    monkeypatch.setenv(lg.ENV_REQUIRED, value)
    assert lg.license_required() is False


@pytest.mark.parametrize("value", ["1", "true", "banana", ""])
def test_absent_or_garbage_still_requires(monkeypatch, value):
    """空字串與無意義值都必須落在「要驗證」那一側，不能意外放行。"""
    monkeypatch.setenv(lg.ENV_REQUIRED, value)
    assert lg.license_required() is True


def test_disable_does_not_depend_on_case_or_space(monkeypatch):
    monkeypatch.setenv(lg.ENV_REQUIRED, " 0 ")
    assert lg.license_required() is False


# ── 2. 授權檔候選位置 ────────────────────────────────────────────────────────


def test_candidate_paths_order(monkeypatch, tmp_path):
    """P1-10 起候選清單由 `licensing.candidate_license_paths()` 統一產生。

    順序：`ARCGIS_LICENSE_PATH` → 橋接目錄 → 可執行檔同目錄 → repo 根 → CWD。
    「可執行檔同目錄」在開發機是 `src/arcgis_automation`（`license-secret.key`
    也在那裡），frozen 後是 exe 旁邊——那是交付三件套的實際位置，不能省。
    """
    explicit = tmp_path / "custom.key"
    monkeypatch.setenv(lg.ENV_LICENSE_PATH, str(explicit))
    paths = lg.candidate_paths()
    assert paths[0] == explicit
    assert paths[1] == lg.BRIDGE_DIR / lg.DEFAULT_LICENSE_FILE
    assert paths[2] == lg.BRIDGE_DIR.parent.parent / "src" / "arcgis_automation" / "license.key"
    assert paths[3] == lg.REPO_ROOT / lg.DEFAULT_LICENSE_FILE
    assert len(paths) == 4  # explicit + bridge + exe 同目錄 + repo 根（CWD 重複已去重）


def test_candidate_paths_dedup_when_cwd_is_repo_root(monkeypatch):
    """CWD 就是 repo 根時，固定位置會有重複，必須去重（錯誤訊息才不會出現兩次同一路徑）。"""
    monkeypatch.chdir(lg.REPO_ROOT)
    paths = lg.candidate_paths()
    assert len(paths) == len({str(p) for p in paths})
    assert len(paths) == 3  # bridge 目錄 + exe 同目錄 + repo 根（CWD 與其重複已去重）


def test_candidate_paths_three_when_cwd_elsewhere(monkeypatch, tmp_path):
    """CWD 不在 repo 根時不重複，固定位置全留（共 4 個）。"""
    monkeypatch.chdir(tmp_path)
    assert lg.candidate_paths() == [
        lg.BRIDGE_DIR / lg.DEFAULT_LICENSE_FILE,
        lg.BRIDGE_DIR.parent.parent / "src" / "arcgis_automation" / "license.key",
        lg.REPO_ROOT / lg.DEFAULT_LICENSE_FILE,
        tmp_path / lg.DEFAULT_LICENSE_FILE,
    ]


def test_candidate_paths_without_env(monkeypatch):
    assert lg.candidate_paths()[0] == lg.BRIDGE_DIR / lg.DEFAULT_LICENSE_FILE


# ── 3. check_license：各類失敗收斂成人話 ──────────────────────────────────────


def test_check_missing_file_returns_message(monkeypatch, tmp_path):
    missing = tmp_path / "license.key"
    problem = lg.check_license(paths=[missing])
    assert problem is not None
    assert "找不到授權檔" in problem


def test_check_passes_when_verify_ok(monkeypatch, tmp_path):
    key_file = tmp_path / "license.key"
    key_file.write_text("deadbeef", encoding="utf-8")
    monkeypatch.setattr(licensing, "read_license_key", lambda p: "deadbeef")
    monkeypatch.setattr(licensing, "verify_license", lambda k: None)
    assert lg.check_license(paths=[key_file]) is None


def test_check_reports_invalid_license(monkeypatch, tmp_path):
    key_file = tmp_path / "license.key"
    key_file.write_text("wrong", encoding="utf-8")

    def _raise(_key):
        raise licensing.LicenseInvalidError("此授權碼與本機不符。")

    monkeypatch.setattr(licensing, "read_license_key", lambda p: "wrong")
    monkeypatch.setattr(licensing, "verify_license", _raise)
    problem = lg.check_license(paths=[key_file])
    assert problem is not None
    assert "授權驗證失敗" in problem


def test_check_reports_secret_unavailable(monkeypatch, tmp_path):
    key_file = tmp_path / "license.key"
    key_file.write_text("x", encoding="utf-8")

    def _raise(_key):
        raise licensing.SecretUnavailableError("找不到授權金鑰來源。")

    monkeypatch.setattr(licensing, "read_license_key", lambda p: "x")
    monkeypatch.setattr(licensing, "verify_license", _raise)
    problem = lg.check_license(paths=[key_file])
    assert problem is not None
    assert "授權密鑰來源不可用" in problem


def test_check_reports_machine_id_unavailable(monkeypatch, tmp_path):
    key_file = tmp_path / "license.key"
    key_file.write_text("x", encoding="utf-8")

    def _raise(_key):
        raise licensing.MachineIdUnavailableError("無法讀取本機機器碼")

    monkeypatch.setattr(licensing, "read_license_key", lambda p: "x")
    monkeypatch.setattr(licensing, "verify_license", _raise)
    problem = lg.check_license(paths=[key_file])
    assert problem is not None
    assert "無法讀取本機機器碼" in problem


# ── 4. enforce：啟動閘門的行為 ────────────────────────────────────────────────


def test_enforce_exits_with_code_2_when_no_license(monkeypatch, tmp_path):
    """預設強制且拿不到授權 → exit 2（不是 1，方便批次檔與 CI 分辨）。"""
    codes = []
    monkeypatch.setattr(lg, "check_license", lambda: "找不到授權檔")
    assert lg.enforce(exit_fn=codes.append) is False
    assert codes == [lg.EXIT_NO_LICENSE == 2 and 2]


def test_enforce_prints_remedy_when_refusing(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(lg, "check_license", lambda: "找不到授權檔")
    lg.enforce(exit_fn=lambda code: None)
    printed = capsys.readouterr().out
    assert "拒絕啟動" in printed
    assert "補救方式" in printed
    assert lg.ENV_LICENSE_PATH in printed


def test_enforce_allows_start_when_verified(monkeypatch, capsys):
    monkeypatch.setattr(lg, "check_license", lambda: None)
    assert lg.enforce() is True
    assert "授權已驗證" in capsys.readouterr().out


def test_enforce_disabled_warns_loudly(monkeypatch, capsys):
    """關閉時必須發出警告——不可讓「忘了開」被誤讀成「有授權」。"""
    monkeypatch.setenv(lg.ENV_REQUIRED, "0")
    monkeypatch.setattr(lg, "check_license", lambda: pytest.fail("不該被呼叫"))
    assert lg.enforce() is True
    printed = capsys.readouterr().out
    assert "警告" in printed
    assert "未驗證授權" in printed
