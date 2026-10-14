"""產生與安裝位置無關的本機 MCP 設定。

此工具只寫入使用者明確指定的輸出檔，預設拒絕覆寫既有檔案。
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def build_config(project_root: Path, python_path: Path | None = None) -> dict:
    root = project_root.resolve()
    python = (python_path or (root / ".venv-mcp" / "Scripts" / "python.exe")).resolve()
    server = (root / "arcmap_mcp_server" / "server.py").resolve()
    return {
        "mcpServers": {
            "arcmap": {
                "command": str(python),
                "args": [str(server)],
                "env": {"ARCMAP_ALLOW_RAW_ARCPY": "0"},
            }
        }
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="產生 ArcMap MCP 本機設定檔")
    parser.add_argument("project_root", type=Path, help="專案安裝根目錄")
    parser.add_argument("--python", type=Path, help="覆寫 MCP Python 直譯器路徑")
    parser.add_argument("--output", type=Path, required=True, help="輸出 JSON 路徑")
    parser.add_argument("--force", action="store_true", help="允許覆寫既有輸出檔")
    args = parser.parse_args()
    output = args.output.resolve()
    if output.exists() and not args.force:
        parser.error("輸出檔已存在；請改用其他路徑或明確指定 --force")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(build_config(args.project_root, args.python), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
