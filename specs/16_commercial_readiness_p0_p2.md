# 實作 SPEC 16 — 商用交付阻擋項目 P0–P2 與五項優先工作

**建立日期**：2026-10-04  
**優先序**：P0 → P1 → P2  
**適用版本**：ArcMap 10.4.1、Python 2.7 bridge、Python 3 MCP / GUI / CLI  
**性質**：商用交付準備規格；先驗證，再修正，再驗收  
**本 SPEC 原則**：不把單元測試、文件或 mock 成功當成 ArcMap 真機成功。

## 1. 目標與完成定義

把目前「有功能原型、可做受控 PoC」提升到「可交付第一家顧問公司試點」，並封閉稽核中發現的 P0–P2 阻擋項目。

完成本 SPEC 後，必須同時滿足：

1. 一條真實 ArcMap 10.4.1 工作流可重複完成 `read_state → propose_change → confirm_commit`。
2. 正式啟動不會誤進 mock 或測試模式。
3. MCP 設定可在乾淨環境重現，且 `ping` / `health_check` 可驗收。
4. agent 檢核有版本化規範、實際執行紀錄與阻擋能力。
5. `execute_raw_arcpy` 有明確權限邊界，預設不暴露任意程式執行。
6. 安裝、授權、診斷、日誌、升級與客戶驗收文件足以支援第一家試點。
7. P2 項目完成後，才可宣稱商用成熟度達到正式收費門檻。

## 2. 現況與已知證據

目前已實際確認：

- `python -m pytest -q -rs`：最近一次 `779 passed, 4 skipped`；3 項為未安裝 pytest-benchmark，1 項為無顯示環境而跳過 Tk GUI 元件測試。
- MCP stdio `initialize` 成功。
- MCP 實際列出 9 個工具。
- `ping` 成功。
- `health_check` 成功回報 ArcMap 10.4.1、ArcInfo、已授權。
- `.mcp.json` 已配置本機 `arcmap` server，並將 `ARCMAP_ALLOW_RAW_ARCPY` 設為 `0`；乾淨環境複製需使用範本並替換路徑。
- `.env` 指定的 `blank_seed.mxd` 不存在。
- 專案根目錄已新增 `AGENTS.md`，工作流執行器會載入並記錄 SHA-256，並以 `agents/schemas/agent_audit.json` 固定 audit 欄位。
- GUI 工作流存在明確 mock 路徑；空白專案路徑可進入離線示範，正式啟動器不再強制測試模式。
- `execute_raw_arcpy` 已預設關閉；只有明確設定 `ARCMAP_ALLOW_RAW_ARCPY=1` 才可執行，正式治理仍需完成完整 workspace 限制。

因此，本 SPEC 的第一優先不是增加 GIS action，而是封閉真機、正式模式、設定、agent 規範與安全五個交付缺口。

## 3. 優先工作排序

| 順序 | 工作項目 | 等級 | 依賴 | 完成後解決的問題 |
|---:|---|---|---|---|
| 1 | ArcMap 10.4.1 真機完整工作流驗收 | P0 | 測試用 `.mxd` 與資料 | 證明核心產品真的能操作 ArcMap |
| 2 | 正式模式與 mock 模式隔離 | P0 | 工作流驗收素材 | 防止客戶看到 mock 成功而誤以為真執行 |
| 3 | 正式 `.mcp.json` 設定與乾淨環境驗證 | P1 | MCP server 可啟動 | 讓 MCP 整合可重現、可部署 |
| 4 | 版本化 `AGENTS.md` 與 agent 審計紀錄 | P1 | 工作流與 agent 節點 | 讓 agent 檢核不是文件宣稱，而是可追蹤控制 |
| 5 | 關閉或限制 `execute_raw_arcpy` | P1 | 權限與部署政策 | 降低任意資料刪除、覆寫與程式注入風險 |

## 4. Phase 0：測試資產與安全前置

### 4.1 目標

