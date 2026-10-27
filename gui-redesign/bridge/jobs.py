# -*- coding: utf-8 -*-
"""橋接的任務構造助手：workspace 資產暫存、預設 Buffer 任務、引數標量化。

自 service.py 拆出（單檔 300 行上限，ARCH.md 第 11 節）。業務語義不變：
- 暫存通過邊界政策根（ARCGIS_WORKSPACE_ROOT 由 Bridge.__init__ 設定）；
- 輸出檔名每次唯一，避免重複下發撞真機 OUTPUT_EXISTS；
- _stringify 只做純資料轉換（dict/list → JSON 字串），不執行任何內容。
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

BRIDGE_DIR = Path(__file__).resolve().parent
REPO_ROOT = BRIDGE_DIR.parent.parent

WORKSPACE_DIR = BRIDGE_DIR / "workspace"
SHAPE_SOURCE = REPO_ROOT / "test_assets" / "_xy_converted" / "trace_points3"
SHAPE_SIDECARS = (".shp", ".dbf", ".shx", ".prj", ".cpg")

# 預設真機 Buffer 任務（與 realmachine_buffer_orchestrator_acceptance.py 同資產）
DEFAULT_DISTANCE = {"value": 100, "unit": "meter"}


def stage_workspace() -> Path:
    """把 trace_points3 Shapefile 家族複製進橋接專屬 workspace。"""
    WORKSPACE_DIR.mkdir(parents=True, exist_ok=True)
    dest = WORKSPACE_DIR / "trace_points3"
    for suffix in SHAPE_SIDECARS:
        src = SHAPE_SOURCE.with_suffix(suffix)
        if src.exists():
            shutil.copy2(src, dest.with_suffix(suffix))
    return WORKSPACE_DIR


def default_job(output_stem: str) -> dict:
    """預設 Buffer 任務；輸出檔名每次唯一，避免重複下發撞 OUTPUT_EXISTS。"""
    return {
        "input_layer": str(WORKSPACE_DIR / "trace_points3.shp"),
        "output_path": str(WORKSPACE_DIR / (output_stem + ".shp")),
        "distance": dict(DEFAULT_DISTANCE),
    }


def stringify(value):
    """引數值轉成純標量字串（dict/list 走 JSON——純資料契約）。"""
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, bool) or value is None:
        return str(value)
    return value if isinstance(value, (str, int, float)) else str(value)
