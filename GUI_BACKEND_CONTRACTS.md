# GUI / Backend Contracts

> SPEC v2.5 §7 第 7 步。上游：`GUI_WIREFRAMES.md`、`GUI_STATE_MATRIX.md`、`APPLICATION_COMMAND_SCHEMA.md`、`APPLICATION_EVENT_SCHEMA.md`（KF-014 校正版）、`RUN_STORE_SCHEMA.md`、`MAP_DATA_CONTRACT.md`。
> 撰寫：2026-10-13 主理人（設計顧問未落盤，降級親撰）。本版在原有 8 行對照表基礎上擴充。

## 0. 總覽（原對照表，保留）

| GUI needs | Query / command | Backend guarantee |
|---|---|---|
| runtime badge | `EnvironmentStatus` | runtime、ArcPy、license、extensions 與 evidence/TTL |
| form rendering | `ToolCatalogView` | versioned input/output schema、risk、preconditions、entitlement |
| preview | `ExecuteToolCommand(mode=preview)` | immutable digest、validation errors、no persistent output |
| execution | `ExecuteToolCommand` | Ack only after policy/preflight; emits ordered events |
| cancel | `CancelRunCommand` | idempotent acknowledgment、partial-output handling |
| run history | `RunState` | durable terminal and checkpoint state |
| map | `MapViewState` | display representation only，無 ArcPy object |
| diagnosis | diagnostic query | normalized error、cause evidence、safe retry、diagnostic ID |

GUI 的唯一整合面就是這些 Query/Command 與其回傳的 events；此外不得觸碰任何內部物件。

## 1. Query Contracts

### Q1 `EnvironmentStatus`
- Request：無（或 `{ "refresh": false }`）。
- Response：`{ status: ready|degraded|unavailable, runtimes: [RuntimeDescriptor], ttl_expires_at }`；`RuntimeDescriptor` 含 runtime_id、product/version、python version、license level、extensions、`evidence`（real_machine/integration/unit/static_probe）、`confidence`、`sampled_at`。
- Preconditions：無。
- Guarantees：回傳的是 service 層**已快取**的 probe 結果；GUI 不得自行探測。TTL 到期的 capability 標記為 stale，不得顯示為已驗證。
- Failure：probe 從未成功 → `status=unavailable` + `RUNTIME_UNAVAILABLE`，附已偵測清單與重新偵測入口。
- Events：本期無事件，狀態由查詢返回（Phase B 的 `EnvironmentProbeRecorded` 待建）。

### Q2 `ProjectState`
- Request：無。
- Response：`ApplicationProject`（schema_version、project_id、name、root_path、map_documents[]、runs[] 摘要）。
- Preconditions：專案已開啟。
- Guarantees：單一來源 = Project Store；`schema_version` 不符時強制 read-only。
- Failure：schema 不符 → read-only + 說明；Store 損壞 → 明確錯誤，不得假裝空專案。

### Q3 `ToolCatalogView`
- Request：`{ "risk_filter": null, "search": null, "runtime_id": null }`。
- Response：工具陣列，每項 `{ tool_id, version, risk_level, destructive, requires_confirmation, idempotency, timeout_policy, retry_policy, compatible_runtimes, entitlement, input_schema, output_schema }`。
- Guarantees：schema 已版本化；工具定義只在 Catalog，不得散落 Adapter/LLM prompt。
- Failure：catalog 載入失敗 → 明確錯誤；entitlement 不足 → 條目標示而非隱藏。

### Q4 `DataProfile`
- Request：`{ "dataset_ref": ..., "budget": {...} }`。
- Response：`{ feature_count, byte_size, crs: {wkid|wkt|name}, sampled: bool, sample_size, budget_exceeded: bool, degradation_options: [simplify|sample|tile] }`。
- Preconditions：輸入可讀且在 workspace 白名單內。
- Guarantees：budgeted；超預算必報 degradation options 與警告，不得靜默截斷。
- Failure：輸入不可讀/不存在 → `DATA_INACCESSIBLE`（結構化，不用堆疊）。

### Q5 `RunState`
- Request：`{ "run_id": null | uuid }`（null = 清單）。
- Response：單一 run：`{ run_id, status, tool_id, runtime_id, created_at, finished_at, ordered_events[], artifacts[], diagnostic_id, checkpoint }`；清單：摘要陣列。
- Guarantees：durable truth = Run Store；事件有序可重播；重採語意 duplicate→ignore、stale sequence→reject、missing→recover/replay。
- Failure：Store 損壞 → read-only recovery 模式並明確標示，不得假裝 resume 成功。

