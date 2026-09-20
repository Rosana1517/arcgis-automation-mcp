"""離線機器碼綁定授權驗證。

spec: PRD.md v1.1「授權驗證」、ARCH.md licensing 模組。純本機驗證，不呼叫網路，
不知道 arcpy/LLM/jobs_store 的存在——是最早被呼叫、跟其他模組完全解耦的一道門檻。

機器碼來源（get_machine_id）：讀 Windows 登錄檔
HKLM\\SOFTWARE\\Microsoft\\Cryptography\\MachineGuid。這個值在系統安裝時產生，
只有重灌作業系統才會變，符合「機器碼要穩定」的要求。選這個而不是
`wmic csproduct get uuid`：
    1. wmic 在較新版 Windows（22H2+）已被標記淘汰，未來版本可能整個移除；
       登錄檔這個 API 存在得久得多。
    2. 用標準庫 `winreg` 直接讀登錄值，不必額外開一個子行程，
       沒有 subprocess 逾時、編碼、找不到執行檔這些額外失敗模式要處理。
登錄機碼不存在（非標準 Windows 環境、精簡版系統、被使用者手動清過）時，
直接拋出 MachineIdUnavailableError，絕不能悄悄回退去用一個假機器碼混過去——
那樣會讓整套授權驗證形同虛設。

授權碼格式與 issuer（開發者）核發流程：
    license_key = hmac.new(secret, machine_id.encode("utf-8"), sha256).hexdigest()

-secret 從外部檔案讀取，不內嵌在原始碼裡。
  1. 開發者準備一個「授權金鑰檔案」（例如 license-secret.key），內容只有一行：
     一串隨機 bytes 的十六進位字串（至少 64 個十六進位字元）。
     這個檔案不進版控，不隨程式一起發行。
  2. 開發者在自己機器上設定環境變數 ARCgis_LICENSE_SECRET_PATH 指向該檔案，
     然後跑 issuer 工具（见 src/arcgis_automation/tools/generate_license.py）產出授權碼。
  3. 程式運行時，licensing.py 依序嘗試以下來源讀取 secret：
     a. ARCgis_LICENSE_SECRET_PATH 環境變數指向的檔案路徑
     b. 同目錄下的 license-secret.key 檔案
     c. 若都沒有，且 ARCGIS_TEST_MODE=1（測試/開發情境），才回退到內建的預設
        測試金鑰；正式模式（ARCGIS_TEST_MODE 未設或不是 "1"）下前兩個來源都
        找不到就直接拋出 SecretUnavailableError 拒絕算出授權碼，不悄悄用一個
        寫在原始碼裡、任何看過原始碼的人都知道的固定值蓋過去——那樣等於讓
        HMAC 金鑰形同公開，授權機制形同虛設。2026-09-20 code review 抓到：
        這個模組原本不分測試/正式模式，只要忘記部署 license-secret.key 就會
        靜默退化成公開金鑰，跟本專案其他地方「缺配置就直接拒絕啟動」的哲學
        （LLMConfigMissingError、BridgeTimeoutConfigError）不一致，已收斂成
        同一套規則。
  4. 把算出來的授權碼（64 個十六進位字元）交付給客戶存成 license.key。

用 HMAC 而非「直接對 machine_id 取 sha256」的理由：純 hash 沒有金鑰，任何人只要
知道 machine_id 就能自己算出同一組「正確答案」，等於沒有驗證門檻；HMAC 需要金鑰
才能算出合法值，提高偽造門檻。

⚠️ 已知限制：正式出貨時，license-secret.key 必須跟 exe 一起部署或經其他安全管道交付。
只要攻擊者取得 license-secret.key，就能自行核發授權碼。
這比先前「硬編在原始碼裡、只要反編譯 exe 就能取出」的情況好一些，
因為金鑰檔案與程式是分開管理的，權限控管更彈性。
若要更高安全性，必須升級到線上授權伺服器方案（PRD 已明確排除，留待未來）。

2026-09-20：get_secret() 找不到 license-secret.key／環境變數時，正式模式下
會直接拋出 SecretUnavailableError 拒絕啟動，不再靜默退回內建的
_DEFAULT_SECRET_HEX——後者是寫在公開原始碼裡的固定值，先前忘記部署
license-secret.key 就會讓授權驗證形同虛設而完全沒有察覺。_DEFAULT_SECRET_HEX
現在只在 ARCGIS_TEST_MODE=1 時才會被使用，僅供本機測試/開發用。
"""
from __future__ import annotations

import hashlib
import hmac
import os
import winreg
from pathlib import Path

_MACHINE_GUID_REG_PATH = r"SOFTWARE\Microsoft\Cryptography"
_MACHINE_GUID_VALUE_NAME = "MachineGuid"

_DEFAULT_SECRET_HEX = "a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d6e7f8a9b0c1d2e3f4a5b6c7d8e9f0a1b2"

