import sys
import zipfile

from real_flow_cli import main


def test_cli_diagnostics_mode_does_not_require_project_or_llm(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["real_flow_cli.py", "--diagnostics", str(tmp_path)])
    assert main() == 0
    assert (tmp_path / "arcgis-automation-diagnostics.zip").is_file()
    with zipfile.ZipFile(tmp_path / "arcgis-automation-diagnostics.zip") as archive:
        assert "diagnostics.json" in archive.namelist()
    assert "診斷包" in capsys.readouterr().out