### Q6 `MapViewState`
- Request：`{ "run_id" }` 或 `{ "artifact_ref": ... }`。
- Response：display representation（GeoJSON/PNG tile 參考 + display CRS + budget flags）；**無 ArcPy object、無資料庫連線**。
- Preconditions：run 已達終態且有輸出。
- Guarantees：Analysis CRS 永不為顯示改寫；超預算時回傳 degradation flag 與實際採用的樣本/tile，不得回傳未標示的截斷資料。
- Failure：CRS 無法轉換 → 明確降級說明，不靜默顯示錯圖。

### Q7 `LicenseState`
- Request：無。
- Response：`{ license_type: perpetual, feature_entitlement, key_id, key_rotation: {...}, signature_valid, supported_environments[] }`。
- Guarantees：簽章驗證在 service 層完成；`supported_environments` 如實反映目前支援範圍。
- Failure：簽章失敗/撤銷 → `LICENSE_BLOCKED` + 處理方式。

### Q8 `ProviderState`（Phase B；S14 上線前不得回傳假資料）
- Request：無。
- Response：`{ providers[], local_only: bool, data_minimization_policy }`。
- Guarantees：`Local Only` 狀態必須可查（A 旅程硬規則 4）。
- Failure：無 provider → `RUNTIME_UNAVAILABLE` + 「可改用 Manual 旅程」引導。

## 2. Command Contracts

通用規則：所有 command 帶 `command_id`（uuid）、`project_id`、`payload`、`issued_at`；後端以 `APPLICATION_COMMAND_SCHEMA.md` 驗證；命令被拒時回 rejection_code + 人類可讀原因，**不得回傳堆疊**。

### C1 `OpenProjectCommand` / C2 `SaveProjectCommand`
- Payload：`{ path }` / `{ project }`。
- Preconditions：路徑在 workspace 白名單內；開啟時 `schema_version` 相符（不符 → read-only）。
- Guarantees：成功後 `ProjectState` 可查；寫入前 preview/確認。
- Failure：`PATH_OUTSIDE_WORKSPACE` / `PROJECT_SCHEMA_MISMATCH` / `PROJECT_STORE_CORRUPT`。

### C3 `ChangeRuntimeCommand`
- Payload：`{ runtime_id }`。
- Preconditions：runtime 在 `EnvironmentStatus.runtimes` 內且 evidence 未過期。
- Guarantees：只切換目標 runtime，不觸發任何執行；切換後能力隨之重算。
- Failure：`RUNTIME_UNAVAILABLE` / `RUNTIME_CAPABILITY_STALE`。

### C4 `ExecuteToolCommand`（preview 與 execute 兩種 mode）
- Payload：`{ tool_id, arguments, runtime_id?, mode: preview|execute, approved_by?, preview_digest? }`。
- Preconditions：
  - preview：本地驗證通過、輸入可讀、輸出路徑未存在（存在 → `OUTPUT_EXISTS`）。
  - execute：**必須**帶 `approved_by` + `preview_digest`，且 digest 與 immutable command 比對通過（現行實作 `execution_service.py:56`：不符即拒）。
- Guarantees：preview 不產生持久輸出、不建 durable run；execute 通過政策/preflight 後才 ack，並發出有序事件（`RunAccepted` 起）。
- Failure：`VALIDATION_FAILED` / `OUTPUT_EXISTS` / `APPROVAL_MISSING` / `DIGEST_MISMATCH` / `CAPABILITY_INSUFFICIENT` / `LOCK_*`。
- Events：`RunAccepted`、`RunStarted`、`Progress`、`Result`、`Error`、`RunFinished`（型別以 `APPLICATION_EVENT_SCHEMA.md` 為準，KF-014）。

### C5 `ApproveToolCommand`
- Payload：`{ run_id?, preview_token, approved_by }`。
- Guarantees：建立 approval 記錄（token + digest 綁定）；核准前 Run Store 無 run 記錄（Draft 不寫 durable truth）。
- Failure：`PREVIEW_TOKEN_MISMATCH` / `APPROVER_REQUIRED`。

### C6 `CancelRunCommand`
- Payload：`{ run_id }`。
- Guarantees：idempotent ack；取消後走 cleanup 並保留 partial output 狀態；不得假稱成功。
- Events：`CancelAcknowledged`、（worker 端）`CANCEL_REQUEST` 為控制訊息非 durable event。
- Failure：run 已終態 → `RUN_ALREADY_FINISHED`（冪等回 ok 不報錯漂流）。

### C7 `RetryRunCommand` / C8 `ResumeRunCommand`
- Payload：`{ run_id }` / `{ run_id, from_checkpoint }`。
- Guarantees：retry 只在 safe retry 判定可用時接受；resume 必須通過 resume integrity 檢查（§35），否則拒絕而不是部分續跑。
- Failure：`RETRY_UNSAFE` / `RESUME_INTEGRITY_FAILED`。

