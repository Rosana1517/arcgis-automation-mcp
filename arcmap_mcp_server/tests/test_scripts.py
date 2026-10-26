"""arcmap_mcp_server scripts.py 的單元測試（不含真實 ArcMap Python）。"""
from __future__ import annotations

import json

from arcmap_mcp_server import scripts

# ── scripts.py 的腳本產生 ──────────────────────────────────────────────────────

def test_build_ping_code_returns_compilable_string():
    code = scripts.build_ping_code()
    assert "set_result" in code
    compile(code, "<ping>", "exec")


def test_build_arcpy_health_code_references_arcpy():
    code = scripts.build_arcpy_health_code()
    assert "arcpy.ProductInfo" in code
    assert "ProductInfo" in code


def test_build_detect_arcmap_python_code_returns_version_info():
    code = scripts.build_detect_arcmap_python_code()
    assert "sys.executable" in code
    assert "has_arcpy" in code
    assert "has_mapping" in code


def test_layout_action_code_guards_param_apply_when_element_not_found():
    """版面元素找不到（params 非空）時不得 NameError: name '_element' is not defined
    ——套 params 前要有 if _found: 守衛。2026-09-07 真機實證：blank_seed 版面沒有
    legend/北針/比例尺，原本無條件跑 setattr(_element,...) 會炸。"""
    for action in ("set_legend", "set_north_arrow", "set_scale_bar"):
        spec = {"action": action, "_mxd_path": r"C:\x.mxd", "params": {"x": 5}}
        code = scripts.build_propose_change_code(spec, r"C:\p.png")
        compile(code, "<layout>", "exec")
        assert "if _found:" in code


def test_build_read_state_code_embeds_project_path():
    import json

    project_path = r"C:\proj\大寮.mxd"
    code = scripts.build_read_state_code(project_path)
    # 中文路徑以 ensure_ascii 的 \uXXXX 轉義嵌入（2026-09-07 真機修復：直接寫中文
    # 位元組會讓 ArcMap Py2.7 收到亂碼 → Invalid MXD filename）。整段腳本須純 ASCII。
    code.encode("ascii")
    compile(code, "<read_state>", "exec")
    # 嵌入的字面值 json 解碼後應還原成原始路徑（runner 注入 unicode_literals 使其生效）
    assert json.loads(scripts._safe_repr(project_path)) == project_path


def test_build_list_layers_detailed_code_includes_fields_option():
    code_with = scripts.build_list_layers_detailed_code(r"C:\a.mxd", True)
    code_without = scripts.build_list_layers_detailed_code(r"C:\a.mxd", False)
    assert "INCLUDE_FIELDS" in code_with
    assert "INCLUDE_FIELDS" in code_without
    compile(code_with, "<layers>", "exec")


def test_build_list_layers_detailed_code_is_python_2_compatible():
    """Python 2.7 不支援 type hints 和 f-string；腳本本身不可含有這兩樣東西。"""
    code = scripts.build_list_layers_detailed_code(r"C:\a.mxd", False)
    assert "f\"" not in code
    assert "f'" not in code
    assert "typing" not in code


def test_build_propose_change_code_returns_compilable():
    spec = {"action": "add_layer", "data_path": r"C:\data.shp"}
    code = scripts.build_propose_change_code(spec, "")
    compile(code, "<propose>", "exec")


def test_build_confirm_commit_code_returns_compilable():
    spec = {"action": "add_layer", "data_path": r"C:\data.shp", "_mxd_path": r"C:\a.mxd"}
    code = scripts.build_confirm_commit_code(spec)
    assert "saveACopy" in code
    compile(code, "<confirm>", "exec")


def test_build_confirm_commit_code_disables_relative_paths():
    """2026-10-23 真機實證：saveACopy 到暫存目錄時 ArcMap 按暫存檔位置重算相對
    路徑，rename 回原位後圖層 dataSource 全被污染（每輪開+存累加一層
    ..\\..\\Desktop\\Project 2），後續 GP action 即 ERROR 000732。產品路徑必須
    在保存前關閉相對路徑儲存——tests/realmachine_*.py 驗收腳本早已一律如此。"""
    spec = {"action": "add_layer", "data_path": r"C:\data.shp", "_mxd_path": r"C:\a.mxd"}
    code = scripts.build_confirm_commit_code(spec)
    assert "mxd.relativePaths = False" in code
    compile(code, "<confirm>", "exec")


def test_safe_repr_produces_valid_json_string():
    obj = {"action": "add_layer", "data_path": "C:\\foo"}
    result = scripts._safe_repr(obj)
    parsed = json.loads(result)
    assert parsed == obj


