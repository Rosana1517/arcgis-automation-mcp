# ArcMap MCP Server

透過 **MCP（Model Context Protocol）** 讓 AI Agent（Trae、Cursor、Claude Desktop 等）直接操控本機 **ArcMap**（`.mxd` 檔案）。

## 定位

這是 `arcgis-automation` 專案的 **ArcMap 專用 MCP server 包裝**。
架構參照 [Sangwxx/ArcGIS-Pro-Bridge-MCP-Server](https://github.com/Sangwxx/ArcGIS-Pro-Bridge-MCP-Server)，但目標 runtime 是 **ArcMap 自帶的 Python**（通常是 Python 2.7），而非 ArcGIS Pro 的 Python 3 環境。

## 與 ArcGIS Pro Bridge 的差異

| | Pro Bridge（Sangwxx） | 本伺服器 |
|---|---|---|
| target runtime | ArcGIS Pro Python 3.x | ArcMap Python 2.7 / 3.x |
| API | `arcpy.mp` | `arcpy.mapping` |
| 工程格式 | `.aprx` | `.mxd` |
| 執行方式 | code-injection 子行程 | code-injection 子行程（相同模式） |
| Python 相容性 | 3.11+ | 2.7 / 3.x |

## 安裝

```bash
pip install mcp[cli]>=1.9.4
```

本伺服器不需要額外安裝 arcpy —— 它會在執行時找尋本機已安裝的 ArcMap Python。

## 配置

把 `examples/cursor-mcp-config.json`（或對應客戶端格式）貼到你的 Trae / Cursor / Claude Desktop MCP 設定裡。

## 可用工具

| 工具 | 說明 |
|---|---|
| `ping` | 確認連線正常 |
| `health_check` | 檢查 ArcMap Python 能否 import arcpy |
| `doctor` | 完整健康檢查 + 建議 |
| `detect_arcmap_environment` | 列出本機發現的所有 ArcMap Python 路徑 |
| `read_state(project_path)` | 讀取 `.mxd` 的圖層清單 |
| `list_layers_detailed(project_path, include_fields)` | 列出圖層完整資訊（含資料來源、欄位） |
| `propose_change(project_path, change_spec)` | 提出變更（不寫入，回傳 diff） |
| `confirm_commit(project_path, change_spec)` | 確認並寫入 `.mxd` |
| `execute_raw_arcpy(code)` | 自由執行任意 ArcPy 腳本（進階） |

### change_spec 格式

```json
{"action": "add_layer", "data_path": "C:\\path\\to\\layer.lyr"}
{"action": "add_xy_table", "table_path": "...", "x_field": "X", "y_field": "Y"}
{"action": "set_symbology", "layer": "Name", "params": {"symbology_layer_file": "..."}}
{"action": "set_label", "layer": "Name", "params": {"size": 10}}
{"action": "export_layout", "output_path": "C:\\out.png"}
```

## 設計決策記錄

- **code-injection 模式**：不直接 import arcpy，而是在 ArcMap Python 子行程裡執行生成的腳本。這樣主進程不需要有 arcpy，也能在 Python 3 環境下驅動 Python 2.7 的 ArcMap。
- **Python 2/3 相容**：所有嵌入的 ArcPy 腳本不用 f-string、不用 type hints，確保能在 Python 2.7 執行。
- **環境探測**：直接 import 共用 `engine_router` 模組，與 `arcgis-automation` 主專案保持一致。
- **無 JobsStore**：MCP 工具無狀態，每次呼叫独立執行；不改寫現有 MCPTools 的 job-based 流程（那是 CLI/GUI 層的關注點）。

## 安全提醒

- `execute_raw_arcpy` 會在**本機 ArcMap Python** 執行任意代碼，只在你信任的機器上使用。
- `confirm_commit` 會修改 `.mxd` 檔案，操作前自動備份為 `.mxd.bak`。
- 不要對未備份的重要資料直接使用，建議先手動備份。
