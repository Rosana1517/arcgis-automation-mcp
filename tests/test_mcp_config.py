"""MCP 設定契約測試：防止文件、設定與實際入口漂移。"""
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def test_local_mcp_config_points_to_existing_server_and_python() -> None:
    config = _load(ROOT / ".mcp.json")["mcpServers"]["arcmap"]
    command, server = Path(config["command"]), Path(config["args"][0])
    assert command.exists() and command.name == "python.exe"
    assert server == (ROOT / "arcmap_mcp_server" / "server.py").resolve()
    assert config["env"]["ARCMAP_ALLOW_RAW_ARCPY"] == "0"


def test_example_configs_have_same_server_contract() -> None:
    for path in (ROOT / "arcmap_mcp_server" / "examples").glob("*-mcp-config*.json"):
        config = _load(path)["mcpServers"]["arcmap"]
        assert config["command"]
        assert config["args"][-1].endswith("arcmap_mcp_server\\server.py")
        assert config["env"]["ARCMAP_ALLOW_RAW_ARCPY"] == "0"