def test_safe_repr_escapes_special_characters():
    obj = {"path": "C:\\新\\foo.txt"}
    result = scripts._safe_repr(obj)
    assert json.loads(result) == obj


def test_add_layer_source_helper_accepts_lyr():
    code = scripts._ADD_LYR_SOURCE_HELPERS
    assert "def _resolve_add_layer_source" in code
    assert '.lyr"' in code or '.lyr)' in code


def test_add_layer_source_helper_accepts_lyrx():
    code = scripts._ADD_LYR_SOURCE_HELPERS
    assert '.lyrx' in code


def test_build_propose_change_code_exports_jpeg_and_tiff(tmp_path):
    """2026-08-29：export_layout 支援 .jpg/.jpeg/.tiff/.tif，generated code 要包含這幾個分流。"""
    code = scripts.build_propose_change_code(
        {"action": "export_layout", "output_path": "C:\\out\\d.jpg"}, ""
    )
    compile(code, "<propose>", "exec")
    assert "ExportToJPEG" in code
    assert "ExportToTIFF" in code
    assert 'ext == ".jpg"' in code or 'ext in (".jpg", ".jpeg")' in code


def test_xy_table_helper_mentions_make_xy_event_layer():
    code = scripts._ADD_LYR_SOURCE_HELPERS
    assert "MakeXYEventLayer_management" in code


# ── GP action code static checks ──────────────────────────────────────────────

def test_buffer_code_embeds_analysis_buffer_and_add_layer():
    spec = {
        "action": "buffer",
        "input_layer": "roads",
        "output_path": r"C:\out\buffer.shp",
        "distance": "500 Meters",
    }
    code = scripts.build_propose_change_code(spec, "")
    compile(code, "<buffer>", "exec")
    assert "analysis.Buffer" in code
    assert "ListLayers" in code
    assert "AddLayer" in code


def test_clip_code_embeds_analysis_clip_and_add_layer():
    spec = {
        "action": "clip",
        "input_features": "polyA",
        "clip_features": "polyB",
        "output_path": r"C:\out\clip.shp",
    }
    code = scripts.build_propose_change_code(spec, "")
    compile(code, "<clip>", "exec")
    assert "analysis.Clip" in code
    assert "ListLayers" in code
    assert "AddLayer" in code


def test_intersection_code_embeds_analysis_intersect_and_add_layer():
    spec = {
        "action": "intersection",
        "input_features": "polyA",
        "join_features": "polyB",
        "output_path": r"C:\out\intersect.shp",
    }
    code = scripts.build_propose_change_code(spec, "")
    compile(code, "<intersect>", "exec")
    assert "analysis.Intersect" in code
    assert "ListLayers" in code
    assert "AddLayer" in code


def test_confirm_commit_code_for_gp_actions_compiles():
    """confirm_commit 的 GP action（buffer/clip/intersection）產生出來的腳本須 compile 通過。"""
    for action in ("buffer", "clip", "intersection"):
        spec = {
            "action": action,
            "output_path": r"C:\out\result.shp",
            "_mxd_path": r"C:\proj\x.mxd",
        }
        if action == "buffer":
            spec.update({"input_layer": "roads", "distance": "100 Meters"})
        else:
            spec.update({"input_features": "a", "join_features": "b"})
        code = scripts.build_confirm_commit_code(spec)
        compile(code, "<commit_%s>" % action, "exec")


def test_gp_action_code_is_python_2_compatible():
    """GP action 產生的腳本須不含 Python 3 專屬語法（f-string、type hints）。"""
    import re
    # 真正的 f-string：f"..." 或 f'...'，f 前面必須是 word boundary（字首），
    # 排除 ".pdf"、".tif"、".jpeg" 等正常字串裡 f 在引號內部的假陽性。
    _FSTRING_RE = re.compile(r"\bf\"[^\"]*\"|\bf\'[^\']*\'")
    for action in ("buffer", "clip", "intersection"):
        spec = {
            "action": action,
            "output_path": r"C:\out\r.shp",
            "input_layer": "a",
            "distance": "10",
        }
        code = scripts.build_propose_change_code(spec, "")
        assert not _FSTRING_RE.search(code), "%s code contains f-string" % action
        assert "typing" not in code, "%s code imports typing" % action


def test_build_propose_change_code_unknown_action_raises_valueerror():
    spec = {"action": "nonexistent_action", "data_path": r"C:\x.shp"}
    code = scripts.build_propose_change_code(spec, "")
    compile(code, "<unknown>", "exec")
    assert "unknown action" in code
