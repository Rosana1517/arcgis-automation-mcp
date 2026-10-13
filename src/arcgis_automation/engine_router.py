"""Engine Router：偵測這台機器該用哪個 ArcGIS Adapter。

spec: arcgis-automation-v1-spec.md Child Issue #2。

2026-08-20 修正：在真實 ArcMap 10.3 機器上實測發現，原本「在目前這個 Python 進程裡
import arcpy」的做法必然誤判——ArcMap 的 arcpy 只存在於它自帶的 Python 2.7
（例如 C:\\Python27\\ArcGIS10.3\\python.exe），本專案主體跑 Python 3，是不同進程，
Python 3 天生 import 不到 ArcMap 的 arcpy，不管機器上到底有沒有裝。改成用 subprocess
探測候選直譯器本身，不假設「呼叫這支函式的進程剛好就是對的那個」。

2026-08-29 修正：原先只寫一個硬編程的 Pro 路徑和 Python 2.7 專用的 Legacy 萬用字元，
實際跑在兩台不同安裝配置的機器上都找不到直譯器。改為：
  1. Pro 端補上版本化的 envs 子目錄（arcgispro-py3-clone、arcgispro-py3-* 等）。
  2. Legacy 端不只有 Python 2.7 路徑，也掃描 ArcGIS Desktop\\bin\\Python\\envs\\*，
     因為部分新版本 ArcMap 已改用 Python 3。
  3. 加上 Windows 登錄檔搜尋作為保底：HKLM\\SOFTWARE\\ESRI 下的 ArcGIS 版本清單，
     從中推導出 ArcMap/Pro 的常見安裝根目錄再 glob 出 python.exe。
"""
from __future__ import annotations

import glob
import os
import subprocess
import winreg
from typing import Iterable, NamedTuple

from arcgis_automation.jobs_store import ADAPTER_ARCPY_LEGACY, ADAPTER_ARCPY_PRO


class DetectedEnvironment(NamedTuple):
    """detect_environment() 的回傳值：不只要知道 adapter_used，組裝根（composition_root）
    組出 Legacy 橋接 Adapter 時還需要知道『是哪一個候選直譯器』回報的，不能只有字串。"""

    adapter_used: str
    python_exe: str

# ── Pro：ArcGIS Pro 的內嵌 Python（arcgispro-py3 環境）──
# 版本號可能不同（11.0、11.1、11.2…），envs 目錄名稱也可能有 -clone 後綴。
_PRO_PYTHON_GLOBS = [
    r"C:\Program Files\ArcGIS\Pro\bin\Python\envs\arcgispro-py3\python.exe",
    r"C:\Program Files\ArcGIS\Pro\bin\Python\envs\arcgispro-py3-clone\python.exe",
    r"C:\Program Files\ArcGIS\Pro\bin\Python\envs\arcgispro-py3*\python.exe",
    r"D:\Program Files\ArcGIS\Pro\bin\Python\envs\arcgispro-py3*\python.exe",
]

# ── Legacy：ArcMap 自帶的 Python（舊版 2.7、新版可能 3.x）──
# Legacy：ArcMap 自帶的 Python（舊版 2.7、新版可能 3.x）。
# 正版與未授權版本共享同一個目錄結構，這裡用萬用字元涵蓋不同版本號。
_LEGACY_PYTHON_GLOBS = [
    # 經典 Python 2.7 路徑（ArcMap 10.x 早期版本）
    r"C:\Python27\ArcGIS*\python.exe",
    # ArcGIS Desktop 內建 Python（10.2+ 常見位置）
    r"C:\Program Files\ArcGIS\Desktop*\bin\Python\envs\*\python.exe",
    r"D:\Program Files\ArcGIS\Desktop*\bin\Python\envs\*\python.exe",
]

