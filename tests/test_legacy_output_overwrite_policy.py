from pathlib import Path


SOURCE = Path("src/arcgis_automation/adapters/arcpy_legacy_geoprocessing.py").read_text(
    encoding="utf-8"
)
DATA_SOURCE = Path("src/arcgis_automation/adapters/arcpy_legacy_data_sources.py").read_text(
    encoding="utf-8"
)


def test_legacy_geoprocessing_checks_existing_outputs_and_disables_overwrite():
    assert "def _assert_output_available" in SOURCE
    assert "輸出已存在，拒絕覆寫" in SOURCE
    assert "self._arcpy.env.overwriteOutput = False" in SOURCE
    assert "self._arcpy.env.overwriteOutput = True" not in SOURCE


def test_legacy_xy_output_does_not_enable_global_overwrite():
    assert "arcpy_module.env.overwriteOutput = False" in DATA_SOURCE
    assert "arcpy_module.env.overwriteOutput = True" not in DATA_SOURCE
