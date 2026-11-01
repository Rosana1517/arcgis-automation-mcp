"""engine_selection.select_engine / detect_qgis 的單元測試（雙棲 Phase 1）。

三層優先序：明確指定 > 專案副檔名 > 自動偵測。全部以注入替身測試，不碰真實
檔案系統、登錄檔或 arcpy。
"""
from __future__ import annotations

import pytest

from arcgis_automation import engine_selection
from arcgis_automation.engine_router import AdapterNotFoundError, DetectedEnvironment
from arcgis_automation.engine_selection import EngineSelectionError, select_engine
from arcgis_automation.jobs_store import (
    ADAPTER_ARCPY_LEGACY,
    ADAPTER_ARCPY_PRO,
    ADAPTER_QGIS,
)


def _arcpy(adapter=ADAPTER_ARCPY_LEGACY):
    """detect_environment 替身：回傳固定 adapter 的 DetectedEnvironment。"""
    return lambda: DetectedEnvironment(adapter, "C:\\fake\\python.exe")


def _arcpy_missing():
    def _raise():
        raise AdapterNotFoundError("no arcgis")
    return _raise


_QGIS_YES = lambda: "C:\\Program Files\\QGIS 3.20.1"  # noqa: E731
_QGIS_NO = lambda: None  # noqa: E731


# ── 1) 明確指定 ────────────────────────────────────────────────────────────
def test_explicit_override_qgis_when_available():
    assert select_engine(override="qgis", detect_qgis_fn=_QGIS_YES) == ADAPTER_QGIS


def test_explicit_env_var_arcpy_pro_needs_no_detection():
    got = select_engine(env={"ARCGIS_ENGINE": "arcpy_pro"},
                        detect_environment=_arcpy_missing(), detect_qgis_fn=_QGIS_NO)
    assert got == ADAPTER_ARCPY_PRO


def test_explicit_invalid_value_raises():
    with pytest.raises(EngineSelectionError):
        select_engine(override="grass")


def test_explicit_qgis_but_not_installed_raises():
    with pytest.raises(EngineSelectionError):
        select_engine(override="qgis", detect_qgis_fn=_QGIS_NO)


def test_explicit_wins_over_project_extension():
    # 專案是 .qgs，但明確指定 arcpy_pro → 聽明確指定，且不需偵測 QGIS。
    got = select_engine(project_path="x.qgs", override="arcpy_pro",
                        detect_environment=_arcpy(ADAPTER_ARCPY_PRO), detect_qgis_fn=_QGIS_NO)
    assert got == ADAPTER_ARCPY_PRO


# ── 2) 專案副檔名 ──────────────────────────────────────────────────────────
@pytest.mark.parametrize("path", ["proj.qgs", "PROJ.QGZ", "a/b/c.qgz"])
def test_qgis_project_extension_routes_to_qgis(path):
    assert select_engine(project_path=path, detect_qgis_fn=_QGIS_YES) == ADAPTER_QGIS


def test_qgis_project_extension_but_not_installed_raises():
    with pytest.raises(EngineSelectionError):
        select_engine(project_path="proj.qgs", detect_qgis_fn=_QGIS_NO)


def test_mxd_extension_routes_to_arcpy_via_detection():
    got = select_engine(project_path="map.mxd",
                        detect_environment=_arcpy(ADAPTER_ARCPY_LEGACY), detect_qgis_fn=_QGIS_NO)
    assert got == ADAPTER_ARCPY_LEGACY


# ── 3) 自動偵測 ────────────────────────────────────────────────────────────
def test_auto_prefers_arcpy_when_available():
    got = select_engine(detect_environment=_arcpy(ADAPTER_ARCPY_PRO), detect_qgis_fn=_QGIS_YES)
    assert got == ADAPTER_ARCPY_PRO


def test_auto_falls_back_to_qgis_when_arcpy_missing():
    got = select_engine(detect_environment=_arcpy_missing(), detect_qgis_fn=_QGIS_YES)
    assert got == ADAPTER_QGIS


def test_auto_reraises_when_neither_engine_available():
    with pytest.raises(AdapterNotFoundError):
        select_engine(detect_environment=_arcpy_missing(), detect_qgis_fn=_QGIS_NO)


