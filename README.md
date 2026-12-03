# arcgis-automation-mcp

**Let AI agents drive ArcMap 10.x and ArcGIS Pro safely, through MCP.**

[繁體中文說明](#繁體中文) · License: [AGPL-3.0](LICENSE)

Many government agencies and planning/engineering consultancies still produce statutory map deliverables on **ArcMap 10.3 / 10.4.1**, which no modern AI tooling supports. This project is a [Model Context Protocol](https://modelcontextprotocol.io) server plus automation core that lets Claude, Cursor, Codex and other MCP clients read and modify `.mxd` / `.aprx` projects, without ever writing to a map unless a human approves.

## Key ideas

- **Guarded write flow**: `read_state` → `propose_change` (returns a preview/diff, writes nothing) → `confirm_commit` (writes, after a `.mxd.bak` backup). There is no arbitrary-ArcPy tool. Only whitelisted actions and versioned workflows run.
- **Out-of-process ArcPy**: the MCP server never imports `arcpy`. Generated scripts run inside ArcMap's own Python (2.7) or ArcGIS Pro's Python as a subprocess, so a Python 3.10+ MCP host can drive a Python 2.7 GIS stack.
- **Engine router**: detects ArcGIS Pro / ArcMap installs automatically. A QGIS engine is available for machines without an ArcGIS license.
- **Audit and rollback**: every job and agent step is logged; failed `.mxd` writes are restored.

## MCP tools

| Tool | Purpose |
|---|---|
| `ping`, `health_check`, `doctor` | Connectivity and environment diagnostics |
| `detect_arcmap_environment` | List ArcMap Python installs found on the machine |
| `read_state`, `list_layers_detailed` | Read layers, data sources, fields of a `.mxd` |
| `propose_change` | Preview a change (no write) |
| `confirm_commit` | Apply an approved change |
| `run_workflow` | Run a versioned workflow with full agent audit |

Supported actions include `add_layer`, `add_xy_table`, `set_symbology`, `set_label`, `export_layout`. See [arcmap_mcp_server/README.md](arcmap_mcp_server/README.md).

## Quick start

Requirements: Windows, Python 3.10+ for the MCP host, and ArcMap 10.x / ArcGIS Pro installed (or QGIS for the no-license path).

```powershell
git clone https://github.com/Rosana1517/arcgis-automation-mcp.git
cd arcgis-automation-mcp
python -m venv .venv-mcp
.venv-mcp\Scripts\pip install "mcp[cli]>=1.9.4,<2"
python generate_mcp_config.py "$PWD" --output "$PWD\mcp.json"
```

Paste the generated `mcp.json` entry into your MCP client config (Claude Desktop, Claude Code, Cursor, Codex). Then call `ping`, then `health_check`, before running any `.mxd` workflow. Keep `ARCMAP_ALLOW_RAW_ARCPY=0`.

## Status

Early but tested: about 1,200 test cases, CI with ruff/mypy, and pip-audit as a hard gate.

| Area | Status |
|---|---|
| ArcMap 10.4.1: `.shp` / `.kml` layers, CSV `add_xy_table`, `.xls` | Validated on a real licensed machine |
| ArcGIS Pro adapter | Unit tests only, not yet validated on a real machine |
| Packaged installer / EXE | In progress |

Known gaps are tracked honestly in [KNOWN_FAILURES.md](KNOWN_FAILURES.md) and [VALIDATION_STATUS.md](VALIDATION_STATUS.md).

## License

[AGPL-3.0](LICENSE). If you need to embed this in a closed-source product or offer it as a service without releasing your changes, contact the maintainer about a commercial license.

---

## 繁體中文

用 MCP 讓 AI（Claude、Cursor、Codex 等）安全地操作 **ArcMap 10.x / ArcGIS Pro**。

- **先預覽、再寫入**：`propose_change` 只回傳差異；要經過人工批准，`confirm_commit` 才會寫入 `.mxd`，寫入前會自動備份。
- **ArcPy 跑在子行程**：MCP 主程式不直接 import arcpy，所以 Python 3 也能驅動 ArcMap 內建的 Python 2.7。
- **沒有 ArcGIS 授權**也可以改用 QGIS 引擎。

第一次使用請看 [快速開始.md](快速開始.md)。授權條款：AGPL-3.0；如需商業授權，請聯絡維護者。
