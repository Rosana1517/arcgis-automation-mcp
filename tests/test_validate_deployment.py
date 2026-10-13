import validate_deployment


def test_deployment_checks_pass_with_configured_staging(tmp_path, monkeypatch):
    monkeypatch.setenv("ARCGIS_XY_STAGING_DIR", str(tmp_path))
    monkeypatch.setenv("ARCMAP_ALLOW_RAW_ARCPY", "0")
    results = {item["name"]: item for item in validate_deployment.checks()}
    assert results["xy_staging"]["status"] == "pass"
    assert results["raw_arcpy_default_off"]["status"] == "pass"
    assert results["packaging_manifest"]["status"] == "pass"
    assert results["openpyxl_runtime"]["status"] == "pass"
    assert results["acceptance_checklist"]["status"] == "pass"
    assert results["commercial_status"]["status"] == "pass"


def test_deployment_checks_fail_without_staging(monkeypatch):
    monkeypatch.delenv("ARCGIS_XY_STAGING_DIR", raising=False)
    assert any(item["status"] == "fail" for item in validate_deployment.checks())