# 探測腳本用 ArcMap/Pro 各自的 Python 直譯器執行，把偵測結果印到 stdout，
# 避免把探測邏輯寫死在呼叫端要理解 arcpy 內部結構。
_PROBE_SCRIPT = (
    "import arcpy\n"
    "if arcpy.ProductInfo() == 'NotLicensed':\n"
    "    print('UNLICENSED')\n"
    "elif hasattr(arcpy, 'mp'):\n"
    "    print('PRO')\n"
    "elif hasattr(arcpy, 'mapping'):\n"
    "    print('LEGACY')\n"
    "else:\n"
    "    print('UNKNOWN')\n"
)

_PROBE_TIMEOUT_SECONDS = 30

# 登錄檔搜尋：HKLM\\SOFTWARE\\ESRI 下每一列代表一版 ArcGIS 安裝，
# 我們用它來找出可能的安裝根目錄，再套 glob 出 python.exe。
_REGISTRY_ESRI_PATH = r"SOFTWARE\ESRI"


class AdapterNotFoundError(Exception):
    """這台機器沒有可用的 ArcGIS 環境（沒裝、或裝了但沒授權）。

    v1 沒有無 API 保底層，遇到這個情況要明確告知使用者，
    不能靜默回傳某個預設 adapter 蒙混過去。
    """


def _discover_python_candidates() -> list[str]:
    found: list[str] = []
    seen: set[str] = set()

    def _add(patterns: list[str]) -> None:
        for pattern in patterns:
            for p in glob.glob(pattern):
                real = os.path.realpath(p)
                if real not in seen:
                    seen.add(real)
                    found.append(real)

    _add(_PRO_PYTHON_GLOBS)
    _add(_LEGACY_PYTHON_GLOBS)
    _add(_discover_from_registry())
    return found


def _discover_from_registry() -> list[str]:
    """從 ESRI 登錄檔列出 ArcGIS 安裝根目錄，再推導 python.exe 路徑。"""
    candidates: list[str] = []
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, _REGISTRY_ESRI_PATH) as esri_key:
            i = 0
            while True:
                try:
                    version_name = winreg.EnumKey(esri_key, i)
                except OSError:
                    break
                i += 1
                _scan_esri_version(version_name, candidates)
    except OSError:
        pass  # 沒有 ESRI 登錄機碼（未安裝或權限不足），靜默跳過
    return candidates


def _scan_esri_version(version: str, out: list[str]) -> None:
    """掃描單一 ESRI 版本底下的 ArcMap / Pro 安裝位置。"""
    version_path = os.path.join(_REGISTRY_ESRI_PATH, version)
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, version_path) as ver_key:
            # ArcMap 常見鍵值：InstallDir
            _try_query_and_add(ver_key, "InstallDir", out, is_legacy=True)
            # ArcGIS Pro 常見鍵值：ProPath
            _try_query_and_add(ver_key, "ProPath", out, is_legacy=False)
    except OSError:
        pass


def _try_query_and_add(key, value_name: str, out: list[str], is_legacy: bool) -> None:
    try:
        install_dir, _ = winreg.QueryValueEx(key, value_name)
    except OSError:
        return
    if not install_dir:
        return
    install_dir = install_dir.rstrip("\\")
    if is_legacy:
        # ArcMap：Python 通常在 <install_dir>\\bin\\Python\\envs\\*
        pattern = os.path.join(install_dir, "bin", "Python", "envs", "*", "python.exe")
        for p in glob.glob(pattern):
            real = os.path.realpath(p)
            if real not in {os.path.realpath(c) for c in out}:
                out.append(real)
    else:
        # ArcGIS Pro：python.exe 在 <ProPath>\\bin\\Python\\envs\\arcgispro-py3
        exe = os.path.join(install_dir, "bin", "Python", "envs", "arcgispro-py3", "python.exe")
        if os.path.isfile(exe):
            real = os.path.realpath(exe)
            if real not in {os.path.realpath(c) for c in out}:
                out.append(real)


