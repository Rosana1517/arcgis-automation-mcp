"""雙棲引擎選擇（Phase 1）：決定一次請求該用 arcpy_legacy / arcpy_pro / qgis。

設計見 deliverables/gstack/dual-engine-qgis-arcgis-plan-2026-10-26.md §4.1。
三層優先序：
  1. 明確指定：override 參數 或 環境變數 ARCGIS_ENGINE。
  2. 專案副檔名：.qgs/.qgz → qgis；.mxd → arcpy 家族（legacy/pro 交給偵測）。
  3. 自動偵測：先 arcpy（engine_router），找不到再退 QGIS。

本模組只「選引擎」，不建立 adapter——QGIS adapter 的實作與接線是 Phase 2。
故回傳 qgis 時呼叫端尚無對應 adapter，Phase 1 不把本函式接進 live dispatch。
"""
from __future__ import annotations

import glob as _glob
import os
from typing import Callable, Iterable, Optional

from arcgis_automation import engine_router
from arcgis_automation.engine_router import AdapterNotFoundError, DetectedEnvironment
from arcgis_automation.jobs_store import (
    ADAPTER_ARCPY_LEGACY,
    ADAPTER_ARCPY_PRO,
    ADAPTER_QGIS,
)

ENGINE_ENV_VAR = "ARCGIS_ENGINE"
# 指向任意 QGIS 安裝根目錄（含非標準路徑，如 OSGeo4W 裝在 D:\安裝位置）。
# 最高優先序，讓 glob 清單涵蓋不到的安裝也能被 detect_qgis 認得。
QGIS_ROOT_ENV_VAR = "ARCGIS_QGIS_ROOT"
VALID_ENGINES = frozenset({ADAPTER_QGIS, ADAPTER_ARCPY_LEGACY, ADAPTER_ARCPY_PRO})
_ARCPY_FAMILY = frozenset({ADAPTER_ARCPY_LEGACY, ADAPTER_ARCPY_PRO})

# 專案副檔名 → 引擎家族
_QGIS_PROJECT_EXTS = (".qgs", ".qgz")
_ARCPY_PROJECT_EXTS = (".mxd",)
# 家族標記（非 adapter 值）：.mxd 只知道是 arcpy，legacy/pro 由 detect 細分。
_FAMILY_ARCPY = "arcpy"

# QGIS 安裝根目錄候選（standalone 安裝與 OSGeo4W）。偵測只確認「有裝」，
# 後端選型（GDAL / qgis_process / PyQGIS）留給 Phase 2。
_QGIS_INSTALL_GLOBS = [
    r"C:\Program Files\QGIS *",
    r"C:\Program Files\QGIS*",
    r"C:\OSGeo4W*",
    r"D:\Program Files\QGIS *",
    r"D:\OSGeo4W*",
]


class EngineSelectionError(Exception):
    """無法依指定／專案／偵測決定引擎（值不合法、或指定/推得的引擎未安裝）。"""


def detect_qgis(
    globs: Iterable[str] | None = None,
    isdir: Callable[[str], bool] = os.path.isdir,
    env: dict | None = None,
) -> Optional[str]:
    """回傳偵測到的 QGIS 安裝根目錄；找不到回 None。

    優先序：環境變數 ARCGIS_QGIS_ROOT（指向任意安裝根，含非標準路徑）＞ 內建
    glob 清單。globs / isdir / env 可注入以利測試（不碰真實檔案系統）。
    """
    source = os.environ if env is None else env
    root = (source.get(QGIS_ROOT_ENV_VAR, "") or "").strip()
    if root and isdir(root):
        return root
    patterns = list(globs) if globs is not None else _QGIS_INSTALL_GLOBS
    for pattern in patterns:
        for path in sorted(_glob.glob(pattern)):
            if isdir(path):
                return path
    return None


def _engine_family_for_extension(project_path: str) -> Optional[str]:
    ext = os.path.splitext(project_path)[1].lower()
    if ext in _QGIS_PROJECT_EXTS:
        return ADAPTER_QGIS
    if ext in _ARCPY_PROJECT_EXTS:
        return _FAMILY_ARCPY
    return None


def select_engine(
    project_path: str | None = None,
    override: str | None = None,
    *,
    env: dict | None = None,
    detect_environment: Callable[[], DetectedEnvironment] = engine_router.detect_environment,
    detect_qgis_fn: Callable[[], Optional[str]] = detect_qgis,
) -> str:
    """依三層優先序回傳引擎 adapter 字串，無法決定時拋 EngineSelectionError。

    detect_environment / detect_qgis_fn 可注入以利測試。
    """
    source = os.environ if env is None else env
    explicit = (override or source.get(ENGINE_ENV_VAR, "") or "").strip().lower()

    # 1) 明確指定
    if explicit:
        if explicit not in VALID_ENGINES:
            raise EngineSelectionError(
                "ARCGIS_ENGINE/override 值不合法：%r（合法值：%s）"
                % (explicit, sorted(VALID_ENGINES)))
        if explicit == ADAPTER_QGIS and detect_qgis_fn() is None:
            raise EngineSelectionError("指定使用 QGIS，但本機未偵測到 QGIS 安裝。")
        return explicit

    # 2) 專案副檔名
    if project_path:
        family = _engine_family_for_extension(project_path)
        if family == ADAPTER_QGIS:
            if detect_qgis_fn() is None:
                raise EngineSelectionError(
                    "專案為 QGIS 格式（%s），但本機未偵測到 QGIS 安裝。" % project_path)
            return ADAPTER_QGIS
        if family == _FAMILY_ARCPY:
            return detect_environment().adapter_used

    # 3) 自動偵測：先 arcpy，找不到再退 QGIS
    try:
        return detect_environment().adapter_used
    except AdapterNotFoundError:
        if detect_qgis_fn() is not None:
            return ADAPTER_QGIS
        raise
