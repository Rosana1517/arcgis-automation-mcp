# S0 可信基線

日期：2026-10-07

## 工作區狀態

目前工作區包含大量既有未提交與未追蹤修改。這些內容屬於現有工作，不可透過 reset、checkout、清除或舊 commit 覆蓋。本輪只新增基線文件，沒有修改 ArcMap 專案或執行正式 GIS 寫入。

## 已確認入口

| 邊界 | 證據 | 狀態 |
|---|---|---|
| GUI | `real_flow_gui_main.py`、根目錄 `gui_*.py`、`workflow_server.py` | 已存在，待統一 Application Service |
| CLI | `real_flow_cli.py`、`real_flow_core.py` | 已存在，待統一 Application Service |
| MCP | `arcmap_mcp_server/server.py`、`src/arcgis_automation/mcp_tools.py` | 已存在，保留 action-guard |
| ArcMap Bridge | `src/arcgis_automation/adapters/arcpy_legacy_bridge_adapter.py`、`legacy_bridge_worker.py` | 已有跨 runtime 實作 |
| Pro Adapter | `src/arcgis_automation/adapters/arcpy_pro_adapter.py` | 只有 unit evidence，不能宣稱 Pro 真機完成 |
| Workflow | `src/arcgis_automation/workflow/` | 已有 nodes、DAG cycle check、agent validation，契約仍分散 |
| LLM | `src/arcgis_automation/llm_clients/` | 已有 OpenAI-compatible client 與 agnes 設定入口 |

## 已驗證與未驗證

- `SUPPORT_MATRIX.md` 記錄 ArcMap 10.4.1、Python 2.7、ArcPy import、MCP health check 與部分 `.mxd`／中文資料流程已有真機證據。
- ArcGIS Pro、第二台 ArcMap、乾淨安裝與完整 Portable EXE workflow 尚未完成真機驗證。
- `documentation`、`unit`、`mock` 證據不提升為 `real_machine`。

## S0 風險證據

| 編號 | 證據 | 影響 | 後續處理 |
|---|---|---|---|
| S0-01 | `src/arcgis_automation/workflow/nodes.py` 的 `_run_action()` 會呼叫 `propose_change()` 後直接 `confirm_commit()` | Workflow 可能繞過人工批准 | S2 由 Application Service 統一批准邊界 |
| S0-02 | `src/arcgis_automation/adapters/arcpy_legacy_geoprocessing.py` 多處設定 `arcpy.env.overwriteOutput = True` | 可能覆寫既有輸出 | S1/S2 改為顯式輸出衝突檢查；未確認時阻擋 |
| S0-03 | `src/arcgis_automation/legacy_bridge_worker.py` 使用單次 `os.read(0, 10 * 1024 * 1024)` | 跨 runtime 輸入邊界未明確支援分段傳輸 | S1 改為有大小上限的完整讀取協定 |
| S0-04 | `src/arcgis_automation/adapters/protocol.py` 主要描述 MXD `read_state/propose/confirm` | Tool、Capability、Workflow 契約未統一 | S1 建立版本化契約，向後相容包裝既有 adapter |
| S0-05 | `composition_root.py` 對 Pro 仍使用 in-process `ArcPyProAdapter` | Pro runtime boundary 尚未取得真機證據 | S1 標記未驗證；ArcMap 10.4.1 優先，不把 Pro 當 ready |
| S0-06 | 指定 agency role index 路徑不存在 | 無法宣稱已載入角色索引 | 依 `AGENTS.md` 五個角色職責審查並記錄缺失 |

## 角色審查紀錄

| 角色 | 本輪結果 | 證據／阻擋 |
|---|---|---|
| `code_review` | 已完成初步結構檢查 | 入口、Adapter、Workflow、LLM 分散；需 S1 統一契約 |
| `security_audit` | 已完成初步邊界檢查 | 已讀取本地 security-audit 指引；S0-01 至 S0-03 需修正 |
| `data_quality_check` | 已完成初步檢查 | CRS、欄位、輸出契約需移入 Tool validation；真機資料檢查待 S2/S3 |
| `workflow_validation` | 已完成初步檢查 | 已有 DAG cycle check；人工批准與 output reference 契約未完整 |
| `test_generation` | 已完成初步檢查 | 需新增分段 JSON、覆寫、批准重播、路徑隔離與 ArcMap 真機案例 |

規範檔：`AGENTS.md`

## S0 結論

S0 可結束並進入 S1。S1 先建立版本化契約與環境 Profile，並以 ArcMap 10.4.1 為第一優先真機 backend。S2 前不得宣稱新架構端到端完成，也不得進入 AI Agent 整合。