# ── detect_qgis（注入 glob/isdir/isfile，不碰真實 FS）──────────────────────
def test_detect_qgis_finds_first_existing_install_dir():
    globs = [r"C:\Program Files\QGIS *"]
    fake_glob_dirs = {r"C:\Program Files\QGIS *": [r"C:\Program Files\QGIS 3.20.1"]}

    import arcgis_automation.engine_selection as sel

    def fake_glob(pattern):
        return fake_glob_dirs.get(pattern, [])

    orig = sel._glob.glob
    sel._glob.glob = fake_glob
    try:
        # env={} 隔離：全套件跑時，arcmap_mcp_server/tests 先 import server.py，
        # 會由 qgis_root.txt 把 ARCGIS_QGIS_ROOT 寫進行程環境；不隔離就會
        # 回傳真機的 D:\安裝位置，而不是本測試造的假 glob 結果。
        got = sel.detect_qgis(globs=globs, isdir=lambda p: True,
                              isfile=lambda p: True, env={})
    finally:
        sel._glob.glob = orig
    assert got == r"C:\Program Files\QGIS 3.20.1"


def test_detect_qgis_skips_shell_directory_without_executables():
    """空殼目錄必須跳過。

    2026-10-31 本機實例：`C:\\Program Files\\QGIS 3.20.1` 只剩 2.6MB、連一個
    exe 都沒有，但 `sorted()` 字典序讓它排在 `QGIS 3.44.15` 前面，於是把真正
    可用的安裝蓋掉，下游 resolve_qgis_process() 才報「找不到 qgis_process」。
    """
    import arcgis_automation.engine_selection as sel

    shell = r"C:\Program Files\QGIS 3.20.1"
    good = r"C:\Program Files\QGIS 3.44.15"
    orig = sel._glob.glob
    sel._glob.glob = lambda _pattern: [shell, good]
    try:
        got = sel.detect_qgis(
            globs=[r"C:\Program Files\QGIS *"],
            isdir=lambda p: True,
            # 只有 3.44.15 底下有可執行檔
            isfile=lambda p: p.startswith(good),
            env={})
    finally:
        sel._glob.glob = orig
    assert got == good, "空殼目錄被當成安裝，會蓋掉真正可用的版本"


def test_detect_qgis_returns_none_when_all_dirs_are_shells():
    import arcgis_automation.engine_selection as sel

    orig = sel._glob.glob
    sel._glob.glob = lambda _pattern: [r"C:\Program Files\QGIS 3.20.1"]
    try:
        got = sel.detect_qgis(globs=[r"C:\Program Files\QGIS *"],
                              isdir=lambda p: True,
                              isfile=lambda p: False, env={})
    finally:
        sel._glob.glob = orig
    assert got is None


def test_detect_qgis_env_root_skips_executable_check():
    """顯式指定優先於隱式推斷：ARCGIS_QGIS_ROOT 指到哪就用哪，不再驗 exe。"""
    got = engine_selection.detect_qgis(
        globs=[r"C:\never\QGIS *"],
        isdir=lambda p: p == "D:\\安裝位置",
        isfile=lambda p: False,
        env={"ARCGIS_QGIS_ROOT": "D:\\安裝位置"},
    )
    assert got == "D:\\安裝位置"


def test_detect_qgis_returns_none_when_nothing_matches():
    assert engine_selection.detect_qgis(globs=[r"C:\nope\QGIS *"], isdir=lambda p: False) is None


def test_detect_qgis_env_root_overrides_globs():
    """ARCGIS_QGIS_ROOT 指向非標準安裝根（如 D:\\安裝位置）時，最高優先直接採用。"""
    got = engine_selection.detect_qgis(
        globs=[r"C:\never\QGIS *"],
        isdir=lambda p: p == "D:\\安裝位置",
        env={"ARCGIS_QGIS_ROOT": "D:\\安裝位置"},
    )
    assert got == "D:\\安裝位置"


def test_detect_qgis_env_root_not_a_dir_falls_through():
    got = engine_selection.detect_qgis(
        globs=[r"C:\nope\QGIS *"], isdir=lambda p: False,
        env={"ARCGIS_QGIS_ROOT": "D:\\gone"},
    )
    assert got is None
