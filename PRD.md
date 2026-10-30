# PRD — 產品需求文檔

## 1. 產品概述

- **一句話說清楚**：AI 依照圖面交付需求自動分析 GIS 工具鏈、驅動 ArcGIS Pro / ArcMap 生圖，並支援多輪對話式微調續改，取代目前純人工操作 ArcGIS 的流程。
- **為什麼做**：圖面交付流程目前完全依賴人工操作 ArcGIS，每次微調都可能整個重跑，且要人工判斷該用哪些 GIS 工具、跑什麼操作流程。

## 2. 功能列表（v1）

### 必須有（MVP，對應 arcgis-automation-v1-spec.md 六個 child issue）
- [x] Job/Session 資料模型：每個案子各自存檔、可續改（Child Issue #1）
- [x] Engine Router：自動偵測機器該用 ArcGIS Pro 還是 ArcMap Legacy（Child Issue #2）
- [x] MCP action-guard 工具介面：read_state / propose_change（含預覽）/ confirm_commit（Child Issue #3）
- [x] ArcPy Adapter（ArcGIS Pro）：headless 操作 `.aprx`（Child Issue #4，只有 Unit 測試，無 Pro 機器真機驗證）
- [x] Legacy ArcMap Adapter（10.3/10.4.1）：headless 操作 `.mxd`（Child Issue #5）
- [x] 需求輸入層：對話式文字輸入 + 圖面解析（多模態）+ 續改指令翻譯（Child Issue #6，圖面解析路徑未真機驗證）

### 必須有（v1.1，2026-08-25 新增：從「驗證概念的原型」走向「可商業化」的四項決策）
- [ ] **正式產品介面**：CLI/GUI 已具備參數驗證、中文錯誤訊息、進度顯示與診斷包入口；仍需完成乾淨環境、正式 EXE 與完整商用部署驗收。
- [ ] **授權驗證**：離線機器碼綁定，每台機器啟動時驗證授權碼跟本機機器碼是否對應。授權以公司為單位採購（一組授權碼可對應多台機器的授權數量上限），每台機器各自單機單使用者，機器之間不互通、不做多人協作
- [ ] **錯誤復原機制**：審計存儲有**兩套**，復原機制必須各自涵蓋——`jobs.db`（MCP／core，`~/.arcgis-automation/jobs.db`）寫入前自動備份；`runs.db`（橋接／網頁控制台，`gui-redesign/bridge/runs.db`）每行程首次寫入前快照、`restore_from_backup()` 驗證後還原（2026-10-29 補）。Legacy Adapter 的 `.mxd` 寫入失敗時還原原檔（Pro Adapter 的 `os.replace()` 已經是原子寫入，不用額外處理）
- [x] **原始資料集支援**：`.shp`/`.kml` 底層與 CSV `add_xy_table` 已在授權正常的 ArcMap 10.4.1 機器驗證；CSV 中文來源可在配置 ASCII staging 時完成 `propose_change → confirm_commit`；`.xls` 已由 ArcMap worker 原生處理並完成 3 次隔離真機驗收。未配置 staging 的中文預設輸出與 ArcGIS Pro 仍未驗證，不能宣稱全面支援。

### 將來再說
- Ollama 本地 LLM 整合
- Windows-MCP 保底層（無 API 機器的 RPA 方案）
- 多人協作／多使用者權限管理（授權驗證不等於多人協作，見上——每台機器仍是單機單使用者）
- MCP/AI client 協定層——`arcmap_mcp_server` 已實作；目前列為可用但尚未完成商用部署驗收
- 線上授權伺服器（先用離線機器碼綁定，不需要你維運後端）
- 商業化完整安裝精靈 + 前端 UI（CLI/GUI 已是這輪定案的介面形態）

## 3. 用戶流程

0. 使用者透過 CLI/GUI 啟動工具，先驗證離線授權碼是否對應這台機器的機器碼，不通過就拒絕執行並明確告知原因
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
| 授權驗證模組（新） | 啟動時驗證離線授權碼是否對應本機機器碼，不通過就拒絕執行 |
| 錯誤復原機制（新） | `jobs.db`（core）與 `runs.db`（橋接）各自寫入前備份＋可還原；`.mxd`/`.aprx` 寫入失敗時還原原檔 |
| 正式產品介面（新） | CLI/GUI 補齊參數驗證、可讀錯誤訊息、進度顯示，取代原本的冒煙測試腳本定位 |

## 5. 每個功能的完成定義

