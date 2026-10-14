from pathlib import Path


SOURCE = Path("src/arcgis_automation/adapters/arcpy_legacy_geoprocessing.py").read_text(
    encoding="utf-8"
)
DATA_SOURCE = Path("src/arcgis_automation/adapters/arcpy_legacy_data_sources.py").read_text(
    encoding="utf-8"
)
# KF-001 拆檔：add_xy_table 的 overwriteOutput 防護已隨程式碼搬到 arcpy_legacy_xy_table.py，
# 這裡一併納入來源文字檢查，避免政策測試漏掃搬移後的模組。
XY_SOURCE = Path("src/arcgis_automation/adapters/arcpy_legacy_xy_table.py").read_text(
    encoding="utf-8"
)


def test_legacy_geoprocessing_checks_existing_outputs_and_disables_overwrite():
    assert "def _assert_output_available" in SOURCE
    assert "輸出已存在，拒絕覆寫" in SOURCE
    assert "self._arcpy.env.overwriteOutput = False" in SOURCE
    assert "self._arcpy.env.overwriteOutput = True" not in SOURCE


def test_legacy_xy_output_does_not_enable_global_overwrite():
    assert "arcpy_module.env.overwriteOutput = False" in XY_SOURCE
    assert "arcpy_module.env.overwriteOutput = True" not in XY_SOURCE
