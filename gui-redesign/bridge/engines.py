# -*- coding: utf-8 -*-
"""橋接的引擎路由（P1-1：GUI 接雙引擎）。

三件事，全部是純函式或只讀探測，方便單測：
1. `qgis_root_from_config()`——把 `qgis_root.txt`（P0-3 的檔案式設定）補進
   `ARCGIS_QGIS_ROOT`，讓 GUI 行程與 MCP server 用同一套「安裝根」慣例；
2. `probe_qgis()`——回傳 GUI 顯示用的 QGIS 事實（是否可用／安裝根／版本），
   永不拋例外（GUI 顯示必須永遠有東西可渲染）；
3. `resolve_engine()`——決定這一筆請求走哪個引擎：明確指定 > 專案副檔名
   > `ARCGIS_BRIDGE_ENGINE` > 預設 arcmap（維持既有行為）。

紅線：**引擎選擇只看「事實」**——指定的引擎沒安裝就明確報錯，不靜默換引擎
（靜默換引擎等於讓使用者在不知情的情況下把資料交給另一個運算核心）。
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

ENGINES = ("arcmap", "qgis")
AUTO = "auto"

# 專案／資料副檔名 → 引擎（.qgz 是 QGIS 的壓縮專案格式）
_PROJECT_ENGINE = {".qgs": "qgis", ".qgz": "qgis", ".mxd": "arcmap"}

# 判定順序：專案檔優先，其次才是資料檔（資料檔可能是兩邊都能吃的 .shp）
_PROJECT_KEYS = ("project_path", "input_layer", "input_features")


def qgis_root_from_config(repo_root: Path) -> str | None:
    """`ARCGIS_QGIS_ROOT` 未設時，讀專案根 `qgis_root.txt`（首個非空非註解行）。

    與 `arcmap_mcp_server/env_bootstrap.py` 同一套慣例：路徑放 UTF-8 設定檔、
    不寫死程式碼。檔案不存在或空檔回 None（呼叫端再退回自動偵測）。
    """
    if os.environ.get("ARCGIS_QGIS_ROOT", "").strip():
        return os.environ["ARCGIS_QGIS_ROOT"].strip()
    try:
        lines = (Path(repo_root) / "qgis_root.txt").read_text(encoding="utf-8").splitlines()
    except OSError:
        return None
    for raw in lines:
        value = raw.strip()
        if value and not value.startswith("#"):
            os.environ["ARCGIS_QGIS_ROOT"] = value
            return value
    return None


def probe_qgis(root: str | None = None, with_version: bool = True,
               runner=subprocess.run) -> dict:
    """QGIS 引擎事實（不拋例外）。root=None 時走 detect_qgis 自動偵測。

    with_version=False 只做檔案級探測（找安裝根與 qgis_process），不起子行程
    ——橋接啟動時用這個，避免每次 Bridge() 都多花數秒。
    """
    from arcgis_automation.adapters.qgis_geoprocessing import (
        QgisBackendError,
        resolve_qgis_process,
    )
    from arcgis_automation.engine_selection import detect_qgis

    info = {"available": False, "root": root, "exe": None, "version": None,
            "sampled_at": None, "evidence": "real_machine"}
    try:
        root = root or detect_qgis()
    except Exception as exc:  # 偵測本身不該讓 GUI 起不來
        info["error"] = "%s: %s" % (type(exc).__name__, exc)
        return info
    if not root:
        info["error"] = "未偵測到 QGIS 安裝（ARCGIS_QGIS_ROOT／qgis_root.txt）"
        return info
    info["root"] = root
    try:
        exe = resolve_qgis_process(root)
    except QgisBackendError as exc:
        info["error"] = str(exc)
        return info
    info.update({"available": True, "exe": exe})
    if not with_version:
        return info
    try:
        proc = runner([exe, "--version"], capture_output=True, text=True,
                      timeout=30, stdin=subprocess.DEVNULL)
        text = (proc.stdout or proc.stderr or "").strip().splitlines()
        info["version"] = text[0][:80] if text else None
        import time
        info["sampled_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    except Exception as exc:
        # 版本拿不到不影響可用性（qgis_process 能跑就好）
        info["version_error"] = "%s: %s" % (type(exc).__name__, exc)
    return info


def environment_snapshot(profile, environment: dict, qgis: dict) -> dict:
    """GUI 的環境快照：把兩個引擎的事實併進 probe_environment 的結果（就地更新）。

    `arcmap.available` 只看 profile 的 arcpy_available——這台機器的授權壞掉時
    必須顯示「不可用」，不能因為 adapter 物件建得起來就宣稱可用（R2）。
    """
    if "engines" not in environment:
        arcpy_ok = bool(getattr(profile, "arcpy_available", False))
        environment["engines"] = {
            "arcmap": {
                "available": arcpy_ok,
                # 不可用時不能沿用「主編排器」的 profile（那可能是 QGIS 的），
                # 否則 GUI 會顯示 arcmap.backend=qgis 這種自相矛盾的事實。
                "backend": getattr(profile, "backend", None) if arcpy_ok else "arcmap",
                "version": environment.get("arcpy_version"),
                "status": environment.get("status"),
            },
            "qgis": qgis,
        }
    return environment


def infer_engine(arguments: dict | None) -> str | None:
    """從引數的副檔名推引擎；無從判斷回 None。"""
    for key in _PROJECT_KEYS:
        value = str((arguments or {}).get(key) or "")
        ext = os.path.splitext(value)[1].lower()
        if ext in _PROJECT_ENGINE:
            return _PROJECT_ENGINE[ext]
    return None


def resolve_engine(requested: str | None, arguments: dict | None,
                   qgis_available: bool) -> str:
    """決定引擎；指定／推得 qgis 但沒安裝時明確報錯（不靜默換引擎）。"""
    choice = (requested or "").strip().lower()
    if choice in ("", AUTO):
        engine = (infer_engine(arguments)
                  or os.environ.get("ARCGIS_BRIDGE_ENGINE", "").strip().lower()
                  or "arcmap")
    elif choice in ENGINES:
        engine = choice
    else:
        raise ValueError("engine 只接受 arcmap／qgis／auto：%r" % requested)
    if engine == "qgis" and not qgis_available:
        raise ValueError(
            "找不到可用的 QGIS（ARCGIS_QGIS_ROOT 或專案根 qgis_root.txt 未指向安裝目錄）")
    return engine


__all__ = ["ENGINES", "AUTO", "infer_engine", "probe_qgis",
           "qgis_root_from_config", "resolve_engine"]
