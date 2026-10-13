import json
from pathlib import Path

import pytest

from generate_mcp_config import build_config


def test_build_config_uses_install_root(tmp_path: Path) -> None:
    config = build_config(tmp_path)
    server = config["mcpServers"]["arcmap"]
    assert server["command"] == str((tmp_path / ".venv-mcp" / "Scripts" / "python.exe").resolve())
    assert server["args"] == [str((tmp_path / "arcmap_mcp_server" / "server.py").resolve())]
    assert server["env"]["ARCMAP_ALLOW_RAW_ARCPY"] == "0"


def test_build_config_supports_explicit_python(tmp_path: Path) -> None:
    custom = tmp_path / "python.exe"
    assert build_config(tmp_path, custom)["mcpServers"]["arcmap"]["command"] == str(custom.resolve())


def test_generated_json_is_valid(tmp_path: Path) -> None:
    config = build_config(tmp_path)
    json.dumps(config)
