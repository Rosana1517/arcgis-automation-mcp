from pathlib import Path


LEGACY = Path("src/arcgis_automation/adapters/arcpy_legacy_adapter.py").read_text(
    encoding="utf-8"
)
SCRIPTS = Path("arcmap_mcp_server/scripts.py").read_text(encoding="utf-8")


def test_legacy_export_preview_redirects_to_preview_path():
    assert 'apply_spec["output_path"] = preview_path' in LEGACY
    assert 'change_spec.get("action") != "export_layout"' in LEGACY


def test_mcp_export_preview_requires_and_uses_preview_path():
    assert 'raise ValueError("export_layout preview requires an isolated preview_path")' in SCRIPTS
    assert "output_path = preview_path" in SCRIPTS
