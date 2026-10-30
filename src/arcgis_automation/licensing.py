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
  2. 開發者在自己機器上設定環境變數 ARCGIS_LICENSE_SECRET_PATH 指向該檔案，
     然後跑 issuer 工具（见 src/arcgis_automation/tools/generate_license.py）產出授權碼。
  3. 程式運行時，licensing.py 依序嘗試以下來源讀取 secret：
     a. ARCGIS_LICENSE_SECRET_PATH 環境變數指向的檔案路徑
     b. 同目錄下的 license-secret.key 檔案
     兩者都找不到就拋出 SecretUnavailableError 拒絕算出授權碼，不悄悄用一個
     寫在原始碼裡、任何看過原始碼的人都知道的固定值蓋過去——那樣等於讓
     HMAC 金鑰形同公開，授權機制形同虛設。2026-09-20 code review 抓到：
     這個模組原本不分測試/正式模式，只要忘記部署 license-secret.key 就會
     靜默退化成公開金鑰，跟本專案其他地方「缺配置就直接拒絕啟動」的哲學
     （LLMConfigMissingError、BridgeTimeoutConfigError）不一致，已收斂成
     同一套規則；2026-10-20（商業化 A3）更把「ARCGIS_TEST_MODE=1 即可退回
     內建 _DEFAULT_SECRET_HEX」這條測試捷徑一併刪除，詳見本檔末尾 A3 註記。
  4. 把算出來的授權碼（64 個十六進位字元）交付給客戶存成 license.key。

用 HMAC 而非「直接對 machine_id 取 sha256」的理由：純 hash 沒有金鑰，任何人只要
知道 machine_id 就能自己算出同一組「正確答案」，等於沒有驗證門檻；HMAC 需要金鑰
才能算出合法值，提高偽造門檻。

⚠️ 已知限制：正式出貨時，license-secret.key 必須跟 exe 一起部署或經其他安全管道交付。
只要攻擊者取得 license-secret.key，就能自行核發授權碼。
這比先前「硬編在原始碼裡、只要反編譯 exe 就能取出」的情況好一些，
因為金鑰檔案與程式是分開管理的，權限控管更彈性。
若要更高安全性，必須升級到線上授權伺服器方案（PRD 已明確排除，留待未來）。

