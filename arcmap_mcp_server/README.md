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
pip install "mcp[cli]>=1.9.4,<2"
```

MCP server 的主程序需要 Python 3.10 以上；ArcMap worker 仍會由環境探測找到 ArcMap 自帶的 Python 2.7，兩者不是同一個直譯器。

本伺服器不需要額外安裝 arcpy —— 它會在執行時找尋本機已安裝的 ArcMap Python。

## 配置

把 `examples/cursor-mcp-config.json` 或 `examples/codex-mcp-config.example.json`
複製到對應的 Trae / Cursor / Claude Desktop / Codex MCP 設定，並替換兩個
`C:\\Path\\To\\...` 路徑。不要直接複製專案根目錄的 `.mcp.json` 到其他機器，
因為它是本機驗證用的絕對路徑設定。

設定完成後，先執行 `ping`，再執行 `health_check`；只有兩者都成功才進行
`.mxd` 工作流驗證。正式部署請維持 `ARCMAP_ALLOW_RAW_ARCPY=0`。

若不希望手動替換路徑，可在專案根目錄執行：

```powershell
python generate_mcp_config.py "C:\path\to\ArcGIS自動化操控" --output "C:\path\to\mcp.json"
```

工具預設拒絕覆寫既有輸出檔，且產生的設定會將 raw ArcPy 維持關閉。

產生設定後，可在安裝前檢查必要檔案：

```powershell
python validate_clean_install.py "C:\path\to\ArcGIS自動化操控" --config "C:\path\to\mcp.json"
```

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
| `run_workflow(project_path, workflow)` | 執行版本化工作流，回傳 job 與 agent audit |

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
- **工作流 job scope**：底層單次工具仍以 project path 為輸入；`run_workflow` 會建立受控 job，將 agent node audit 與 workflow 執行結果綁定保存，供客戶驗收與事後追查。

## 安全提醒

- MCP 不提供任意 ArcPy 執行。所有 GIS 操作必須使用白名單 tool 或已驗證 workflow，並遵守 preview／人工批准邊界。
- `confirm_commit` 會修改 `.mxd` 檔案，操作前自動備份為 `.mxd.bak`。
- 不要對未備份的重要資料直接使用，建議先手動備份。
