# -*- coding: utf-8 -*-
"""MCP tool 入口的工作區路徑邊界（KF-023）。

2026-10-15 真機實測：MCP 的 read_state / propose_change / confirm_commit
走的是「模板 codegen → ArcMap 子行程」鏈，不經 adapter 的
ensure_legacy_mxd_path，因此 project_path 與 change_spec 內的路徑此前完全
不受 ARCGIS_WORKSPACE_ROOT 約束（同日在 adapter 鏈補的同名檢查覆蓋不到
這條鏈）。本模組在 tool 入口單點把關，policy 邏輯仍用唯一來源
arcgis_automation.workspace_paths。

從 server.py 拆出維持 300 行上限（ARCH.md §11 / KF-001）。
"""
from __future__ import annotations

from typing import Any

from arcgis_automation.workspace_paths import (
    WorkspaceBoundaryError,
    ensure_path_within_workspace,
)

# change_spec 內會落地寫檔/讀檔的欄位 → 邊界角色。
# 刻意不接線的欄位（symbology_layer_file 唯讀樣式檔，以及 ARCGIS_PREVIEW_DIR
# 等六個環境 consumer）屬 KF-015/D-018 後續追蹤範圍。
#
# table_path：模板 codegen 的 add_xy_table 用 table_path（不是 adapter 鏈的
# data_path），且輸出寫到 os.path.dirname(table_path)/_xy_converted——不檢查
# 就是「輸出落地在政策根之外」的寫入漏洞（2026-10-15 複查發現，與 data_path
# 同等對待）。
#
# output_dir：2026-10-16 獨立審查（Claude review）實證的漏網欄位。本輪讓
# script_helpers._add_xy_table 讀 change_spec["output_dir"] 作為 shapefile
# 輸出路徑（並 os.makedirs 建立），adapter 鏈的 arcpy_legacy_xy_table.py 亦同；
# 但兩份 SPEC_PATH_KEYS 都沒有這個鍵，等於
# `{"action":"add_xy_table","table_path":<根內>,"output_dir":"C:\\evil"}`
# 可把產物寫到政策根外而不觸發任何檢查。屬本輪自傷，已補。
SPEC_PATH_KEYS = (
    ("output_path", "output_path"),
    ("data_path", "input_path"),
    ("table_path", "input_path"),
    ("output_dir", "output_path"),
    ("_arcgis_bridge_xy_output_dir", "output_path"),
)


def boundary_error(exc: WorkspaceBoundaryError) -> dict[str, Any]:
    """把 WorkspaceBoundaryError 轉成 MCP 友善的結構化錯誤（形狀同 _file_not_found）。"""
    return {
        "status": "error",
        "error": {
            "type": "WorkspaceBoundaryError",
            "reason": exc.reason,
            "role": exc.role,
            "path": exc.path,
            "message": exc.message,
        },
    }


def guard_workspace_boundary(
    project_path: str | None = None,
    change_spec: dict[str, Any] | None = None,
    preview_path: str | None = None,
) -> dict[str, Any] | None:
    """違反邊界時回傳結構化錯誤 dict；通過時回傳 None。

    預設拒絕（fail closed）：ARCGIS_WORKSPACE_ROOT 未設定時一律拒絕，
    不因為「檢查不到根目錄」而放行。

    preview_path 是 propose_change 的直接 tool 參數，且 ExportToPNG 會真的
    往它寫檔；此前守衛只查 project_path 與 change_spec，根外 preview_path
    會把 PNG 落到政策根外（2026-10-16 獨立審查提出，同屬 KF-015/D-018
    殘留範圍，但屬可直接收掉的寫入目標）。
    """
    try:
        if project_path:
            ensure_path_within_workspace(project_path, role="project_path")
        if preview_path:
            ensure_path_within_workspace(preview_path, role="output_path")
        if isinstance(change_spec, dict):
            for key, role in SPEC_PATH_KEYS:
                value = change_spec.get(key)
                if value:
                    ensure_path_within_workspace(value, role=role)
    except WorkspaceBoundaryError as exc:
        return boundary_error(exc)
    return None
