# -*- coding: utf-8 -*-
"""legacy adapter 的 change_spec 路徑邊界（KF-023）。

從 arcpy_legacy_adapter.py 拆出維持 300 行上限（ARCH.md §11 / KF-001）。

⚠️ Python 2/3 相容語法（不用 f-string、型別註解、pathlib）——會被跑在
ArcMap 內建 Python 2.7 的 worker 匯入。
"""
from arcgis_automation.workspace_paths import ensure_path_within_workspace

# change_spec 內會落地寫檔/讀檔的欄位 → 邊界角色。project_path 由
# ensure_legacy_mxd_path 把關（arcpy_adapter_utils.py:122）；刻意不接線的
# 欄位（_preview_output_path / preview_path 等暫存檔、symbology_layer_file
# 唯讀樣式檔、ARCGIS_PREVIEW_DIR 等六個環境 consumer）屬 KF-015/D-018 後續
# 追蹤範圍，如實記錄不假裝已覆蓋。
#
# table_path：adapter 鏈的 add_xy_table 走 data_path，模板 codegen 鏈走
# table_path——兩者同源（輸出寫到 dirname(table_path)/_xy_converted），
# 這份清單與 server_boundary.py 保持同步。
SPEC_PATH_KEYS = (
    ("output_path", "output_path"),
    ("data_path", "input_path"),
    ("table_path", "input_path"),
    ("_arcgis_bridge_xy_output_dir", "output_path"),
)


def ensure_change_spec_paths(change_spec):
    """對 change_spec 中的路徑欄位跑工作區邊界；違規拋 WorkspaceBoundaryError。"""
    if not isinstance(change_spec, dict):
        return
    for key, role in SPEC_PATH_KEYS:
        value = change_spec.get(key)
        if value:
            ensure_path_within_workspace(value, role=role)