建立不會碰觸使用者原始資料的真機驗收環境。

### 4.2 前置條件

- 由使用者提供一份可複製的測試 `.mxd` 副本。
- 測試資料至少包含：一個圖層、一份 CSV、一份 Excel 或 `.xls`、一個可輸出版面。
- 所有輸出寫入專用暫存目錄，不得寫回原始資料夾。
- 明確記錄 ArcMap Python、ArcGIS 版本、授權與機器識別資訊。

### 4.3 驗收條件

- [x] `blank_seed.mxd` 或等價測試複本存在且可讀；目前使用 ArcGIS 10.4.1 安裝內建模板的隔離複本。
- [ ] 原始 `.mxd`、資料集、設定檔 hash 在驗收前後一致。
- [x] 所有輸出檔案都位於驗收工作目錄；`tests/realmachine_stdio_acceptance.py` 實測 PDF 與 preview 均位於隔離暫存目錄。
- [x] 測試目錄可完整清理，且不包含使用者原始檔案；驗收腳本使用 `TemporaryDirectory`，並以原始 seed hash 前後一致作為保護證據。

### 4.4 範圍邊界

不自動建立、覆寫、刪除或修復使用者原始 `.mxd`。若測試素材不足，狀態只能標記為「未驗證」。

## 5. 優先工作 1：ArcMap 10.4.1 真機完整工作流驗收（P0）

### 5.1 目標

透過產品實際使用的 Python 3 → Python 2.7 bridge，完成一條可重複、可查證的完整流程。

### 5.2 驗證入口

至少驗證兩條入口：

1. Python API / CLI：`build_mcp_tools()` → `create_job` → `read_state` → `propose_change` → `confirm_commit`。
2. MCP stdio：`initialize` → `ping` → `health_check` → `read_state` → `propose_change` → `confirm_commit`。

GUI 真實模式列為第三條入口；若 GUI 仍只能走 mock，必須明確標記未通過。

### 5.3 最小測試案例

1. 開啟測試 `.mxd` 並讀取圖層、資料框、版面資訊。
2. 提案一個不覆寫原始專案的版面匯出，例如 PDF 或 PNG。
3. 確認 preview 真實存在且檔案大小大於 0。
4. 執行 `confirm_commit`，確認 revision 遞增。
5. 再次讀取狀態，確認結果與 audit log 一致。
6. 對錯誤圖層、錯誤輸出路徑與逾時案例驗證錯誤分類。

### 5.4 擴充資料案例

- `.lyr` / `.lyrx`
- `.shp`
- CSV 座標表
- `.xls` 座標表
- `.xlsx` 座標表
- 圖層輸出與 PDF / PNG 輸出

### 5.5 驗收條件

