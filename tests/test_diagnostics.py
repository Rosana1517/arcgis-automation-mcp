import json
import zipfile

from arcmap_mcp_server.diagnostics import collect_diagnostics


def test_diagnostics_redacts_secrets_and_creates_zip(tmp_path, monkeypatch):
    monkeypatch.setenv("ARCGIS_XY_STAGING_DIR", "C:\\safe\\staging")
    monkeypatch.setenv("OPENAI_API_KEY", "must-not-appear")
    path = collect_diagnostics(tmp_path)
    with zipfile.ZipFile(path) as archive:
        payload = json.loads(archive.read("diagnostics.json"))
    assert payload["application_version"]
    assert "must-not-appear" not in json.dumps(payload)
    assert payload["environment"]["ARCGIS_XY_STAGING_DIR"] == "C:\\safe\\staging"


def test_diagnostics_includes_audit_log_without_secrets(tmp_path):
    audit = tmp_path / "audit.log"
    audit.write_text("status=success", encoding="utf-8")
    path = collect_diagnostics(tmp_path / "out", audit_log=audit)
    with zipfile.ZipFile(path) as archive:
        assert archive.read("audit.log") == b"status=success"


def test_diagnostics_can_include_arcmap_summary(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "arcmap_mcp_server.diagnostics._arcmap_summary",
        lambda: {"status": "success", "health": {"version": "10.4.1", "is_licensed": True}},
    )
    path = collect_diagnostics(tmp_path / "out", include_arcmap=True)
    with zipfile.ZipFile(path) as archive:
        payload = json.loads(archive.read("diagnostics.json"))
    assert payload["arcmap"]["health"]["version"] == "10.4.1"
