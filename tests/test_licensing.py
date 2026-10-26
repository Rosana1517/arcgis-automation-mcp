"""spec: PRD.md v1.1「授權驗證」、ARCH.md licensing 模組。

離線機器碼綁定授權驗證：啟動時比對授權碼是否跟本機機器碼對應，
不對應就在跑任何 ArcGIS 操作之前明確拒絕（見 PRD.md 第 7 節錯誤狀態）。

secret 來源優先順序（由 get_secret() 實作）：
  1. ARCGIS_LICENSE_SECRET_PATH 環境變數指向的檔案路徑
  2. 同目錄下的 license-secret.key 檔案
  3. 都沒有就拋出 SecretUnavailableError——2026-10-20（A3）之後不再有任何
     內建預設金鑰可回退，也沒有 ARCGIS_TEST_MODE 捷徑
"""
from __future__ import annotations

from pathlib import Path
from unittest import mock

import pytest

from arcgis_automation import licensing
from arcgis_automation.licensing import (
    LicenseInvalidError,
    MachineIdUnavailableError,
    SecretUnavailableError,
    generate_license_key,
    get_machine_id,
    get_secret,
    read_license_key,
    verify_license,
)


@pytest.fixture(autouse=True)
def _isolated_secret(tmp_path, monkeypatch):
    """每個案例都發一把臨時 secret（寫進 tmp_path 並用環境變數指向它）。

    2026-10-20 A3 之前，本檔靠 `ARCGIS_TEST_MODE=1` 讓 get_secret() 退回
    內建的公開預設金鑰；那個值寫在原始碼裡，任何環境走到它都等於授權可被自
    行偽造，因此整條 fallback 已移除。改成自備 secret 還有兩個好處：
    測試不再依賴開發者機器上剛好有 license-secret.key，也不會因此學會依賴
    一把「大家都知道」的金鑰。
    """
    secret_file = tmp_path / "test-secret.key"
    secret_file.write_text("ab" * 32, encoding="utf-8")  # 32 bytes
    monkeypatch.setenv("ARCGIS_LICENSE_SECRET_PATH", str(secret_file))
    monkeypatch.delenv("ARCGIS_TEST_MODE", raising=False)


# ── 基本授權驗證 ──────────────────────────────────────────────────────

def test_valid_license_key_passes_verification():
    fake_machine_id = "11111111-2222-3333-4444-555555555555"
    valid_key = generate_license_key(fake_machine_id)

    with mock.patch("arcgis_automation.licensing.get_machine_id", return_value=fake_machine_id):
        verify_license(valid_key)  # 不拋例外就算通過


def test_invalid_license_key_raises_without_leaking_expected_hash():
    fake_machine_id = "11111111-2222-3333-4444-555555555555"
    correct_key = generate_license_key(fake_machine_id)
    wrong_key = "0" * 64

    with mock.patch("arcgis_automation.licensing.get_machine_id", return_value=fake_machine_id):
        with pytest.raises(LicenseInvalidError) as exc_info:
            verify_license(wrong_key)

    message = str(exc_info.value)
    assert "不符" in message
    # 安全要求：錯誤訊息不能洩漏正確的授權碼，否則攻擊者可以直接照抄拿去用。
    assert correct_key not in message


def test_verify_license_strips_surrounding_whitespace_from_key_file_content():
    """授權檔案內容常帶換行/空白（使用者複製貼上時容易帶到），比對前要先 strip。"""
    fake_machine_id = "aaaa-bbbb-cccc-dddd"
    valid_key = generate_license_key(fake_machine_id)

    with mock.patch("arcgis_automation.licensing.get_machine_id", return_value=fake_machine_id):
        verify_license(f"  {valid_key}\n")


# ── 授權檔案讀取 ──────────────────────────────────────────────────────

def test_read_license_key_raises_clear_error_when_file_missing(tmp_path):
    missing_path = tmp_path / "license.key"

    with pytest.raises(LicenseInvalidError, match="找不到"):
        read_license_key(missing_path)


def test_read_license_key_raises_clear_error_when_file_empty(tmp_path):
    empty_path = tmp_path / "license.key"
    empty_path.write_text("   \n", encoding="utf-8")

    with pytest.raises(LicenseInvalidError, match="空"):
        read_license_key(empty_path)


def test_read_license_key_returns_stripped_content(tmp_path):
    key_path = tmp_path / "license.key"
    key_path.write_text("  abc123\n", encoding="utf-8")

    assert read_license_key(key_path) == "abc123"


# ── 機器碼 ────────────────────────────────────────────────────────────

def test_get_machine_id_works_on_this_real_windows_machine():
    """不 mock，直接讀這台真實機器的登錄檔——機器碼讀取本身是 OS 相依邏輯，
    值得用一個快速的真機測試釘住，而不是全部靠 mock 掩蓋掉真實環境的行為。"""
    machine_id = get_machine_id()

    assert isinstance(machine_id, str)
    assert len(machine_id) > 0


def test_get_machine_id_raises_clear_error_when_registry_value_missing():
    with mock.patch("arcgis_automation.licensing.winreg.OpenKey", side_effect=OSError("no key")):
        with pytest.raises(MachineIdUnavailableError):
            get_machine_id()


# ── 授權碼生成 ────────────────────────────────────────────────────────

def test_generate_license_key_is_deterministic_for_same_machine_id():
    """issuer 端核發邏輯：同一個 machine_id 永遠算出同一組授權碼，
    這樣客戶收到的授權碼才能重複驗證都通過（PRD 完成定義：合法授權碼重複驗證要一致）。"""
    machine_id = "same-machine-id"
    assert generate_license_key(machine_id) == generate_license_key(machine_id)