- [x] Python API / Legacy Bridge 完整鏈成功 3 次，結果一致；revision_id 為 `1 → 2 → 3`。CLI 已完成授權阻擋驗收，但尚未完成同等變更鏈。
- [x] MCP stdio 完整鏈成功 3 次，結果一致；底層 `read_state → propose_change → confirm_commit` 已成功，並新增 `run_workflow` 工作流工具。三次均由實際 `.venv-mcp` stdio client 列出 10 個工具，`initialize`、`ping`、`health_check`、真實 `run_workflow(read_state → export_layout)` 均成功，結果皆為 `2/2`、`failure_count=0`、有效 PDF；`confirm_commit` 的 revision 遞增仍以既有真機鏈證據為準。
- [x] 原始 seed `.mxd` hash 未改變；隔離測試副本 hash 改變且回傳 `revision_id=1`，由 `tests/realmachine_stdio_acceptance.py` 實測。
- [x] PDF 可被檔案檢查工具讀取（`%PDF` magic bytes、檔案存在且在隔離工作目錄）；PNG preview 也由 MCP propose/confirm 鏈產生並受 preview dir 隔離。
- [x] `.xls` 由 ArcMap worker 原生處理，未被 Python 3 套件錯誤攔截；以 workspace-relative `chdir + basename` workaround 完成 3 次真機 `read_state → add_xy_table`，均 `2/2 success`。
- [x] CSV 座標資料預設輸出到中文工作路徑成功；修正 ArcMap 10.4.1 staging shapefile 的 `ListFields/Describe` 相容性問題後，隔離 stdio 真機驗收以中文輸入／輸出目錄與 `coordinates.csv`（`x,y,name`）成功，`add_xy_table` 與 commit `2/2 success`，產生 `.shp/.shx/.dbf/.prj/.cpg`。
- [x] `doctor` 已檢查 `xy_ascii_staging` 的存在性與可寫性；未配置可寫 staging 時明確回報 warning/fail，不假裝 CSV 真機可用。
- [x] 失敗時沒有假 revision、假 preview 或殘留 pending change；既有 adapter failure／unsupported option 測試與真機驗收腳本均驗證失敗不宣稱提交。
- [x] 每次執行均有耗時、輸入、輸出、錯誤類型與可靠 audit log；Windows rollover 競爭已以延後輪替策略修正，仍需長時間壓力測試。
- [x] 結果記錄於 `project_state.md`，包含 `test_assets/blank_seed.mxd` 識別、hash、ArcGIS 版本與真機結果。

### 5.6 影響檔案

| 檔案 | 預期變更 |
|---|---|
| `tests/realmachine/` 或等價驗證腳本 | 新增真機驗證，不納入一般 CI 自動執行 |
| `project_state.md` | 記錄實測結果與環境 |
| `src/arcgis_automation/adapters/` | 只有真機發現 bug 才修改 |
| `arcmap_mcp_server/` | 只有 MCP 真機鏈發現 bug 才修改 |

## 6. 優先工作 2：正式模式與 mock 模式隔離（P0）

### 6.1 目標

讓使用者能明確知道目前是「真實 ArcMap 執行」或「離線示範」，正式啟動預設不得進入 mock。

### 6.2 行為規格

- 正式啟動器不得設定 `ARCGIS_TEST_MODE=1`。
- mock 模式只能由明確的 `--test`、`--demo` 或獨立測試啟動器啟用。
- 沒有 `.mxd`、ArcMap runtime、授權或 MCP 依賴時，正式模式必須阻止執行。
- UI 必須顯示模式標籤：`真實 ArcMap` 或 `離線示範`。
- mock 結果不得寫入正式 audit log 或 revision store。
- CLI 與 GUI 必須使用同一套模式判斷與錯誤分類。

### 6.3 驗收條件

- [x] 雙擊正式啟動器時，環境變數不是 `ARCGIS_TEST_MODE=1`。
- [x] 正式 CLI 在缺少 `license.key` 時顯示阻擋原因並以 exit code 1 結束；GUI 真實模式仍待獨立驗收。
- [x] 只有明確指定 demo 參數或手冊頁明確選取「離線示範」時才使用 mock；手冊頁預設為「真實 ArcGIS」。
- [x] UI、CLI 輸出都顯示執行模式；手冊工作流新增真實／離線模式標籤，CLI 錯誤與啟動流程已有模式說明。
- [x] mock 不產生真實 revision、真實 ArcGIS 輸出或正式 audit record；mock workflow 明確掛 deterministic local LLM stub，並以 API 測試驗證 agent workflow 回傳 `job_id=null`、`agent_audits=[]`。
- [x] 手冊工作流的新手介面直接顯示「真實 ArcGIS」／「離線示範」，並在真實模式缺少專案時阻擋，不以空白路徑猜測模式。

### 6.4 影響檔案

- `啟動 ArcGIS 自動化操控.bat`
- `run_full_flow.bat`
- `real_flow_cli.py`
- `real_flow_gui_main.py`
- `gui_workflow.py`
- `gui_workflow_tabs.py`
- `tests/test_launch_mode.py`（新增）

