"""KF-024：GP 動作的 propose 必須不落地正式輸出（核准閘可用性）。

2026-10-16 修復。修復前 legacy `propose_change` 對 buffer/clip/intersection
直接寫正式 output_path，導致同 spec 的 propose→commit 在 commit 撞
ERROR 000725（輸出已存在）——核准閘「先提議再提交」對這些動作實務上不可用，
且違反 SPEC S2「提交不可覆寫既有輸出」。修復後 propose 導向正式輸出的
`_arcgis_preview` 姊妹目錄。
"""
from __future__ import annotations

from arcmap_mcp_server.script_actions import (
    _build_buffer_code,
    _build_clip_code,
    _build_intersection_code,
    _gp_output_assign,
)
from arcmap_mcp_server.script_helpers import _ADD_LYR_SOURCE_HELPERS

OUT = r"C:\work\out\result.shp"


def _spec_for(action: str) -> dict:
    base = {"action": action, "output_path": OUT}
    if action == "buffer":
        base.update({"input_layer": "poly_a", "distance": "100 Meters"})
    elif action == "clip":
        base.update({"input_features": "poly_a", "clip_features": "poly_b"})
    elif action == "intersection":
        base.update({"input_features": "poly_a", "join_features": "poly_b"})
    return base


BUILDERS = {"buffer": _build_buffer_code, "clip": _build_clip_code,
            "intersection": _build_intersection_code}


def test_propose_redirects_gp_output_to_preview_sibling():
    """propose 模式的 GP 輸出必須導向 _arcgis_preview 姊妹目錄。"""
    line = _gp_output_assign(_spec_for("buffer"), commit=False)
    assert "_gp_preview_output" in line
    assert 'change_spec["output_path"]' in line


def test_commit_uses_formal_output_path():
    """commit 模式必須寫正式 output_path。"""
    line = _gp_output_assign(_spec_for("buffer"), commit=True)
    assert line == 'output_path = change_spec["output_path"]'
    assert "_gp_preview_output" not in line


def test_helper_is_embedded_in_generated_script():
    """_gp_preview_output 必須進 ${helpers}，否則產生的腳本 NameError。"""
    assert "def _gp_preview_output(" in _ADD_LYR_SOURCE_HELPERS
    assert "Delete_management" in _ADD_LYR_SOURCE_HELPERS


def test_generated_propose_script_calls_preview_helper():
    for action, builder in BUILDERS.items():
        code = builder(_spec_for(action), commit=False)
        assert "_gp_preview_output(arcpy" in code, action
        assert "_arcgis_preview" not in code, "路徑由 helper 在執行時算，不寫死"


def test_generated_commit_script_writes_formal_path():
    for action, builder in BUILDERS.items():
        code = builder(_spec_for(action), commit=True)
        assert 'output_path = change_spec["output_path"]' in code, action
        assert "_gp_preview_output" not in code, action


def test_propose_and_commit_differ_only_in_output_assignment():
    """propose 與 commit 的腳本差異只應落在輸出路徑那一行。"""
    for action, builder in BUILDERS.items():
        spec = _spec_for(action)
        propose = builder(spec, commit=False)
        commit = builder(spec, commit=True)
        assert propose != commit, action
        # 其餘動作邏輯（GP 呼叫、圖層加入、summary）必須一致
        for marker in ("arcpy.analysis.", "AddLayer", "summary_parts.append"):
            assert marker in propose and marker in commit, (action, marker)
