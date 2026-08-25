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
    license_key = hmac.new(_LICENSE_SECRET, machine_id.encode("utf-8"), sha256).hexdigest()
出貨前，開發者請客戶回報 get_machine_id() 的值（例如跑一個一行指令印出來），
在自己機器上呼叫本模組的 generate_license_key(machine_id) 算出字串，
把這串字串交付給客戶存成 license.key（見專案根目錄 license.key.example）。
用 HMAC 而非「直接對 machine_id 取 sha256」的理由：純 hash 沒有金鑰，任何人只要
知道 machine_id 就能自己算出同一組「正確答案」，等於沒有驗證門檻；HMAC 需要金鑰
才能算出合法值，提高偽造門檻。
⚠️ 已知限制：`_LICENSE_SECRET` 內嵌在原始碼與打包後的 exe 裡，具備逆向工程能力的人
還是拿得到金鑰、自行核發授權碼——這是「離線授權、不維運伺服器」（PRD 明確排除線上
授權伺服器）這個決策本身帶來的固有代價，不是這支模組能解決的問題，只能靠日後
視需要升級成有線上驗證的方案來補強。
"""
from __future__ import annotations

import hashlib
import hmac
import winreg
from pathlib import Path

_MACHINE_GUID_REG_PATH = r"SOFTWARE\Microsoft\Cryptography"
_MACHINE_GUID_VALUE_NAME = "MachineGuid"

# 僅供離線授權雜湊使用的內部金鑰，見模組 docstring 的已知限制說明。
_LICENSE_SECRET = b"arcgis-automation-v1-offline-license-secret-2026"

DEFAULT_LICENSE_FILE_NAME = "license.key"


class MachineIdUnavailableError(Exception):
    """這台機器讀不到穩定的機器識別碼（登錄檔缺少 MachineGuid）。"""


class LicenseInvalidError(Exception):
    """授權碼與本機機器碼不符，或授權檔案本身有問題（找不到、是空的）。"""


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


def generate_license_key(machine_id: str) -> str:
    """issuer（開發者）核發授權碼用的函式：對指定的 machine_id 算出對應的授權碼。

    同一個 machine_id 永遠算出同一組授權碼（HMAC 是確定性函式），
    這樣客戶收到的授權碼才能在同一台機器上重複驗證都通過。
    """
    return hmac.new(_LICENSE_SECRET, machine_id.encode("utf-8"), hashlib.sha256).hexdigest()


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