### C9–C11 Workflow commands（`CompileWorkflowCommand` / `ExecuteWorkflowCommand` / `SaveWorkflowCommand`，Phase A 之後）
- Guarantees：compile 產出 ExecutionPlan + plan digest；execute 同樣三閘門；W 旅程失敗必須區分「可續跑」與「需重跑」，不得一律給重試。

### C12 `SuggestToolPlanCommand`（Phase B）
- Payload：`{ requirement_text, attach_gis_context: bool }`。
- Guarantees：**唯讀**，無寫入意圖；回傳建議必帶 `Suggestion` 語意與信心度；AI 沒有直接執行路徑（hard rule 6）。

## 3. 禁止的整合（GUI 紅線）

1. 解析 worker stdout / log 文字當狀態（停用 `gui_widgets.py:21-40 _StructuredLog`；進度只從有序事件衍生）。
2. 存取 worker 記憶體或 worker 內部物件。
3. GUI `import arcpy` 或持有任何 ArcPy object。
4. 直接讀 SQLite tables / Run Store 檔案 / `jobs_store` / `WorkflowStore`。
5. GUI 自行呼叫 `detect_environment()` 或任何 probe（只能查 `EnvironmentStatus`）。
6. GUI 兼任 Orchestrator（`gui_workflow.py:124-134`、`workflow_server.py:138-162` 的現況違規必須移除）。
7. 繞過 preview/approval 直接觸發執行。
8. 把 AI 建議渲染為可執行按鈕或已執行狀態。

### 3.1 機械守門與現況欠帳（2026-10-29）

`tests/test_gui_redlines.py` 以 AST 掃描 `gui_*.py` / `real_flow_gui*.py`，把上面八條
變成棘輪守門：新增違規會紅、已登記的違規被修掉也會紅（逼人清基線）。第 8 條是渲染
語意，AST 掃不到，該檔標記 `mechanized=False`，只能人工審。

**紅線目前不是乾淨的**。基線登記的欠帳（每條都帶理由）：

| 規則 | 位置 | 為什麼還在 |
|---|---|---|
| R1 | `gui_widgets.py`、`real_flow_gui_main.py` | `_StructuredLog` 未停用；tkinter 進度尚無 RunState 事件源 |
| R4 | `gui_handlers.py`（demo）、`gui_workflow.py`、`gui_workflow_logic.py`、`gui_workflow_tabs.py` | 工作流編輯器／真跑直接讀寫 `WorkflowStore`、`jobs_store`，缺 REST 端點 |
| R5 | `gui_handlers.py:demo_project_path`、`gui_workflow.py`、`real_flow_gui_main.py` | 直接 `detect_environment()` / `collect_diagnostics()`，未走查詢契約 |
| R6 | `gui_workflow.py`（`run_workflow_bg`、`run_workflow_real_bg`） | 直接呼叫 `execute_workflow`，本條即上文「現況違規必須移除」的那一處 |

R2（worker 內部物件）、R3（`import arcpy`）、R7（直呼 `confirm_commit`）掃描結果為零違規。
**把這些當成「已達成」之前先看基線**——綠燈代表「沒有新增」，不代表「已經乾淨」。

### 3.2 R6 整治方案（FINDING-001，待主理人拍板）

§3-6 明文要求移除「GUI 兼任 Orchestrator」的現況違規。2026-10-30 審查後的
事實基礎（都已取證）：

- tkinter GUI **完全沒有 HTTP 客戶端**（`gui_*.py`／`real_flow_gui*.py` 內
  零處 `urllib`／`requests`／`8765`）——它是獨立行程、行程內直做一切。
- 橋接端**完全沒有工作流能力**（`bridge/service.py` 內零處 `workflow`；
  它只做單工具的 `plan`／`execute`）。既有端點：`/api/environment`、
  `/api/runs`、`/api/mapstate`、`/api/templates`、`/api/diagnostics`、
  `/api/preview`、`/api/plan`、`/api/execute`、`/api/dispatch`、`/api/cancel`、
  `/api/reveal`。
- tkinter **不是淘汰路徑**：`快速開始.md` 仍列它為「ArcMap 已授權用戶」的正式入口，
  且必須能**單獨啟動**（不依賴橋接行程）。

因此 R6 的整治需要**新增服務端能力 + 新增 GUI 客戶端 + 改寫呼叫點**三件事，
而三者怎麼做有三個互斥方案，每個都有產品層後果：