def test_generate_license_key_differs_across_machine_ids():
    assert generate_license_key("machine-a") != generate_license_key("machine-b")


def test_generate_license_key_with_explicit_secret(tmp_path):
    """給定不同 secret，算出的授權碼也不同。"""
    machine_id = "test-machine"
    secret_a = b"a" * 32
    secret_b = b"b" * 32
    assert generate_license_key(machine_id, secret=secret_a) != generate_license_key(machine_id, secret=secret_b)


# ── secret 來源 ───────────────────────────────────────────────────────

def test_get_secret_has_no_built_in_default_fallback(monkeypatch, tmp_path):
    """A3 驗收：任何模式下都不得退回「寫在原始碼裡的公開預設金鑰」。

    2026-10-20 前 ARCGIS_TEST_MODE=1 會退回內建 _DEFAULT_SECRET_HEX；那個值
    等於公開的授權簽發器。現在：就算開著 TEST_MODE，沒有外部 secret 來源就
    必須拒絕——寧可起不了服務，也不要讓人照原始碼算出合法授權碼。
    """
    monkeypatch.setenv("ARCGIS_TEST_MODE", "1")  # 連測試模式都不得放行
    monkeypatch.delenv("ARCGIS_LICENSE_SECRET_PATH", raising=False)
    # 讓「模組同目錄的 license-secret.key」也找不到
    with mock.patch.object(Path, "__truediv__", return_value=tmp_path / "nowhere.key"):
        with pytest.raises(SecretUnavailableError):
            get_secret()


def test_get_secret_raises_without_any_source_in_every_mode(monkeypatch, tmp_path):
    """不管 TEST_MODE 設成什麼，找不到 secret 來源都必須拒絕啟動。"""
    monkeypatch.delenv("ARCGIS_LICENSE_SECRET_PATH", raising=False)
    for mode in ("0", "1", "", "banana"):
        monkeypatch.setenv("ARCGIS_TEST_MODE", mode)
        with mock.patch.object(Path, "__truediv__", return_value=tmp_path / "nowhere.key"):
            with pytest.raises(SecretUnavailableError):
                get_secret()


def test_get_secret_reads_from_env_var_path(tmp_path, monkeypatch):
    """ARCGIS_LICENSE_SECRET_PATH 指向有效檔案時，優先使用該檔案的 secret。"""
    secret_file = tmp_path / "my-secret.key"
    secret_hex = "deadbeef" * 4  # 32 bytes
    secret_file.write_text(secret_hex, encoding="utf-8")

    monkeypatch.setenv("ARCGIS_LICENSE_SECRET_PATH", str(secret_file))
    try:
        secret = get_secret()
    finally:
        monkeypatch.delenv("ARCGIS_LICENSE_SECRET_PATH", raising=False)

    assert secret == bytes.fromhex(secret_hex)


def test_get_secret_reads_from_local_file(tmp_path, monkeypatch):
    """同目錄下的 license-secret.key 檔案是第二優先來源。"""
    secret_file = tmp_path / "license-secret.key"
    secret_hex = "cafebbbb" * 4  # 32 bytes
    secret_file.write_text(secret_hex, encoding="utf-8")

    monkeypatch.delenv("ARCGIS_LICENSE_SECRET_PATH", raising=False)
    # 直接 mock _read_secret_from_path 讓它回傳我們要的 secret
    with mock.patch(
        "arcgis_automation.licensing._read_secret_from_path",
        side_effect=lambda p: bytes.fromhex(secret_hex) if p.name == "license-secret.key" else None,
    ):
        secret = get_secret()
    assert secret == bytes.fromhex(secret_hex)


def test_get_secret_env_takes_priority_over_file(tmp_path, monkeypatch):
    """環境變數比 local 檔案優先，即使 local 檔案也存在。"""
    env_file = tmp_path / "env-secret.key"
    env_hex = "11111111" * 8  # 32 bytes
    env_file.write_text(env_hex, encoding="utf-8")

    monkeypatch.setenv("ARCGIS_LICENSE_SECRET_PATH", str(env_file))
    try:
        secret = get_secret()
    finally:
        monkeypatch.delenv("ARCGIS_LICENSE_SECRET_PATH", raising=False)

    assert secret == bytes.fromhex(env_hex)


# ── exe 版（sys.frozen）的 secret 來源測試已拆到 test_licensing_frozen_secret.py
# （同一批案例放兩個檔案會重複蒐集；原檔加上它超過 300 行上限）


# ── 安全 ──────────────────────────────────────────────────────────────

def test_licensing_module_does_not_touch_network():
    """licensing 模組是純本機驗證，不該匯入任何網路相關標準庫模組
    （ARCH.md：licensing『純本機驗證，不呼叫網路』）。"""
    import inspect

    source = inspect.getsource(licensing)
    assert "urllib" not in source
    assert "socket" not in source
    assert "requests" not in source


def test_verify_license_does_not_leak_expected_key():
    """verify_license 失敗時，錯誤訊息不應洩漏正確授權碼。"""
    fake_machine_id = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
    correct_key = generate_license_key(fake_machine_id)
    wrong_key = "0" * 64

    with mock.patch("arcgis_automation.licensing.get_machine_id", return_value=fake_machine_id):
        with pytest.raises(LicenseInvalidError) as exc_info:
            verify_license(wrong_key)

    assert correct_key not in str(exc_info.value)


def test_generate_license_key_uses_different_secret_produces_different_output():
    """用不同 secret 產生的授權碼不同。"""
    mid = "same-machine"
    s1 = b"x" * 32
    s2 = b"y" * 32
    assert generate_license_key(mid, secret=s1) != generate_license_key(mid, secret=s2)
