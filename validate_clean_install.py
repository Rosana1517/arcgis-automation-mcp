"""驗證一個已準備好的安裝根目錄是否具備啟動 MCP 的必要檔案。"""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def validate(root: Path, config_path: Path) -> dict:
    root = root.resolve()
    config = json.loads(config_path.read_text(encoding="utf-8"))
    server = config["mcpServers"]["arcmap"]
    python_path = Path(server["command"])
    server_path = Path(server["args"][0])
    checks = [
        {"name": "python", "ok": python_path.is_file(), "path": str(python_path)},
        {"name": "server", "ok": server_path.is_file(), "path": str(server_path)},
        {"name": "root_match", "ok": str(root).lower() in str(server_path).lower(), "path": str(root)},
        {"name": "raw_arcpy_default_off", "ok": server.get("env", {}).get("ARCMAP_ALLOW_RAW_ARCPY") != "1", "path": "ARCMAP_ALLOW_RAW_ARCPY"},
    ]
    return {"ready": all(item["ok"] for item in checks), "checks": checks}


def main() -> int:
    parser = argparse.ArgumentParser(description="驗證乾淨安裝根目錄的 ArcMap MCP 啟動前置條件")
    parser.add_argument("root", type=Path)
    parser.add_argument("--config", type=Path, required=True)
    args = parser.parse_args()
    report = validate(args.root, args.config)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ready"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
