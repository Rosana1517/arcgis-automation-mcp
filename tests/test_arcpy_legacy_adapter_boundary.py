# -*- coding: utf-8 -*-
"""KF-023：MCP 鏈（legacy adapter）change_spec 路徑邊界迴歸。

背景（2026-10-15 安全官審查 M-1）：`project_path` 側早由
`ensure_legacy_mxd_path` → `ensure_path_within_workspace` 把關，但
change_spec 內會落地寫檔/讀檔的欄位（output_path / data_path /
_arcgis_bridge_xy_output_dir）沒有任何邊界檢查——LLM 驅動的 change_spec
可以把輸出指到工作區外任意路徑。修復：`arcpy_legacy_adapter` 的兩個公開
進入點（propose_change / confirm_commit）在取用前呼叫
`_ensure_change_spec_paths`。

這裡釘住三件事：
1. 越界 output_path / data_path / xy 輸出目錄 → WorkspaceBoundaryError。
2. 拒絕發生在任何 arcpy 呼叫與任何寫檔之前（宣告期就擋）。
3. 合法路徑（政策根內）不受影響。
"""
from __future__ import annotations

import pytest

from arcgis_automation.adapters.arcpy_legacy_adapter import ArcMapLegacyAdapter
from arcgis_automation.workspace_paths import WorkspaceBoundaryError

from tests.test_arcpy_legacy_adapter import _make_fake_arcpy

OUTSIDE = r"C:\Windows\System32\escape"


def _adapter(layers=("roads",)):
    fake_arcpy, fake_mapping, _, _ = _make_fake_arcpy(list(layers))
    return ArcMapLegacyAdapter(arcpy_module=fake_arcpy), fake_mapping


def test_propose_change_rejects_output_path_outside_workspace(tmp_path):
    adapter, fake_mapping = _adapter()
    with pytest.raises(WorkspaceBoundaryError):
        adapter.propose_change(
            str(tmp_path / "a.mxd"),
            {"action": "export_layout", "output_path": OUTSIDE + ".pdf"},
            str(tmp_path / "p.png"),
        )
    # 宣告期就擋：arcpy 未被觸碰
    fake_mapping.MapDocument.assert_not_called()


def test_confirm_commit_rejects_output_path_outside_workspace(tmp_path):
    adapter, fake_mapping = _adapter()
    target = tmp_path / "a.mxd"
    target.write_bytes(b"original")
    with pytest.raises(WorkspaceBoundaryError):
        adapter.confirm_commit(
            str(target),
            {"action": "export_layout", "output_path": OUTSIDE + ".pdf"},
        )
    # 原始檔內容不得被動到（拒絕早於任何寫入/備份）
    assert target.read_bytes() == b"original"
    fake_mapping.MapDocument.assert_not_called()


def test_propose_change_rejects_data_path_outside_workspace(tmp_path):
    adapter, _ = _adapter()
    with pytest.raises(WorkspaceBoundaryError):
        adapter.propose_change(
            str(tmp_path / "a.mxd"),
            {"action": "add_layer", "data_path": OUTSIDE + ".shp"},
            str(tmp_path / "p.png"),
        )


def test_propose_change_rejects_xy_output_dir_outside_workspace(tmp_path):
    adapter, _ = _adapter()
    with pytest.raises(WorkspaceBoundaryError):
        adapter.propose_change(
            str(tmp_path / "a.mxd"),
            {"action": "add_xy_table", "data_path": str(tmp_path / "t.csv"),
             "_arcgis_bridge_xy_output_dir": OUTSIDE},
            str(tmp_path / "p.png"),
        )


def test_propose_change_rejects_table_path_outside_workspace(tmp_path):
    """模板 codegen 鏈的 add_xy_table 用 table_path，兩份清單必須同步覆蓋。"""
    adapter, _ = _adapter()
    with pytest.raises(WorkspaceBoundaryError):
        adapter.propose_change(
            str(tmp_path / "a.mxd"),
            {"action": "add_xy_table", "table_path": OUTSIDE + ".xls",
             "x_field": "x", "y_field": "y"},
            str(tmp_path / "p.png"),
        )


def test_propose_change_rejects_output_dir_outside_workspace(tmp_path):
    """output_dir 是 shapefile 落點（2026-10-16 獨立審查實證的漏網欄位）。

    兩條鏈的 add_xy_table 都讀 change_spec["output_dir"] 作為輸出目錄，
    但兩份 SPEC_PATH_KEYS 原本都沒有這個鍵。屬本輪自傷，已補鍵並以
    兩側測試釘死（本檔測 adapter 鏈，test_server_boundary.py 測模板鏈）。
    """
    adapter, _ = _adapter()
    with pytest.raises(WorkspaceBoundaryError):
        adapter.propose_change(
            str(tmp_path / "a.mxd"),
            {"action": "add_xy_table", "table_path": str(tmp_path / "t.xls"),
             "output_dir": OUTSIDE, "x_field": "x", "y_field": "y"},
            str(tmp_path / "p.png"),
        )


def test_boundary_rejection_happens_before_extension_validation(tmp_path):
    """越界 + 不支援副檔名時，先報邊界（位置政策優先於格式驗證）。"""
    adapter, _ = _adapter()
    with pytest.raises(WorkspaceBoundaryError):
        adapter.propose_change(
            str(tmp_path / "a.mxd"),
            {"action": "export_layout", "output_path": OUTSIDE + ".bmp"},
            str(tmp_path / "p.png"),
        )


def test_inside_workspace_paths_still_pass(tmp_path):
    adapter, fake_mapping = _adapter()
    result = adapter.propose_change(
        str(tmp_path / "a.mxd"),
        {"action": "export_layout", "output_path": str(tmp_path / "ok.pdf")},
        str(tmp_path / "p.png"),
    )
    assert result["success"] is True
    fake_mapping.ExportToPNG.assert_called_once()
