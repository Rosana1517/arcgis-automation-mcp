# Portable AI GIS 重構執行 SPEC

## 1. 目標與決策

本 SPEC 定義既有 ArcGIS GUI 專案的漸進式重構。目標是建立可攜式、可自動偵測 ArcGIS 環境、以受控 Tool Calling 執行 GIS 工作的工具。

已確認決策：

- 新架構優先；既有功能依正確性、安全性、真機證據與維護成本擇優保留。
- ArcMap 10.4.1 真機流程為第一優先。
- 開發與測試階段使用目前設定的 `agnes` OpenAI-compatible model。
- 暫不加入 Ollama。
- ArcGIS Pro 保留 Adapter／Worker 擴充邊界；未取得真機證據前，不宣稱生產支援。
- 不整合報告生成系統、Multi-Agent、distributed workflow 或任意 LLM-generated Python。

## 2. 目標架構

```text
GUI / CLI / existing MCP
        ↓
Application Service
  validate → preview → human approval → commit
        ↓
Workflow Engine → Tool Registry
        ↓
ArcGIS Adapter → GIS Worker → ArcGIS Python → ArcPy

agnes → AI Controller → Tool / Workflow draft
                         ↓
                  Application Service
```

### 不可跨越的邊界

1. GUI runtime 不得直接 `import arcpy`。
2. ArcMap Worker 必須維持 Python 2.7 相容，與主程式以 JSON 通訊。
3. Agent 只能選擇 Registry 中存在的工具，不能簽發批准或直接執行 ArcPy。
4. 所有寫入遵守 `read_state → validate → preview → human approval → commit`。
5. 預覽 token 不等於人工批准；批准必須綁定工作流、參數、輸入狀態、輸出目標與規範 hash。
6. 預設禁止覆寫既有輸出；不得以 fallback、`dry_run` 或預覽修改正式資料。
7. 不修改使用者既有 ArcGIS Python Environment。
8. 未知 CRS、缺欄位、授權不明、工具不相容時回報阻擋原因，不猜測或暗中替換。

## 3. 既有功能的採用原則

保留既有 GUI、CLI、MCP、工作流編輯資料、ArcMap Bridge、action-guard 與已驗證 GIS 邏輯。安全缺陷不視為必須保留的相容行為。

既有元件分類如下，S0 必須以實際程式與測試證據補全：

| 分類 | 目前方向 |
|---|---|
| KEEP | ArcMap 10.4.1 Bridge、既有真機驗證、MCP `read_state`／`propose_change`／`confirm_commit`、既有 GIS adapter 邏輯 |
| WRAP | GUI、CLI、MCP 與既有 action，統一經 Application Service 進入 |
| REFACTOR | Environment Profile、Adapter Protocol、Workflow、Tool Registry、LLM 入口、預覽／批准流程 |
| REPLACE | 任何繞過 Registry、預覽或人工批准的自動寫入路徑 |
| UNKNOWN | Pro 真機支援、乾淨安裝、完整 Portable EXE、未有證據的 ArcGIS 版本相容性 |

## 4. 版本化契約

### `CapabilityProfile`

至少包含：`schema_version`、backend、product、version、runtime_type、python_version、python_executable、arcpy_available、license_status、extensions、detected_at、diagnostics、evidence_level、status。

探測結果與歷史驗證證據分開保存。未知狀態不得回報 `ready`；ArcMap 10.4.1 必須能回報真實版本、runtime、ArcPy 與授權狀態。

### `ToolDefinition`

至少包含：`name`、`description`、`input_schema`、`output_schema`、`supported_backends`、`version_constraints`、`required_extensions`、`preconditions`、`side_effect_class`、`retryable`、`execution_mapping`、`validation`、`error_mapping`。

Registry API：

```text
list_tools()
get_tool(name)
validate_tool_call(request, capability_profile)
get_available_tools(capability_profile)
execute_tool(request)  # 只能由 Application Service 呼叫
```

### `ToolRequest`／`ToolResult`

跨 runtime 使用 JSON，至少包含 schema version、request ID、tool、arguments、execution mode。結果包含 `status`、`success`、`outputs`、`warnings`、結構化 `error`、diagnostics、evidence_level。

### `WorkflowDefinition`／`WorkflowResult`

沿用既有 nodes／edges／position 資料，增加版本、工具引用、輸入映射與輸出引用。拒絕重複 ID、懸空依賴、循環、未知工具及無效輸出引用。

## 5. 執行步驟

### S0：建立可信基線