2026-10-20（商業化 A3）：徹底移除「ARCGIS_TEST_MODE=1 時退回內建
_DEFAULT_SECRET_HEX」這條 fallback。那個值是公開原始碼裡的固定值，只要有任何
環境走到它，照著作 HMAC 就能自行核發任意機器的合法授權碼，授權驗證等於沒做。
現在無論哪種模式，找不到 secret 來源就是 SecretUnavailableError——寧可拒啟。
副作用：測試不再靠這把公開金鑰（tests/test_licensing.py 改為每案自備臨時
secret），開發機則需要在模組同目錄放一把真正的 license-secret.key。
"""
from __future__ import annotations

import hashlib
import hmac
import os
import sys
from collections.abc import Mapping
import winreg
from pathlib import Path

_MACHINE_GUID_REG_PATH = r"SOFTWARE\Microsoft\Cryptography"
_MACHINE_GUID_VALUE_NAME = "MachineGuid"

DEFAULT_LICENSE_FILE_NAME = "license.key"
_DEFAULT_SECRET_FILE_NAME = "license-secret.key"
_ENV_SECRET_PATH = "ARCGIS_LICENSE_SECRET_PATH"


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


def _secret_file_candidates() -> list[Path]:
    """secret 檔案的候選路徑（環境變數由呼叫端優先處理），依序嘗試。

    2026-10-20（商業化 B1）新增 exe 同目錄這一支：PyInstaller 打包後
    `Path(__file__).parent` 指向執行期的 `_MEIPASS` 暫存解壓目錄，不是使用者
    看到的 exe 旁邊。`license.key` 透過 `executable_dir()`
    （= `Path(sys.executable).parent`）查找，secret 卻只认 `_MEIPASS`，
    而 `--add-data` 又刻意不把金鑰打進 exe——兩邊一夾，A3 移除內建金鑰後
    客戶機上的 exe 將完全找不到 secret、授權驗證一律拒啟，EXE 等於無法交付。
    這裡補上「exe 同目錄」，讓 secret 與 license.key 遵循同一套部署規則。
    （`.env` 不走這條路——它由 `real_flow_core.dotenv_dir()` 負責，見 FINDING-002。）
    """
    candidates = [Path(__file__).resolve().parent / _DEFAULT_SECRET_FILE_NAME]
    if getattr(sys, "frozen", False):
        candidates.append(
            Path(sys.executable).resolve().parent / _DEFAULT_SECRET_FILE_NAME
        )
    return candidates


def get_secret() -> bytes:
    """讀取授權金鑰（secret）：先看環境變數，其次 secret 檔案候選路徑。

    全部找不到就拋出 SecretUnavailableError，**沒有任何 fallback**：
    2026-10-20（商業化 A3）移除了「ARCGIS_TEST_MODE=1 時退回內建公開金鑰」
    這條分支。那個值寫在公開原始碼裡，任何正式環境只要走到它，用心的人就能
    照著算出一堆合法授權碼，授權驗證等於沒做——寧可拒絕啟動也不要蓋過去。

    注意這把 secret 是**對稱**金鑰：客戶機驗證授權時也需要它，所以它本來就
    會出現在交付包裡（exe 同目錄或經其他管道交付，不進 exe 本體）。它的作用是
    讓「搬到沒這把金鑰的機器上無法自行簽發」，不是端對端保密。真正不能發生的
    是它變成公開常識。
    """
    env_path = os.environ.get(_ENV_SECRET_PATH, "").strip()
    if env_path:
        secret = _read_secret_from_path(Path(env_path))
        if secret is not None:
            return secret

    for candidate in _secret_file_candidates():
        secret = _read_secret_from_path(candidate)
        if secret is not None:
            return secret

    raise SecretUnavailableError(
        f"找不到授權金鑰來源：請設定 {_ENV_SECRET_PATH} 環境變數指向金鑰檔案，"
        f"或在本模組同目錄下放置 {_DEFAULT_SECRET_FILE_NAME}"
        f"（exe 版則放在 exe 同目錄）。"
        f"（本模組不再提供任何內建預設金鑰。）"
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


def executable_dir() -> Path:
    """`license.key` / `.env` 的「可執行檔同目錄」——frozen 與開發機共用一條規則。

    PyInstaller 打包後 `Path(__file__).parent` 指向執行期的 `_MEIPASS` 暫存解壓
    目錄，不是使用者看到的 exe 旁邊；開發機直接跑 `.py` 時則是 `src/arcgis_automation`。
    """
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def candidate_license_paths(extra_dirs=(), env: Mapping[str, str] | None = None) -> list[Path]:
    """授權檔的候選位置（**唯一真相**，CLI 與橋接都走這裡）。

    順序：`ARCGIS_LICENSE_PATH` → `extra_dirs`（呼叫端專屬，如橋接目錄）→
    可執行檔同目錄 → repo 根 → CWD。去重但保序（CWD 常等於 repo 根）。

    改動前兩邊各有一份清單：橋接認得 `ARCGIS_LICENSE_PATH` 與 repo 根，CLI 只認
    可執行檔同目錄。於是同一台機器上「橋接過得了授權、CLI 過不了」——同一件事
    兩個真相，排查時完全看不出來。
    """
    target: Mapping[str, str] = os.environ if env is None else env
    paths: list[Path] = []
    explicit = target.get("ARCGIS_LICENSE_PATH", "").strip()
    if explicit:
        paths.append(Path(explicit))
    paths.extend(Path(d) / DEFAULT_LICENSE_FILE_NAME for d in extra_dirs)
    paths.append(executable_dir() / DEFAULT_LICENSE_FILE_NAME)
    paths.append(Path(__file__).resolve().parents[2] / DEFAULT_LICENSE_FILE_NAME)
    paths.append(Path.cwd() / DEFAULT_LICENSE_FILE_NAME)

    unique: list[Path] = []
    seen: set[str] = set()
    for path in paths:
        key = str(path)
        if key not in seen:
            seen.add(key)
            unique.append(path)
    return unique


def resolve_license_path(extra_dirs=(), env: Mapping[str, str] | None = None) -> Path | None:
    """回傳第一個存在的授權檔；都找不到回 `None`（由呼叫端決定怎麼報錯）。"""
    for path in candidate_license_paths(extra_dirs, env):
        try:
            if path.is_file():
                return path
        except OSError:
            continue
    return None

