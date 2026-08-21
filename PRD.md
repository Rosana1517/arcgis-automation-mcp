# PRD — 產品需求文檔

## 1. 產品概述

- **一句話說清楚**：AI 依照圖面交付需求自動分析 GIS 工具鏈、驅動 ArcGIS Pro / ArcMap 生圖，並支援多輪對話式微調續改，取代目前純人工操作 ArcGIS 的流程。
- **為什麼做**：圖面交付流程目前完全依賴人工操作 ArcGIS，每次微調都可能整個重跑，且要人工判斷該用哪些 GIS 工具、跑什麼操作流程。

## 2. 功能列表（v1）

### 必須有（MVP，對應 arcgis-automation-v1-spec.md 六個 child issue）
- [ ] Job/Session 資料模型：每個案子各自存檔、可續改（Child Issue #1）
- [ ] Engine Router：自動偵測機器該用 ArcGIS Pro 還是 ArcMap Legacy（Child Issue #2）
- [ ] MCP action-guard 工具介面：read_state / propose_change（含預覽）/ confirm_commit（Child Issue #3）
- [ ] ArcPy Adapter（ArcGIS Pro）：headless 操作 `.aprx`（Child Issue #4）
- [ ] Legacy ArcMap Adapter（10.3/10.4.1）：headless 操作 `.mxd`（Child Issue #5）
- [ ] 需求輸入層：對話式文字輸入 + 圖面解析（多模態）+ 續改指令翻譯（Child Issue #6）

### 將來再說
- Ollama 本地 LLM 整合
- Windows-MCP 保底層（無 API 機器的 RPA 方案）
- 多人協作／多使用者權限管理
- 商業化完整安裝包 + 前端 UI

## 3. 用戶流程

1. 使用者輸入圖面交付需求（文字描述，或附一張範例圖面）
2. 系統呼叫雲端多模態 LLM 分析需求，產出結構化 spec，建立新 job
3. Engine Router 自動偵測目前機器可用的 ArcGIS 環境，決定用哪個 Adapter
4. 系統再呼叫 LLM 依 requirement_spec + 目前專案狀態，規劃出一串依序可執行的 change_spec（ArcGIS 操作步驟清單）
5. 系統依序透過 MCP 工具（read_state → propose_change → confirm_commit）執行規劃出的每一步操作，每次變更先產出預覽，經確認才寫入專案檔
6. 使用者對已建立的 job 下自然語言微調指令（例如「把道路圖層改成紅色」），系統翻譯成結構化變更並重複步驟 5
7. 最終圖面交付物存在使用者指定的工作目錄，job 紀錄可查、可續改

## 4. 元件清單

| 元件 | 主要職責 |
|---|---|
| 需求輸入層 | 接收文字/圖片輸入，呼叫 LLM 產出 requirement_spec；再依 requirement_spec + 專案狀態規劃出 change_spec 操作步驟清單；續改指令另外翻譯成單一 change_spec |
| Engine Router | 偵測機器上可用的 ArcGIS 環境，回傳應使用的 adapter_used 值 |
| Job/Session 資料模型 | 記錄 job 狀態、待確認變更（pending_changes）、修改歷史 |
| MCP 工具介面 | action-guard 化的 read_state/propose_change/confirm_commit，統一分派給對應 Adapter |
| ArcPy Adapter（Pro） | 實際呼叫 `arcpy.mp` 操作 `.aprx` |
| Legacy ArcMap Adapter | 實際呼叫 `arcpy.mapping` 操作 `.mxd` |

## 5. 每個功能的完成定義

- **Job/Session 資料模型**：`create_job`/`get_job`/`record_revision`/`set_pending_change`/`get_pending_change`/`clear_pending_change` 六個 API 都有對應測試通過，資料庫檔案自動建立，找不到資料回傳 `None` 而非拋例外
- **Engine Router**：在有 Pro 授權的機器上回傳 `'arcpy_pro'`，在只有 ArcMap 10.x 的機器上回傳 `'arcpy_legacy'`，都沒有時拋出明確例外（不是靜默回傳預設值）。**這個偵測不能假設自己正跑在「剛好裝了對的 arcpy」那個直譯器裡**——ArcMap 的 arcpy 只存在於它自帶的 Python 2.7，本專案主體跑 Python 3，兩者是不同進程，偵測邏輯必須用 subprocess 探測候選直譯器，不能只在目前進程裡 `import arcpy`（2026-08-20 在真實 ArcMap 10.3 機器上測出這個問題後修正）
- **MCP 工具介面**：`confirm_commit` 沒有對應的、未過期的 `propose_change` 結果時明確拒絕；`change_token` 不符時明確拒絕；預覽檔案依 job_id 隔離
- **ArcPy/Legacy Adapter**：`propose_change` 不修改原始檔案，`confirm_commit` 原子寫入（先寫暫存檔、成功才覆蓋）
- **需求輸入層**：純文字輸入可產出結構完整的 requirement_spec；`plan_operations` 依 requirement_spec + read_state 產出的操作步驟清單，每一步都是可直接餵給 propose_change 的合法 change_spec（action 落在 v1 支援範圍內）；`translate_revision` 產出的 change_spec 可直接餵給 propose_change

## 6. 數據字段

詳見 `arcgis-automation-v1-spec.md` Child Issue #1 的 SQLite schema（`jobs`、`revisions`、`pending_changes` 三張表）。

## 7. 錯誤狀態

- 找不到 job：`get_job` 回傳 `None`，呼叫端（MCP 工具層）轉成明確錯誤訊息，不拋未捕捉例外
- 機器沒有可用 ArcGIS 環境：Engine Router 拋出 `AdapterNotFoundError`，明確告知使用者
- 變更已過期（超過 15 分鐘未確認）：`confirm_commit` 回傳明確的「已過期，請重新 propose_change」錯誤
- LLM 圖面解析結果不確定：v1 不做自動重試或多輪追問，由使用者重新輸入

## 8. 不做什麼 ⚠️

- 不做 Ollama／本地 LLM 整合
- 不做 Windows-MCP／RPA 保底層的實際實作（設計已定案，暫緩實作）
- 不做多人協作／多使用者權限管理
- 不做完整商業化安裝包與前端 UI（v1 先以 MCP client 形態驗證核心流程）
- 不做多輪對話式追問澄清（單次輸入產出結果，不夠清楚由使用者自己重新輸入）

## 9. 驗收清單

- [ ] 六個 child issue 各自的 Acceptance Criteria 全部通過（詳見 arcgis-automation-v1-spec.md）
- [ ] 一個真實案例可從「輸入需求」到「ArcGIS Pro 產出圖面」全程跑通，且能微調續改
- [ ] 同一流程在 ArcMap 10.3 或 10.4.1 機器上也能跑通，Engine Router 正確自動偵測
- [ ] 所有 confirm_commit 動作都有對應 job/session 紀錄可查
- [ ] `sh verify.sh` 全綠