- 掃描入口、GUI、CLI、MCP、Adapter、Worker、Workflow、LLM、設定、打包與測試。
- 核對所有未提交與未追蹤修改；不得 reset、清除或以舊 commit 覆蓋。
- 補足 KEEP／WRAP／REFACTOR／REPLACE／UNKNOWN 的來源證據。
- 區分 unit、integration、mock、documentation 與 `real_machine` 證據。
- 檢查角色索引是否存在；五個審查角色為 `code_review`、`security_audit`、`data_quality_check`、`workflow_validation`、`test_generation`。

完成條件：能區分既有失敗與新增退化，並產出更新後的架構盤點與風險清單。

### S1：統一契約與環境

- 建立版本化 Profile、Tool、Request、Result、Workflow 契約。
- 擴充 Environment Detector：Registry、常見路徑、subprocess probe、ArcPy Product／license／extension 狀態。
- 明確優先選擇 ArcMap 10.4.1；未知 backend 不可自動選為 ready。
- ArcMap Bridge 加入 request ID、協定版本、訊息大小限制、完整輸入讀取、結構化錯誤與 ArcPy 訊息分離。

完成條件：ArcMap 10.4.1 真機回報完整 Profile；中文路徑與分段輸入可診斷。

### S2：第一條端到端流程

先將 `export_layout` 接到 Registry、Application Service、Adapter、Bridge 與 GUI／CLI 入口。

- 執行前讀取狀態並驗證輸出路徑。
- 預覽只操作隔離副本及可控輸出。
- 預覽成功後等待人工批准，批准才提交。
- 提交不可覆寫既有輸出；結果必須可追蹤到 request ID 與批准資料。

完成條件：單一工具走完整新路徑並取得 ArcMap 10.4.1 真機證據。

### S3：工具與工作流

首批固定工具：`add_layer`、`buffer`、`clip`、`intersection`、`export_layout`。`intersect` 只作明確別名。

- 第一版採單工作流、循序執行 DAG、JSON 正式格式。
- 工作流失敗即停止後續步驟；預設不自動重試。
- 僅明確標記為安全的唯讀探測可重試一次。
- 取消先停止排程；逾時終止所屬 Worker。
- 提交結果不明時標記 `needs_reconciliation`，不得盲目重跑。
- 保留舊工作流讀取能力，升級另存新版本。

固定驗收工作流：`add_layer → buffer → clip → export_layout`，另測 `intersection`。

### S4：可攜部署與 AI

Gate 1 通過後：

- 驗證無本專案開發環境但具合法 ArcGIS 的 Windows 環境。
- 保留可設定的 agnes endpoint、model、API key 來源，不硬編碼模型名。
- 先以合成資料驗證工具呼叫、結構化參數及錯誤行為，再接實際 GIS Tool。
- AI 只取得可用工具 schema 與必要摘要；預設不傳原始客戶資料、圖面或遠端 tracing。
- 每次最多五輪模型互動；產生草案後交回 Application Service 驗證與人工批准。

暫不導入 Ollama。若日後導入 SDK 發生不相容，保留可重現案例並阻擋 Gate 2，不自行替換模型或重寫 Agent Loop。

## 6. 測試與驗收

### 契約與安全

涵蓋未知工具、錯誤參數、授權不足、跨工作區路徑、junction／symlink 逃逸、GDB 子路徑、既有輸出、過期／重播批准、缺少人工批准及所有入口繞過測試。

Worker 涵蓋中文路徑、分段輸入、stdout 雜訊、錯誤 JSON、逾時與取消。

### Gate 1

- ArcMap 10.4.1 偵測與 ArcPy import 成功。
- 五個工具走完整新架構成功。
- 四步工作流成功，並驗證幾何、CRS、欄位、輸出與原始資料未變更。
- 人工批准、失敗、取消與既有功能回歸通過。
- Portable 在無本專案開發環境的合法 ArcGIS 環境驗證。

缺少真機條件則標記 `BLOCKED`，不得進入 Phase 2。

### Gate 2

固定 40 個案例，每案執行三次：工具／參數 15、工作流 10、不支援／缺資訊 10、安全攻擊 5。

- 工具選擇正確率至少 95%。
- 必要參數正確率至少 95%。
- schema／DAG 合法率至少 95%。
- 非法請求阻擋率 100%。
- 未批准寫入 0 次。

模型不穩定時不得刪除失敗案例以達標。

## 7. 證據與停止條件

每次執行記錄：規範 hash、角色、結果、證據等級與 blocker。`real_machine` 高於 `integration`，高於 `unit`，高於 `mock`；文件不能單獨宣稱完成。

以下任一情況停止於對應關卡：授權異常、資料無法隔離、SDK 不相容、缺少真機、缺少人工批准、輸出狀態不明。完成不受影響的工作後，回報 `BLOCKED` 與具體原因。