## 7. 優先工作 3：正式 `.mcp.json` 設定與乾淨環境驗證（P1）

### 7.1 目標

讓 Codex、Claude Desktop 或其他支援 MCP 的 client 能以版本化設定啟動 `arcmap_mcp_server`。

### 7.2 設定要求

- 使用 `.venv-mcp\Scripts\python.exe` 或可配置的 Python 3.10+ runtime。
- server 啟動路徑使用絕對路徑或由安裝器產生。
- 不把 API key、授權碼或個人路徑以秘密方式提交到 repository。
- 設定檔範本與客戶實際設定分離。
- Windows 路徑、空白路徑、中文路徑都必須驗證。

### 7.3 驗收流程

1. 在乾淨暫存目錄建立安裝後設定。
2. 啟動 stdio client。
3. 執行 `initialize`。
4. 確認列出 10 個工具（含 `run_workflow`）。
5. 執行 `ping` 與 `health_check`。
6. 使用測試 `.mxd` 執行 `read_state`。

### 7.4 驗收條件

- [x] `.mcp.json` 不再為空設定。
- [ ] 乾淨環境可成功啟動。
- [x] MCP handshake、tool listing、`ping`、`health_check` 全部成功；實際 stdio client 列出 10 tools（含 `run_workflow`），health 回報 ArcGIS 10.4.1／ArcInfo／licensed。
- [x] 錯誤啟動時能指出 Python 或 server 路徑；已分別驗證不存在的 Python executable 與不存在的 server script。
- [x] 文件中的 MCP 設定與實際測試設定一致；本機與三份範例由 `tests/test_mcp_config.py` 驗證。

## 8. 優先工作 4：版本化 `AGENTS.md` 與 agent 審計紀錄（P1）

### 8.1 目標

將 agent 檢核從「程式內 prompt 與測試」提升為可版本控制、可追蹤、可阻擋的治理機制。

### 8.2 必要內容

新增並版本化：

- `AGENTS.md`：全域規範、語言、安全、資料路徑、禁止行為。
- `agents/roles/`：GIS、程式碼、資安、資料品質、工作流、測試角色。
- `agents/policies/`：危險 action、路徑、覆寫、授權與輸出政策。
- `agents/schemas/agent_audit.json`：執行紀錄格式。

### 8.3 執行要求

- 工作流開始時載入規範版本。
- 每個 agent node 記錄 role、policy version、輸入 hash、結果、findings、是否阻擋。
- agent 失敗或回傳 blocker 時，工作流不得進入 `confirm_commit`。
- mock LLM 只能用於測試；正式模式必須使用實際 agent client 或明確拒絕。
- agent 檢核不應只依賴 prompt；路徑穿越、任意執行、覆寫等規則必須由程式硬性檢查。

### 8.4 驗收條件

- [x] `AGENTS.md` 存在且被工作流載入。
- [x] 修改 `AGENTS.md` 後，版本 hash 會出現在 audit record。
- [x] agent blocker、critical finding 或 agent 失敗時，後續 action 不會進入 `confirm_commit`。
- [x] 5 個 agent node（code review、security audit、data quality、workflow validation、test generation）均有成功案例與失敗／阻擋案例；新增 test generation blocker 會阻止下游 ArcGIS action。
- [x] 任一 agent blocker 都能阻止後續 ArcGIS action 與 `confirm_commit`；`tests/test_workflow_executor.py` 驗證 `confirm_commit.assert_not_called()`。
- [x] workflow REST 與 stdio `run_workflow` 均以 job_id 綁定執行結果與 agent audit；REST 有 SQLite reopen 驗收，stdio 真機 workflow 已回傳 job_id、success、steps、agent_audits。含 agent node 的真機 LLM 決策仍需配置 LLM endpoint 才能驗收。
- [x] LLM 回答只作為 finding 輸入，DAG、路徑與 blocker gate 由程式規則判定；已有 malformed LLM output 與路徑穿越測試。