| 方案 | 做法 | 優點 | 代價／風險 |
|---|---|---|---|
| **A 全面 REST 化** | 橋接新增工作流 CRUD ＋ 執行端點；GUI 改成橋接 client | 完全滿足 R4/R5/R6 原文；兩個入口共用同一條執行管線與審計軌跡 | **改變部署模型**：tkinter 需要橋接在跑（多一個行程、一種失敗模式）；要寫 HTTP client 與事件輪詢消費；使用者行為改變 |
| **B 行程內服務層** | 把「組環境→開 store→組 adapter→跑 DAG」搬進 `arcgis_automation` 的 service 模組，GUI 只呼叫 service 的單一入口，store 開關也收進 service | 不改部署模型（GUI 仍可單獨啟動）；R6 在結構上成立 | **與契約字面不符**（§3-4 寫的是 REST，方案 B 是行程內呼叫）→ 需主理人決定改契約還是維持；R4 必須與 R6 同一批搬遷才會乾淨 |
| **C 下架 tkinter 工作流** | 保留 tkinter 的 ArcMap 單工具流程，移除工作流執行功能 | 直接移除 R6 違規源頭；不需新增任何端點 | **功能移除**：ArcMap 授權用戶失去工作流執行能力，需確認產品是否接受 |

**方案 A／B 都需要的新增端點**（橋接端）：

| 端點 | 方法 | 對應紅線 | 用途 |
|---|---|---|---|
| `/api/workflows` | GET | R4 | 列出使用者工作流 |
| `/api/workflows/<id>` | GET / PUT / DELETE | R4 | 讀／存／刪單一工作流 |
| `/api/workflows/<id>/execute` | POST | R6 | 啟動工作流，回 `run_id`，進度走既有 `/api/runs/<id>/events` |

**驗收條件**（全部達成才算 FINDING-001 關閉）：

1. `tests/test_gui_redlines.py` 的 `_BASELINE` 中 **R6 兩條被刪除**，
   `test_baseline_is_not_stale` 轉綠；R4/R5 若一併解決也同樣刪除。
2. 橋接端新增端點有 HTTP 層測試（`tests/test_bridge_*.py`，走 `live_server` 夾具）。
3. GUI 端改寫後，**真機工作流仍能跑完**——這一項**只能在有 ArcGIS 授權的機器上驗收**。
   本機的授權層是 `RuntimeError: NotInitialized`，真機鏈路全線 NOT_RUN。
4. tkinter 的互動流程（modal、佇列輪詢）需人工走查，無法 headless 驗收。

**為什麼本輪沒有動它**：以上三個方案都是架構／產品層決策，不是機械重構；
而選錯方案的代價（功能移除、或讓 tkinter 依賴另一個行程）比違規本身更大。
在無法真機驗收的環境下直接改寫，只會把一種「已取證的違規」換成另一種
「未驗證的新行為」。故本輪只登記基線、寫下本節方案，等主理人選定方向。

> ⚠️ **本節的護欄測試全綠 ≠ 紅線已合規。**
> `pytest tests/test_gui_redlines.py` 的摘要行寫「N passed」，只看這行很容易
> 誤以為八條紅線都守住了。實際語意是：**綠燈＝沒有新增違規**，而上表的欠帳
> 仍然存在。為此 `test_green_is_not_compliance` 會在每次執行時發出一個 warning，
> 把這句話帶進 pytest 輸出（摘要行會變成「N passed, 1 warning」）。
> 同一條測試也會在基線清空時轉紅——那代表紅線真的乾淨了，此時請同步刪掉
> 上表的欠帳列，並把審查報告的 FINDING-001 標為已關閉。

## 4. Buffer 垂直切片三條硬約束（SPEC §56 + GUI_BACKEND_CONTRACTS 前版 §6）

1. **禁用 `_StructuredLog`**：S07 的進度、步驟與日誌只能來自 `RunState` 的有序事件。
2. **GUI 不得直連內部**：禁止呼叫 `detect_environment()` / `jobs_store` / `WorkflowStore`；一律走 §1 的 Query。
3. **三閘門走既有 ApplicationService**：preview → approval → commit 必須經 `application_service.py` 的 `preview_tool` / `commit_tool`（preview_token + request_digest 三重比對；現行 `execution_service.py:40-62` 的 digest 驗證為第一道實作），不得另開快捷路徑。

## 5. 事件名稱對照（KF-014 校正）

- Worker wire events（transport 層，全大寫）：`ACCEPTED, STARTED, PROGRESS, HEARTBEAT, LOG, WARNING, RESULT, ERROR, CANCEL_REQUEST, CANCEL_ACK, CLEANUP, FINISHED`。
- Application events（Run Store 層）：`RunAccepted, RunStarted, Progress, Heartbeat, Log, Warning, Result, Error, CancelAcknowledged, Cleanup, RunFinished`。
- 不再使用 `StepStarted` / `CancelRequested` / `CleanupStarted` 等文件幽靈型別；GUI 訂閱的必須是 application events。

