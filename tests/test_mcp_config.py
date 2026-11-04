"""MCP 設定契約測試：防止文件、設定與實際入口漂移。"""
import json
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def test_local_mcp_config_points_to_existing_server_and_python() -> None:
    config = _load(ROOT / ".mcp.json")["mcpServers"]["arcmap"]
    command, server = Path(config["command"]), Path(config["args"][0])
    # `.mcp.json` 是「本機專屬」設定：command/args 皆為該開發機的絕對路徑。
    # 在非該機器（例如 CI）上這些路徑不存在，本測試無從驗證「本機 wiring 正確」。
    # 可攜的 server/env 契約另由 test_example_configs_have_same_server_contract 覆蓋。
    # 比照 KF-009 的環境可用性 skip：前置（command 存在＝就在該機器）不成立就 skip，
    # 開發機照常斷言。
    if not command.exists():
        pytest.skip(".mcp.json command 指向本機專屬直譯器路徑，此機器上不存在（例如 CI）")
    assert command.exists() and command.name == "python.exe"
    assert server == (ROOT / "arcmap_mcp_server" / "server.py").resolve()
    assert config["env"]["ARCMAP_ALLOW_RAW_ARCPY"] == "0"


def test_example_configs_have_same_server_contract() -> None:
    for path in (ROOT / "arcmap_mcp_server" / "examples").glob("*-mcp-config*.json"):
        config = _load(path)["mcpServers"]["arcmap"]
        assert config["command"]
        assert config["args"][-1].endswith("arcmap_mcp_server\\server.py")
        assert config["env"]["ARCMAP_ALLOW_RAW_ARCPY"] == "0"
