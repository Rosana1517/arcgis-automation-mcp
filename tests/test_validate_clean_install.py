import json
from pathlib import Path

from generate_mcp_config import build_config
from validate_clean_install import validate


def test_clean_install_simulation_passes(tmp_path: Path) -> None:
    (tmp_path / ".venv-mcp" / "Scripts").mkdir(parents=True)
    (tmp_path / ".venv-mcp" / "Scripts" / "python.exe").write_bytes(b"test")
    (tmp_path / "arcmap_mcp_server").mkdir()
    (tmp_path / "arcmap_mcp_server" / "server.py").write_text("# test\n", encoding="utf-8")
    config_path = tmp_path / "mcp.json"
    config_path.write_text(json.dumps(build_config(tmp_path)), encoding="utf-8")
    report = validate(tmp_path, config_path)
    assert report["ready"] is True


def test_clean_install_rejects_raw_arcpy(tmp_path: Path) -> None:
    (tmp_path / ".venv-mcp" / "Scripts").mkdir(parents=True)
    (tmp_path / ".venv-mcp" / "Scripts" / "python.exe").write_bytes(b"test")
    (tmp_path / "arcmap_mcp_server").mkdir()
    (tmp_path / "arcmap_mcp_server" / "server.py").write_text("# test\n", encoding="utf-8")
    config_path = tmp_path / "mcp.json"
    config = build_config(tmp_path)
    config["mcpServers"]["arcmap"]["env"]["ARCMAP_ALLOW_RAW_ARCPY"] = "1"
    config_path.write_text(json.dumps(config), encoding="utf-8")
    report = validate(tmp_path, config_path)
    assert report["ready"] is False
