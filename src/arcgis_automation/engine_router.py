"""Engine Router：偵測這台機器該用哪個 ArcGIS Adapter。

spec: arcgis-automation-v1-spec.md Child Issue #2。

2026-08-20 修正：在真實 ArcMap 10.3 機器上實測發現，原本「在目前這個 Python 進程裡
import arcpy」的做法必然誤判——ArcMap 的 arcpy 只存在於它自帶的 Python 2.7
（例如 C:\\Python27\\ArcGIS10.3\\python.exe），本專案主體跑 Python 3，是不同進程，
Python 3 天生 import 不到 ArcMap 的 arcpy，不管機器上到底有沒有裝。改成用 subprocess
探測候選直譯器本身，不假設「呼叫這支函式的進程剛好就是對的那個」。
"""
from __future__ import annotations

import glob
import subprocess
from typing import Iterable, NamedTuple

from arcgis_automation.jobs_store import ADAPTER_ARCPY_LEGACY, ADAPTER_ARCPY_PRO


class DetectedEnvironment(NamedTuple):
    """detect_environment() 的回傳值：不只要知道 adapter_used，組裝根（composition_root）
    組出 Legacy 橋接 Adapter 時還需要知道『是哪一個候選直譯器』回報的，不能只有字串。"""

    adapter_used: str
    python_exe: str

# 常見安裝路徑的萬用字元樣式；ArcMap 版本號會變（10.3/10.4.1/...），用萬用字元涵蓋。
_PRO_PYTHON_GLOBS = [
    r"C:\Program Files\ArcGIS\Pro\bin\Python\envs\arcgispro-py3\python.exe",
]
_LEGACY_PYTHON_GLOBS = [
    r"C:\Python27\ArcGIS*\python.exe",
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


class AdapterNotFoundError(Exception):
    """這台機器沒有可用的 ArcGIS 環境（沒裝、或裝了但沒授權）。

    v1 沒有無 API 保底層，遇到這個情況要明確告知使用者，
    不能靜默回傳某個預設 adapter 蒙混過去。
    """


def _discover_python_candidates() -> list[str]:
    found: list[str] = []
    for pattern in _PRO_PYTHON_GLOBS + _LEGACY_PYTHON_GLOBS:
        found.extend(glob.glob(pattern))
    return found


def _probe(python_exe: str) -> str | None:
    """用候選直譯器跑探測腳本，回傳 'PRO'/'LEGACY'/'UNLICENSED'，探測失敗回傳 None。"""
    try:
        completed = subprocess.run(
            [python_exe, "-c", _PROBE_SCRIPT],
            capture_output=True,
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
    第一個回報 PRO 或 LEGACY 的就採用；如果全部候選都探測不到但有看到
    UNLICENSED，代表機器上裝了 ArcGIS 但授權無效，錯誤訊息要能區分這兩種情況。
    """
    candidates = list(python_candidates) if python_candidates is not None else _discover_python_candidates()

    saw_unlicensed = False
    for python_exe in candidates:
        result = _probe(python_exe)
        if result == "PRO":
            return DetectedEnvironment(ADAPTER_ARCPY_PRO, python_exe)
        if result == "LEGACY":
            return DetectedEnvironment(ADAPTER_ARCPY_LEGACY, python_exe)
        if result == "UNLICENSED":
            saw_unlicensed = True

    if saw_unlicensed:
        raise AdapterNotFoundError("此機器偵測到 ArcGIS 安裝，但授權無效（ProductInfo 回傳 NotLicensed）。")
    raise AdapterNotFoundError("此機器找不到任何可用的 ArcGIS Pro 或 ArcMap 安裝。")


def detect_adapter(python_candidates: Iterable[str] | None = None) -> str:
    """回傳這台機器應該使用的 adapter_used 值。是 detect_environment() 的薄包裝，
    給只需要字串、不需要直譯器路徑的呼叫端用（例如 requirement_intake.py）。"""
    return detect_environment(python_candidates).adapter_used