## 9. 優先工作 5：關閉或限制 `execute_raw_arcpy`（P1）

### 9.1 目標

在沒有明確管理員授權時，禁止任意 ArcPy 程式碼執行。

### 9.2 預設政策

- 正式模式預設關閉 `execute_raw_arcpy`。
- 測試模式可用，但只能指向測試 workspace。
- 若保留正式開關，必須由管理員設定、記錄操作者、用途、code hash、輸入輸出與結果。
- 禁止操作 workspace 外路徑。
- 禁止刪除、格式化、任意 shell、程序啟動與修改授權設定。
- 執行必須有硬性 timeout 與子行程終止。

### 9.3 建議分級

| 等級 | 行為 | 政策 |
|---|---|---|
| L0 | `ping`、讀取狀態 | 允許 |
| L1 | 白名單 GIS action | 允許，需 audit |
| L2 | 複合工作流 | 需預覽與確認 |
| L3 | raw ArcPy | 預設拒絕，管理員明確開啟 |
| L4 | 刪除、覆寫、外部程序 | 永久拒絕或人工接管 |

### 9.4 驗收條件

- **廢止（KF-021 更正，2026-10-14）**：本節原五項 raw ArcPy 相關勾選（正式模式呼叫拒絕／`ARCMAP_RAW_WORKSPACE_ROOT` 白名單／root 外路徑與危險 API 拒絕／L3 code hash／raw 預設拒絕）**描述的控制在碼上已不存在**——raw ArcPy 公開出口已於 KF-005 完整移除，`ARCMAP_RAW_WORKSPACE_ROOT` 全 repo grep 零命中。這些勾選是移除時未同步更新的文件殘留，不構成任何現行防護，原樣保留會誤導交付審閱。現行對應控制：路徑邊界為 `ARCGIS_WORKSPACE_ROOT`（KF-015/SA-01：共用 helper、三處 enforcement、真機穿越驗收 5/5 PASS）；危險輸入阻擋由 adapter 層 `_validate_where_clause`／`_validate_calc_expression` 承擔（tests/test_security_and_utils.py）。
- [x] runner timeout 路徑已驗證：`TimeoutExpired` 後呼叫 `kill()`、再次 `communicate()`，並進入暫存目錄清理；已用 ArcGIS 10.4.1 Python 2.7 執行 `import arcpy; time.sleep(10)`、設定 1 秒 timeout，實際回傳 `TimeoutError`、exit code `-1`，且暫存目錄已清除。Windows WMI 程序列舉受權限拒絕，故不宣稱完成獨立程序清單驗證。（KF-020 已順帶硬化：暫存目錄改 `mkdtemp` 原子建立，消除同秒並發互毀。）

## 10. 其餘 P1 項目

### 10.1 文件與實作狀態一致性

更新 `ARCH.md`、`PRD.md`、`HANDOFF_CLAUDE_CODE.md`、`arcmap_mcp_server/README.md`，統一標記：

- 已有程式碼
- 單元測試通過
- MCP 真機通過
- ArcMap 真機通過
- 商用可承諾

驗收：文件不再宣稱 MCP 未實作；每個能力都有證據等級。

### 10.2 授權與啟動流程整合

- 正式 CLI / GUI 啟動時執行授權檢查。
- `ARCGIS_TEST_MODE` 不得繞過正式授權。
- 未授權、授權過期、機器碼不符必須阻止 ArcGIS 操作。
- 驗收：未授權 fixture 不會建立 job、preview 或 revision。

### 10.3 輸出與覆寫安全

- 所有 output path 經統一白名單與 workspace 檢查。
- 明確處理既有檔案：拒絕、另存或人工確認。
- 驗收：所有 action 對 path traversal、外部磁碟、同名覆寫都有測試。

## 11. P2 項目

### 11.1 效能與併發

