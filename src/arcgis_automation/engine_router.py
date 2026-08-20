"""Engine Router：偵測這台機器該用哪個 ArcGIS Adapter。

spec: arcgis-automation-v1-spec.md Child Issue #2。
純函式、無持久化狀態，只讀環境（見 ARCH.md 第 6 節模組邊界）。
"""
from __future__ import annotations

from typing import Any

from arcgis_automation.jobs_store import ADAPTER_ARCPY_LEGACY, ADAPTER_ARCPY_PRO

# 授權層級字串是 arcpy 自己定義的常數，這裡列出 v1 視為「不可用」的值。
# 用具名集合而非在判斷式裡裸寫字串，未來要放寬/收緊授權判斷時只改這裡。
_UNLICENSED_VALUES = frozenset({"NotLicensed"})


class AdapterNotFoundError(Exception):
    """這台機器沒有可用的 ArcGIS 環境（沒裝、或裝了但沒授權）。

    v1 沒有無 API 保底層，遇到這個情況要明確告知使用者，
    不能靜默回傳某個預設 adapter 蒙混過去。
    """


def _import_arcpy() -> Any | None:
    """獨立成一個可被測試 mock 掉的函式——真正的 import 只在有 ArcGIS 的機器上會成功。"""
    try:
        import arcpy  # type: ignore[import-not-found]
    except ImportError:
        return None
    return arcpy


def detect_adapter() -> str:
    """回傳這台機器應該使用的 adapter_used 值。

    偵測順序：
    1. import arcpy 失敗 → 沒有任何 ArcGIS 環境
    2. 有 arcpy.mp → ArcGIS Pro（Python 3）
    3. 沒有 arcpy.mp 但有 arcpy.mapping → ArcMap 10.x（Python 2.7，arcpy.mapping 模組）
    4. 授權層級是 NotLicensed → 視同不可用（裝了但沒授權，不能誤判為可用）
    """
    arcpy = _import_arcpy()
    if arcpy is None:
        raise AdapterNotFoundError("此機器找不到 arcpy，未偵測到任何 ArcGIS 安裝。")

    if arcpy.ProductInfo() in _UNLICENSED_VALUES:
        raise AdapterNotFoundError("此機器的 ArcGIS 授權無效（ProductInfo 回傳 NotLicensed）。")

    if hasattr(arcpy, "mp"):
        return ADAPTER_ARCPY_PRO
    if hasattr(arcpy, "mapping"):
        return ADAPTER_ARCPY_LEGACY

    raise AdapterNotFoundError("偵測到 arcpy，但沒有 arcpy.mp 或 arcpy.mapping，版本不受支援。")
