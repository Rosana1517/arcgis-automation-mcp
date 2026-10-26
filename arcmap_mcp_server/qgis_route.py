# -*- coding: utf-8 -*-
"""QGIS 分流（雙棲 Phase 3b）：server 的 read_state / propose_change / confirm_commit
遇 QGIS 專案時改走 QgisAdapter，ArcGIS（.mxd）路徑完全不經過這裡、零改動。

判斷「是不是 QGIS 專案」刻意只看副檔名與 ARCGIS_ENGINE override，不呼叫
engine_router 的 arcpy 偵測（那會對每個 .mxd 請求多跑一次 subprocess 探測、拖慢
既有熱路徑）。回傳一律包成 server 既有的 dict 形狀；adapter 例外在工具邊界轉成
結構化 error，不讓 MCP 工具整個崩潰。adapter 可注入以利測試（不需安裝 QGIS）。
"""
from __future__ import annotations

import os
from typing import Any

from arcgis_automation.adapters.qgis_adapter import QgisAdapter
from arcgis_automation.jobs_store import ADAPTER_QGIS

_QGIS_EXTS = (".qgs", ".qgz")


def is_qgis_project(project_path: str, env: dict | None = None) -> bool:
    source = os.environ if env is None else env
    override = (source.get("ARCGIS_ENGINE", "") or "").strip().lower()
    if override:
        return override == ADAPTER_QGIS
    return os.path.splitext(project_path or "")[1].lower() in _QGIS_EXTS


def _ok(data: dict[str, Any]) -> dict[str, Any]:
    out = dict(data)
    out.setdefault("status", "success")
    return out


def _err(exc: Exception) -> dict[str, Any]:
    return {"status": "error",
            "error": {"type": type(exc).__name__, "message": str(exc)}}


def read_state(project_path: str, adapter: Any = None) -> dict[str, Any]:
    try:
        return _ok((adapter or QgisAdapter()).read_state(project_path))
    except Exception as exc:  # noqa: BLE001 -- 工具邊界：任何失敗轉結構化 error
        return _err(exc)


def propose_change(project_path: str, change_spec: dict[str, Any],
                   preview_path: str | None, adapter: Any = None) -> dict[str, Any]:
    try:
        return _ok((adapter or QgisAdapter()).propose_change(
            project_path, change_spec, preview_path or ""))
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


def confirm_commit(project_path: str, change_spec: dict[str, Any],
                   dry_run: bool = False, adapter: Any = None) -> dict[str, Any]:
    if dry_run:
        # QGIS MVP 尚未做真正的 dry-run GP；回報將執行的 action，不落地任何輸出。
        return {"status": "dry_run",
                "preview": {"engine": "qgis", "action": change_spec.get("action")},
                "commit_required_operations": [change_spec.get("action")]}
    try:
        return _ok((adapter or QgisAdapter()).confirm_commit(project_path, change_spec))
    except Exception as exc:  # noqa: BLE001
        return _err(exc)
