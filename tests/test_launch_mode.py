from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_formal_launchers_do_not_force_test_mode():
    for name in ("啟動 ArcGIS 自動化操控.bat", "run_full_flow.bat"):
        content = (ROOT / name).read_text(encoding="utf-8")
        assert 'set "ARCGIS_TEST_MODE=1"' not in content


def test_mcp_config_declares_arcmap_server_with_raw_disabled():
    import json

    config = json.loads((ROOT / ".mcp.json").read_text(encoding="utf-8"))
    server = config["mcpServers"]["arcmap"]
    assert server["command"].endswith(".venv-mcp\\Scripts\\python.exe")
    assert server["env"]["ARCMAP_ALLOW_RAW_ARCPY"] == "0"