DEFAULT_LICENSE_FILE_NAME = "license.key"
_DEFAULT_SECRET_FILE_NAME = "license-secret.key"
_ENV_SECRET_PATH = "ARCgis_LICENSE_SECRET_PATH"


class MachineIdUnavailableError(Exception):
    """這台機器讀不到穩定的機器識別碼（登錄檔缺少 MachineGuid）。"""


class LicenseInvalidError(Exception):
    """授權碼與本機機器碼不符，或授權檔案本身有問題（找不到、是空的）。"""


class SecretUnavailableError(Exception):
    """正式模式下找不到任何外部 secret 來源，拒絕退回內建的公開測試金鑰。"""


def _read_secret_from_path(path: Path) -> bytes | None:
    """讀取授權金鑰檔案（十六進位字串），失敗回傳 None。"""
    try:
        content = path.read_text(encoding="utf-8").strip()
        if not content:
            return None
        return bytes.fromhex(content)
    except (OSError, ValueError):
        return None


def get_secret() -> bytes:
    """讀取授權金鑰（secret）：優先從環境變數，其次同目錄下的 secret 檔案。

    兩者都找不到時：ARCGIS_TEST_MODE=1（測試/開發情境）才回退到內建的預設
    測試金鑰；正式模式下直接拋出 SecretUnavailableError——這個金鑰寫在公開
    的原始碼裡，正式環境若真的用到它，授權驗證就形同虛設，寧可拒絕啟動也
    不要靜默蓋過去。
    """
    env_path = os.environ.get(_ENV_SECRET_PATH, "").strip()
    if env_path:
        secret = _read_secret_from_path(Path(env_path))
        if secret is not None:
            return secret

    caller_dir = Path(__file__).resolve().parent
    secret_file = caller_dir / _DEFAULT_SECRET_FILE_NAME
    secret = _read_secret_from_path(secret_file)
    if secret is not None:
        return secret

    if os.environ.get("ARCGIS_TEST_MODE", "").strip() == "1":
        return bytes.fromhex(_DEFAULT_SECRET_HEX)

    raise SecretUnavailableError(
        f"找不到授權金鑰來源：請設定 {_ENV_SECRET_PATH} 環境變數指向金鑰檔案，"
        f"或在本模組同目錄下放置 {_DEFAULT_SECRET_FILE_NAME}。"
    )


def get_machine_id() -> str:
    """讀取本機穩定機器碼。找不到登錄值時拋出 MachineIdUnavailableError。"""
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, _MACHINE_GUID_REG_PATH) as key:
            value, _ = winreg.QueryValueEx(key, _MACHINE_GUID_VALUE_NAME)
    except OSError as exc:
        raise MachineIdUnavailableError(
            "無法讀取本機機器碼"
            "（登錄檔 HKLM\\SOFTWARE\\Microsoft\\Cryptography\\MachineGuid 不存在或無權限讀取）。"
        ) from exc

    if not value:
        raise MachineIdUnavailableError("本機機器碼登錄值為空，無法用於授權驗證。")

    return str(value)


def generate_license_key(machine_id: str, secret: bytes | None = None) -> str:
    """issuer（開發者）核發授權碼用的函式：對指定的 machine_id 算出對應的授權碼。

    同一個 machine_id 永遠算出同一組授權碼（HMAC 是確定性函式），
    這樣客戶收到的授權碼才能在同一台機器上重複驗證都通過。

    secret 若不指定，則預設使用本機的 get_secret()。
    開發者核發時建議明確傳入 secret 參數，避免依賴環境設定。
    """
    if secret is None:
        secret = get_secret()
    return hmac.new(secret, machine_id.encode("utf-8"), hashlib.sha256).hexdigest()


def verify_license(license_key: str) -> None:
    """驗證授權碼是否對應本機機器碼，不對應就拋出 LicenseInvalidError。

    錯誤訊息刻意不附上正確答案（本機真正對應的授權碼）——
    附上的話等於直接把偽造授權碼所需的答案給了看到這則錯誤的人。
    """
    machine_id = get_machine_id()
    expected_key = generate_license_key(machine_id)

    if not hmac.compare_digest(license_key.strip(), expected_key):
        raise LicenseInvalidError("此授權碼與本機不符。")


def read_license_key(path: Path) -> str:
    """讀取授權檔案（預設檔名見 DEFAULT_LICENSE_FILE_NAME）內容，回傳去除頭尾空白後的授權碼。

    檔案不存在、讀取失敗、或內容是空的，都拋出 LicenseInvalidError，
    不讓底層的 FileNotFoundError/OSError 原封不動曝露給使用者。
    """
    try:
        content = path.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise LicenseInvalidError(f"找不到授權檔案：{path}") from exc
    except OSError as exc:
        raise LicenseInvalidError(f"授權檔案讀取失敗：{path}（{exc}）") from exc

    key = content.strip()
    if not key:
        raise LicenseInvalidError(f"授權檔案內容是空的：{path}")

    return key