- 建立 10 / 100 / 500 MB 與不同圖層數的 `.mxd` 基準。
- 記錄 read、preview、commit、export 耗時。
- 明確標示單機單工限制；未支援併發時必須拒絕第二個 job。

### 11.2 安裝與部署

- 產生正式安裝包或可驗證 ZIP。
- 包含 Python runtime 需求、ArcMap 檢查、MCP 設定產生、授權檢查與卸載說明。
- 安裝後一鍵執行 doctor、ping、health check。

### 11.3 維運與支援

- 提供診斷包：版本、環境、MCP、ArcMap、授權摘要、最近錯誤與 audit 摘要。
- 不輸出 API key、授權碼或完整敏感資料。
- 定義版本號、升級、rollback、相容性矩陣與支援窗口。

### 11.4 文件與教育訓練

- 快速開始：安裝、授權、第一個工作流。
- 新手錯誤處理：如何分辨 mock / real、如何提供 `.mxd`、如何取得診斷包。
- 顧問交付手冊：客戶環境檢查、資料備份、驗收、交接。

### 11.5 測試品質

- 將真機測試與 mock 測試分開標記。
- 所有 skipped 測試必須有明確原因與替代驗證；目前 3 個 benchmark 缺依賴，1 個 Tk GUI 缺少顯示環境。
- 增加 Windows GUI、MCP clean install、ArcMap 10.4.1 regression suite。
- benchmark 不得停留在 `benchmark(lambda: None)` placeholder。

## 12. 建議實作順序與停止點

### Sprint 1：P0 真機與正式模式

1. 完成 Phase 0 測試素材。
2. 完成真機完整工作流。
3. 隔離正式 / mock 模式。
4. 若真機工作流失敗，停止新增功能，先修復阻塞原因。

### Sprint 2：P1 可重現與治理

1. 補 `.mcp.json`。
2. 建立 `AGENTS.md` 與 audit schema。
3. 限制 raw ArcPy。
4. 更新文件狀態矩陣。

### Sprint 3：P2 交付能力

1. 安裝與部署。
2. 診斷與維運。
3. 效能與併發限制。
4. 教育訓練與顧問驗收包。

## 13. 整體驗收門檻

### 試點客戶門檻

- [ ] P0 全部關閉。
- [ ] 優先 5 項至少完成前 4 項；raw ArcPy 未完成時必須正式關閉。
- [x] 真機完整工作流成功 3 次；三次均由指定 `.venv-mcp` 執行隔離複本驗收，結果一致為 `2/2 success`。
- [x] 客戶測試資料不被覆寫；三次驗收均確認原始 `blank_seed.mxd` hash 前後一致。
- [x] 有可交付的安裝、操作與故障排除文件；包含 `快速開始.md`、`客戶試點驗收清單.md`、`SUPPORT_MATRIX.md` 與診斷包入口。

### 正式收費門檻

- [ ] P0、P1 全部關閉。
- [ ] P2 安裝、維運、支援與版本管理完成。
- [ ] 至少 2 台同版本 ArcMap 10.4.1 機器驗證成功，或明確限制為單一已驗證環境。
- [ ] 安全審查通過，raw ArcPy 預設關閉。
- [ ] 顧問公司可在不依賴開發者的情況下完成安裝與第一條工作流。

### 商用正式門檻

- [ ] 至少一家試點客戶完成驗收。
- [ ] 至少一輪升級與 rollback 演練成功。
- [ ] 有支援窗口、診斷包、版本相容矩陣與事故處理流程。
- [ ] 所有對外宣稱都能對應到真機、測試或文件證據。

## 14. 不在本 SPEC 範圍

- 不新增大量 GIS action。
- 不宣稱支援全部 ArcPy / 1900+ GP tools。
- 不做多租戶 SaaS。
- 不做無限制並行執行。
- 不修改 ArcGIS 授權或外部部署環境。
- 不覆寫、刪除或修復使用者原始 `.mxd`、資料集、設定檔或授權檔。