def _probe(python_exe: str) -> str | None:
    """用候選直譯器跑探測腳本，回傳 'PRO'/'LEGACY'/'UNLICENSED'，探測失敗回傳 None。"""
    try:
        completed = subprocess.run(
            [python_exe, "-c", _PROBE_SCRIPT],
            capture_output=True,
            # MCP stdio keeps the server's stdin open for the whole session;
            # ArcGIS Python can otherwise wait on that inherited pipe before
            # producing the probe result.
            stdin=subprocess.DEVNULL,
            text=True,
            timeout=_PROBE_TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None

    output = completed.stdout.strip()
    return output if output in {"PRO", "LEGACY", "UNLICENSED"} else None


def detect_environment(python_candidates: Iterable[str] | None = None) -> DetectedEnvironment:
    """偵測這台機器應該使用的 adapter，連同回報結果的那個直譯器路徑一起回傳。

    依序探測候選直譯器（預設用 _discover_python_candidates() 找），
    第一個回報 PRO 或 LEGACY 的就採用。

    若所有候選都回報 UNLICENSED（ProductInfo() 回傳 NotLicensed）：
    預設行為是繼續把這台機器當作 LEGACY（ArcMap）使用——我們在真機上證實
    ProductInfo() 回傳 NotLicensed 的 ArcMap 仍然能正常 import arcpy 與執行
    geoprocessing 工具，拒絕它反而会阻礙正常使用。

    若希望保留原版行為（UNLICENSED → AdapterNotFoundError，明確告知使用者
    授權有問題），可設定環境變數 ARCGIS_ALLOW_UNLICENSED=0，會改拋例外而不
    是靜默繼續。
    """
    candidates = list(python_candidates) if python_candidates is not None else _discover_python_candidates()

    allow_unlicensed = os.environ.get("ARCGIS_ALLOW_UNLICENSED", "1") != "0"
    last_unlicensed_exe: str | None = None
    for python_exe in candidates:
        result = _probe(python_exe)
        if result == "PRO":
            return DetectedEnvironment(ADAPTER_ARCPY_PRO, python_exe)
        if result == "LEGACY":
            return DetectedEnvironment(ADAPTER_ARCPY_LEGACY, python_exe)
        if result == "UNLICENSED":
            last_unlicensed_exe = python_exe

    if last_unlicensed_exe is not None:
        if not allow_unlicensed:
            raise AdapterNotFoundError(
                "此機器偵測到 ArcGIS 安裝，但 ProductInfo() 回傳 NotLicensed（授權狀態異常）。"
                "若已知授權狀態不影響使用，可設定環境變數 ARCGIS_ALLOW_UNLICENSED=1。"
            )
        return DetectedEnvironment(ADAPTER_ARCPY_LEGACY, last_unlicensed_exe)

    raise AdapterNotFoundError("此機器找不到任何可用的 ArcGIS Pro 或 ArcMap 安裝。")


def detect_adapter(python_candidates: Iterable[str] | None = None) -> str:
    """回傳這台機器應該使用的 adapter_used 值。是 detect_environment() 的薄包裝，
    給只需要字串、不需要直譯器路徑的呼叫端用（例如 requirement_intake.py）。"""
    return detect_environment(python_candidates).adapter_used


class BridgeTimeoutConfigError(Exception):
    """ARCGIS_BRIDGE_TIMEOUT_SECONDS 設了值，但不是合法的正整數秒數。"""


def _resolve_bridge_timeout_seconds() -> int | None:
    """讀取可選的逾時環境變數，回傳解析後的秒數；沒設就回傳 None。

    回傳 None（而不是類別的預設值 60）讓呼叫端可以選擇完全不傳
    timeout_seconds 這個 kwarg，交給 ArcMapLegacyBridgeAdapter 自己的
    預設值生效——避免這裡的 60 跟類別裡的 60 兩處常數各自維護、將來改
    其中一處忘了改另一處。
    """
    raw_value = os.environ.get("ARCGIS_BRIDGE_TIMEOUT_SECONDS", "").strip()
    if not raw_value:
        return None

    try:
        parsed = int(raw_value)
    except ValueError:
        parsed = None

    if parsed is None or parsed <= 0:
        raise BridgeTimeoutConfigError(
            f"環境變數 ARCGIS_BRIDGE_TIMEOUT_SECONDS 的值不合法：{raw_value!r}"
            "（必須是正整數秒數，例如 180）。"
        )
    return parsed