- **Job/Session 資料模型**：`create_job`/`get_job`/`record_revision`/`set_pending_change`/`get_pending_change`/`clear_pending_change` 六個 API 都有對應測試通過，資料庫檔案自動建立，找不到資料回傳 `None` 而非拋例外
- **Engine Router**：在有 Pro 授權的機器上回傳 `'arcpy_pro'`，在只有 ArcMap 10.x 的機器上回傳 `'arcpy_legacy'`，都沒有時拋出明確例外（不是靜默回傳預設值）。**這個偵測不能假設自己正跑在「剛好裝了對的 arcpy」那個直譯器裡**——ArcMap 的 arcpy 只存在於它自帶的 Python 2.7，本專案主體跑 Python 3，兩者是不同進程，偵測邏輯必須用 subprocess 探測候選直譯器，不能只在目前進程裡 `import arcpy`（2026-08-20 在真實 ArcMap 10.3 機器上測出這個問題後修正）
- **MCP 工具介面**：`confirm_commit` 沒有對應的、未過期的 `propose_change` 結果時明確拒絕；`change_token` 不符時明確拒絕；預覽檔案依 job_id 隔離
- **ArcPy/Legacy Adapter**：`propose_change` 不修改原始檔案，`confirm_commit` 原子寫入（先寫暫存檔、成功才覆蓋）
- **需求輸入層**：純文字輸入可產出結構完整的 requirement_spec；`plan_operations` 依 requirement_spec + read_state 產出的操作步驟清單，每一步都是可直接餵給 propose_change 的合法 change_spec（action 落在 v1 支援範圍內）；`translate_revision` 產出的 change_spec 可直接餵給 propose_change
- **授權驗證模組**：授權碼跟本機機器碼不對應時，工具在跑任何 ArcGIS 操作之前就明確拒絕並印出原因，不會跑到一半才失敗；合法授權碼在同一台機器上重複驗證要一致通過
- **錯誤復原機制**：`jobs.db` 損毀時能從備份還原、不會整組 job 歷史遺失；**`runs.db`（網頁控制台的審計本體）同樣能從 `.bak` 還原**（2026-10-29 補，見 `RunStoreRepository.restore_from_backup`）；Legacy Adapter 的 `.mxd` 寫入中途失敗（如磁碟滿、程序被中斷）時原檔案維持寫入前的內容，不會留下半寫壞檔
- **正式產品介面**：CLI/GUI 對缺參數、路徑不存在、授權失敗等常見錯誤都有可讀的中文錯誤訊息，不是讓底層例外的 traceback 直接曝露給使用者

## 6. 數據字段

詳見 `arcgis-automation-v1-spec.md` Child Issue #1 的 SQLite schema（`jobs`、`revisions`、`pending_changes` 三張表）。

## 7. 錯誤狀態

- 找不到 job：`get_job` 回傳 `None`，呼叫端（MCP 工具層）轉成明確錯誤訊息，不拋未捕捉例外
- 機器沒有可用 ArcGIS 環境：Engine Router 拋出 `AdapterNotFoundError`，明確告知使用者
- 變更已過期（超過 15 分鐘未確認）：`confirm_commit` 回傳明確的「已過期，請重新 propose_change」錯誤
- LLM 圖面解析結果不確定：v1 不做自動重試或多輪追問，由使用者重新輸入
- 授權碼跟本機機器碼不對應：拒絕執行，明確告知「這台機器未授權」，不模糊成其他錯誤訊息
- `jobs.db` 損毀：從備份還原，備份也壞掉才視為不可回復（明確告知使用者，不靜默建立空白資料庫蓋過去）
- `runs.db` 損毀：同一語義——`RunStoreRepository.restore_from_backup()` 先驗證備份可讀（含 `runs`／`run_events` 兩表）再覆蓋；驗不過回 `False` 且**不動現場**，不以壞備份覆寫唯一還讀得出來的資料
- `.mxd`/`.aprx` 寫入中途失敗：還原成寫入前的內容，`confirm_commit` 回傳明確的寫入失敗訊息，不是靜默當作成功

## 8. 不做什麼 ⚠️

