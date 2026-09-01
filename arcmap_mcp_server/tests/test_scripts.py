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


def test_build_read_state_code_embeds_project_path():
    project_path = r"C:\proj\大寮.mxd"
    code = scripts.build_read_state_code(project_path)
    assert "大寮.mxd" in code
    compile(code, "<read_state>", "exec")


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


def test_build_raw_arcpy_code_wraps_user_code():
    user = 'set_result({"ok": True})'
    code = scripts.build_raw_arcpy_code(user)
    assert "user_code" in code
    compile(code, "<raw>", "exec")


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