- 不做 Ollama／本地 LLM 整合
- 不做 Windows-MCP／RPA 保底層的實際實作（設計已定案，暫緩實作）
- 不做多人協作／多使用者權限管理（授權驗證只確認「這台機器有沒有被授權」，不等於多人協作，見 2.）
- 不在本輪擴充新的 MCP 協定能力；既有 `arcmap_mcp_server` 維持驗證與安全治理範圍
- 不做線上授權伺服器（先用離線機器碼綁定，不需要你維運後端，代價是不能遠端撤銷或動態調整授權數量）
- 不做完整商業化安裝精靈（CLI/GUI + PyInstaller 打包已足夠這輪的部署形態）
- 不做多輪對話式追問澄清（單次輸入產出結果，不夠清楚由使用者自己重新輸入）
- **`.lyr`-only 限制是否放寬，尚未決定**：2026-08-29 已證實授權正常的機器上原始資料集完全沒問題，但這台開發機授權仍壞著，放寬 API 合約前要先想清楚怎麼處理「同一份程式碼在不同機器上安全範圍不一樣」這件事，不是單純刪掉檢查

## 8.5 設計決策記錄：UNLICENSED 處理方式

**問題**：部分 ArcMap 安裝（未授權或試用版本）的 `arcpy.ProductInfo()` 回傳 `"NotLicensed"`，但 arcpy 本身仍可正常 import 與執行工具。原版設計對 UNLICENSED 直接拋 `AdapterNotFoundError`，會在這種機器上阻擋所有操作。

**決策**（基於真機驗證）：
- **預設行為**：UNLICENSED → 視為 LEGACY 繼續運作。
- **可選嚴格模式**：設定環境變數 `ARCGIS_ALLOW_UNLICENSED=0` 時恢復原版行為，明確拋 `AdapterNotFoundError`，讓授權過期的使用者看到清楚訊息。
- **不做的事**：不因 ProductInfo() 回傳 NotLicensed 就假設整台機器無法使用 arcpy；也不向使用者隱藏這個事實（error message 會提示可設 env var）。

**原因**：授權驗證（`licensing.py`）走的是另一套離線 HMAC 機綁定機制，跟 `arcpy.ProductInfo()` 無關。兩者同時存在時，`ProductInfo()` 不具決定性；若它返回 NotLicensed 但 arcpy 實際上能正常執行，強行拒絕只會制造假陽性錯誤。

## 8.6 Python 2.7 EOL 風險與遷移方案

> **警告**：Python 2.7 已於 2020 年 1 月 1 日結束官方支援（EOL）。
> ArcMap 10.x 綁定 Python 2.7，未來 Esri 若停止維護 ArcMap 或升級依賴，
> 此路徑將斷裂，無替代方案。

**現有緩解措施**：
- `arcpy_adapter_utils.py` 保持 Python 2/3 雙相容（無 f-string、用 `%` 格式化）。
- Bridge adapter 以 subprocess 隔離，不混用 Python 2/3 程式碼。
- 測試涵蓋 Python 2 語法檢查（`.py` 檔案不含 `f"` / `f'`）。

**遷移路徑（v2 規劃）**：
1. 目標平台：ArcGIS Pro（Python 3.8+），放棄 ArcMap。
2. 逐步取代 `_LEGACY_PYTHON_GLOBS` 中的 Python 2.7 路徑，改用 Pro 的 `arcgispro-py3` 環境。
3. 刪除 `arcpy_legacy_*` 相關 adapter 與 bridge worker，所有 arcpy 呼叫改走 Pro adapter。
4. 時間表：待 ArcMap 授權伺服器正式停服或 Esri 公告停止支援後啟動，預估 v2.0。

## 9. 驗收清單

- [ ] 六個 child issue 各自的 Acceptance Criteria 全部通過（詳見 arcgis-automation-v1-spec.md）
- [ ] 一個真實案例可從「輸入需求」到「ArcGIS Pro 產出圖面」全程跑通，且能微調續改
- [ ] 同一流程在 ArcMap 10.3 或 10.4.1 機器上也能跑通，Engine Router 正確自動偵測
- [ ] 所有 confirm_commit 動作都有對應 job/session 紀錄可查
- [ ] `sh verify.sh` 全綠
- [ ] 未授權機器（機器碼不對應）無法執行任何 ArcGIS 操作，錯誤訊息明確
- [ ] `jobs.db`、`runs.db` 或專案檔寫入失敗有可驗證的復原路徑（不是「理論上應該可以」，要真的測過壞掉後能還原）
- [x] ~~至少一種非 `.lyr` 的原始資料格式可以直接餵給 `add_layer`~~ → **技術驗證證明這台機器不可行**（`.kml` 真機測試跟 `.shp` 一樣無限期卡死），改成「已產出明確的技術驗證報告，說明為何維持 `.lyr`-only」，見上方第 8 節與 ARCH.md 已知限制
