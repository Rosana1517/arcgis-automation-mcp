# Code Review / 驗收報告

## 結論

- **專案 / 版本 / commit / 變更範圍**：ArcGIS 自動化操控（ArcMap 10.4.1 雙引擎自動化）。
  未提交 commit（工作區變更，`git status` 44 項＝23 modified ＋ 21 untracked，其中本輪新增 10 項：`plan_params.py`、`config.py`、`test_bridge_plan_params.py`、`test_qgis_worker_streaming.py`、`test_bridge_run_runtime_view.py`、`test_run_store_backup.py`、`test_add_layer_source_parity.py`、`test_gui_redlines.py`、`test_unified_config.py`、`CODE-REVIEW-2026-10-29-R3.md`）。
  範圍＝UX 審計行動清單 **P0-1～P0-6、P1-7～P1-10 共 10 條**，對應
  `deliverables/engineering-assurance/ux-audit-fullflow-2026-10-29.md`。
- **審查判定**：**BLOCK（就產品發佈而言）**。本輪 10 條修復本身 **FIXED VERIFIED**（各帶機械測試），
  但 `GUI_BACKEND_CONTRACTS.md §3` 第 6 條（GUI 兼任 Orchestrator）明文要求「現況違規必須移除」，
  本輪只把它登記進棘輪基線、未移除 → FINDING-001（P1）仍 OPEN。
- **風險分級**：**HIGH**（變更觸及授權閘門、路徑邊界政策、兩段式執行閘門、審計存儲）
- **P0 / P1 / P2 / P3**：0 / 1 / 4 / 2
- **核心阻塞與下一步（3 項）**：
  1. FINDING-001：把工作流執行搬出 GUI 進程（`POST /api/workflow/run`），GUI 只訂閱事件；
     完成後從 `tests/test_gui_redlines.py` 的 `_BASELINE` 刪掉那兩條 R6。
  2. FINDING-002／004：`executable_dir()` 一名兩義、`verify_status.py` 恰 300 行零餘裕——兩者都是
     下一次改動就會踩到的地雷，優先於功能開發處理。
  3. FINDING-003：`.env.example` 未分段標示「橋接只吃 `LLM_`」，使用者照填不會生效。

---

## 八大關卡

| 關卡 | 狀態 | 證據 / 缺口 |
|---|---|---|
| 1 需求 | PASS（限 10 條） | 10 條逐條有對應測試檔與綠燈，見「需求追蹤」。缺口：§3-6 不在這 10 條內，另列 FINDING-001 |
| 2 邊界 | PASS | 參數白名單拒絕未知鍵／非正數／非公尺單位（`test_bridge_plan_params.py` 19 passed）；空值＝沿用預設；`.env` 缺檔不拋例外（`test_missing_env_file_is_not_an_error`）；`read_first_value` 三態區分「不存在／空檔」（3 案） |
| 3 安全 | PASS | `.env` 不得設定 `ARCGIS_LICENSE_*`（`SECURITY_KEYS`，2 案）；橋接只取 `LLM_` 前綴、不繼承 `ARCGIS_PREVIEW_DIR`（避免照文件填反而起不來）；`plan` 的 `merge_params` 在 `preview()` 與 `assess_risk()` **之前**執行，digest 與風險都涵蓋合併後引數；`execute` 服務端重算風險，前端送的 risk 丟棄 |
| 4 效能 | PASS | 未新增輪詢端點；`GET /api/runs/<id>` 走既有 `list_runs()`（已批量）；`config` 載入為啟動一次性 I/O |
| 5 維護 | CONDITIONAL | 新增 `config.py` 收斂三軌配置、`licensing` 收斂授權路徑（消除「兩個真相」）。扣分：FINDING-002 同名異義、FINDING-004 零餘裕、FINDING-006 pro 端 docstring 與程式碼矛盾 |
| 6 測試 | PASS | 安全電池 1429 passed／含 EXE 護欄 1437 passed／mypy 73 files 無錯／ruff `src tests` 全綠；新增 7 個測試檔 122 案（plan_params 19／qgis_worker_streaming 3／run_runtime_view 7／run_store_backup 5／add_layer_source_parity 54／gui_redlines 13／unified_config 21） |
| 7 監控回滾 | CONDITIONAL | `verify_status.py` 現在把 `deselected` 實測值印進快照、0 就標紅；`runs.db` 補備份/還原。缺口：FINDING-005「全集」命令會驅動真機、可能掛住 900s |
| 8 責任驗收 | BLOCK | FINDING-001 未解，不得宣稱「紅線合規」 |

---

## 問題清單（按 P0→P3 排序）

### FINDING-001 — P1 — GUI 紅線第 6 條（GUI 兼任 Orchestrator）仍違規，契約明文要求移除

- **位置**：`gui_workflow.py:108-137`（`run_workflow_real_bg`）、`gui_workflow.py:76-105`（`run_workflow_bg`）
- **需求／預期行為**：`GUI_BACKEND_CONTRACTS.md §3` 第 6 條——「GUI 兼任 Orchestrator
  （`gui_workflow.py:124-134`、`workflow_server.py:138-162` 的現況違規**必須移除**）」。
  §1 查詢契約要求 GUI 只能查 `EnvironmentStatus`；§4-3 要求三閘門走 `application_service`。
- **現況／錯誤及影響**：GUI 進程直接 `detect_environment()` → `jobs_store.open_or_restore()` →
  `build_mcp_tools()` → `store.create_job()` → `execute_workflow()`。GUI 因此持有 store 與引擎探測結果，
  繞過查詢契約與三閘門；`supports_hard_kill`、取消語義、審計留痕都落在 GUI 之外。
- **證據**：`tests/test_gui_redlines.py` 的 `_BASELINE` 含
  `("R6", "gui_workflow.py", "run_workflow_real_bg")` 與 `("R6", "gui_workflow.py", "run_workflow_bg")`。
  掃描命令：`pytest -m "not realmachine and not gp"` → 1437 passed；**綠燈只代表「沒有新增違規」**。
  已於 `GUI_BACKEND_CONTRACTS.md §3.1` 明確寫下這層區別。
- **建議最小修復**：把工作流執行搬到橋接（新增 `POST /api/workflow/run`，沿用既有兩段式
  digest 閘與 `bridge_audit.log`），GUI 只訂閱 `RunState` 事件。屬架構級，需單獨排程，不宜混在本輪。
- **應補測試／驗證步驟**：把兩條 R6 從 `_BASELINE` 刪除後，`test_no_unregistered_violation` 與
  `test_baseline_is_not_stale` 必須同時保持綠燈（即 `_scan_all()` 真的不再命中）。
- **狀態**：**OPEN**（本輪未引入，僅使其可見並可被機械攔阻）

### FINDING-002 — P2 — `executable_dir()` 一名兩義

- **位置**：`src/arcgis_automation/licensing.py:212-220`（本輪新增）vs `real_flow_core.py:71-76`（既有）
- **需求／預期行為**：同名函式應指向同一概念。
- **現況／錯誤及影響**：兩個同名函式回傳不同目錄——`licensing.executable_dir()` 在開發機是
  `src/arcgis_automation`（`license-secret.key` 所在），`real_flow_core.executable_dir()` 是 repo 根
  （`.env` 所在）。frozen 後兩者同為 `sys.executable` 的父目錄，所以只在開發機分岔。
  影響：下一個人改授權或 `.env` 查找時，很容易拿錯那一個。
- **證據**：`tests/test_bridge_license_gate.py::test_candidate_paths_order` 現在斷言候選清單第 3 項是
  `.../src/arcgis_automation/license.key`——與 `real_flow_core` 的 `.env` 位置不同一個目錄。
- **建議最小修復**：`real_flow_core.executable_dir()` 改為委派 `licensing.executable_dir()`，
  或把 `real_flow_core` 那個改名 `dotenv_dir()` 並在 docstring 標明差異。
- **應補測試／驗證步驟**：加一條斷言兩者相等（或明確不相等並寫理由）。
- **狀態**：OPEN

### FINDING-003 — P2 — `.env.example` 未分段，使用者照填對橋接不生效

- **位置**：`gui-redesign/bridge/http_api.py:266-276`（`allow_prefixes=("LLM_",)`）、`.env.example`
- **需求／預期行為**：設定檔範例應標明每個鍵對哪些入口生效。
- **現況／錯誤及影響**：橋接只從 `.env` 取 `LLM_` 前綴（這是刻意的：橋接自己擁有工作區／預覽目錄佈局，
  若吃 `.env` 的 `ARCGIS_PREVIEW_DIR`，該路徑幾乎必然落在橋接政策根外 → 組裝階段拋
  `PreviewDirOutsideWorkspaceError`，等於「照文件填 `.env` 反而起不來」）。
  但 `.env.example` 與 `SUPPORT_MATRIX.md` 未同步說明，使用者會以為 `ARCGIS_PREVIEW_DIR` 對橋接有效。
  已在 `快速開始.md:92-97` 補註，其餘兩處未補。
- **證據**：`快速開始.md` 該段；`tests/test_unified_config.py::test_allow_prefixes_limits_what_env_file_can_set`
- **建議最小修復**：`.env.example` 分兩段：「CLI／EXE 與橋接（`LLM_*`）」與「僅 CLI／EXE」。
- **應補測試／驗證步驟**：文件類，無自動測試；以人工核對三段文件一致。
- **狀態**：OPEN

### FINDING-004 — P2 — `verify_status.py` 恰好 300 行，零餘裕

- **位置**：`verify_status.py`（`wc -l` = 300）
- **需求／預期行為**：`tests/test_file_size_limit.py` 上限 ≤300，全專案無豁免。
- **現況／錯誤及影響**：目前合法但零餘裕——下一個人加一行就紅。而這支腳本是 `AGENTS.md R3`
  指定的唯一狀態真相來源，卡住它等於卡住所有宣判。
- **證據**：`wc -l verify_status.py` → `300`；`pytest tests/test_file_size_limit.py` → 1 passed。
- **建議最小修復**：把 markdown 渲染段抽成 `verify_status_report.py`（純函式，好測）。
- **應補測試／驗證步驟**：抽出後 `pytest tests/test_verify_status_parsing.py` 與
  `python verify_status.py` 皆須維持行為不變。
- **狀態**：OPEN

### FINDING-005 — P2 — 「測試全集」命令會驅動真機、可能掛住 900s

- **位置**：`AGENTS.md`「測試全集（單一命令）」章節；`verify_status.py --full`
- **需求／預期行為**：文件給的命令應讓人知道會發生什麼。
- **現況／錯誤及影響**：全集＝不帶路徑的 `pytest`，內含 `realmachine` 標記的測試——那批以
  subprocess 驅動真機驗收腳本，GP 卡死時整輪 900s 超時。`--full` 的 argparse help 寫了
  "may hang"，但 `AGENTS.md` 那張表只寫「不帶路徑」，沒寫「會驅動真機」。
- **證據**：`verify_status.py:161-163`（`--full` help）；`AGENTS.md` 該節表格。
- **建議最小修復**：`AGENTS.md` 該節補一句「全集會驅動真機，卡住是預期；日常請用安全電池」。
- **應補測試／驗證步驟**：文件類，人工核對。
- **狀態**：OPEN

### FINDING-006 — P3 — pro 端 `resolve_add_layer_source` 的 docstring 與程式碼矛盾（既有缺陷）

- **位置**：`src/arcgis_automation/adapters/arcpy_pro_data_sources.py:44-99`
- **需求／預期行為**：docstring `:54` 說 `.gdb\roads` 庫內要素類原樣回傳；`:19` 說庫根
  「必須給可行動的錯誤而不是把根目錄原樣回傳」。
- **現況／錯誤及影響**：①`:69` 的 `os.path.exists` 對庫內要素類恆為 False（真機實證：FC 在磁碟上
  不是獨立項目），所以 `:89` 的 `.gdb/.mdb` 分支**永遠到不了**——Pro 端對庫內 FC 一律拋
  `ProjectNotFoundError`，與 docstring 相反。②`:95` 對庫根 `return data_path`，與 `:19` 相反。
- **證據**：`tests/test_add_layer_source_parity.py::test_pinned_outcome[pro-gdb_fc]` 期望
  `("raise", "ProjectNotFoundError")`，而 legacy／MCP 皆回原路徑；`_DIVERGENCES["gdb_fc"]` 記錄了原因。
- **建議最小修復**：**不建議現在改**。本機無 Pro 授權、無真機可驗，改動只會把一種未驗證狀態
  換成另一種。應在 `capability-matrix` 標明此缺口，待有 Pro 機器時一併修並補真機驗收。
- **應補測試／驗證步驟**：取得 Pro 機器後，真機跑 `add_layer` 對 `foo.gdb\fc` 與 `foo.gdb` 各一次。
- **狀態**：UNVERIFIED（無真機，環境限制）

### FINDING-007 — P3 — `test_gui_redlines` 的綠燈容易被誤讀為「紅線已合規」

- **位置**：`tests/test_gui_redlines.py` 模組 docstring、`GUI_BACKEND_CONTRACTS.md §3.1`
- **需求／預期行為**：測試通過的語義必須無歧義。
- **現況／錯誤及影響**：基線含 13 條現存違規，測試綠燈只代表「沒有新增」。已用 docstring 與契約
  文件雙重寫明，但只看 CI exit code 的人仍可能誤讀成合規。
- **證據**：`_BASELINE` 13 條；`GUI_BACKEND_CONTRACTS.md §3.1` 末段。
- **建議最小修復**：讓 `test_no_unregistered_violation` 在通過時仍輸出警告（pytest 的
  `record_property` 或 `warnings.warn`），讓綠燈旁邊有字。
- **應補測試／驗證步驟**：`pytest tests/test_gui_redlines.py -q -W always` 應看到該警告。
- **狀態**：OPEN（低）

---

## 驗證記錄

| 檢查項目 | 命令 | 結果 | 重要輸出 / 原因 |
|---|---|---|---|
| 全量安全電池 | `"C:\Program Files\Python39\python.exe" -m pytest -m "not realmachine and not gp and not dist_smoke" -q -p no:cacheprovider` | **PASS** | `1429 passed, 3 skipped, 11 deselected in 68.25s` |
| 全量＋EXE 護欄 | 同上，改 `-m "not realmachine and not gp"` | **PASS** | `1437 passed, 3 skipped, 3 deselected in 71.10s` |
| 型別檢查 | `python -m mypy` | **PASS** | `Success: no issues found in 73 source files` |
| 靜態檢查 | `python -m ruff check src tests` | **PASS** | `All checks passed!`（與 `scripts/precommit_gate.py` 同範圍） |
| 檔案行數 | `pytest tests/test_file_size_limit.py` | **PASS** | 1 passed；`verify_status.py` = 300 行（零餘裕，見 FINDING-004） |
| 狀態快照生成 | `python verify_status.py` | **PASS** | `0 failed / 1408 passed / 3 skipped / 11 deselected`；`.tmp/status_snapshot_20261029_223903.md` |
| EXE 重建 | `$env:PATH="C:\Program Files\Python39;$env:PATH"; & .\build_exe.ps1`（先清 `build/` 分析快取） | **PASS** | `Building Analysis because Analysis-00.toc is non existent` → 全量重分析；exit 0；兩顆 EXE 產出 |
| EXE 新舊度 | `pytest tests/test_dist_exe_smoke.py` | **PASS** | 8 passed（重建前為 2 failed，落後 1 檔 `src/arcgis_automation/run_store.py`） |
| 新增測試：參數白名單 | `pytest tests/test_bridge_plan_params.py` | **PASS** | 19 passed |
| 新增測試：事件串流 | `pytest tests/test_qgis_worker_streaming.py` | **PASS** | 3 passed（`_SlowAdapter` 證明阻塞前先送開跑事件） |
| 新增測試：runtime 視圖 | `pytest tests/test_bridge_run_runtime_view.py` | **PASS** | 7 passed |
| 新增測試：存儲備份 | `pytest tests/test_run_store_backup.py` | **PASS** | 5 passed |
| 新增測試：add_layer parity | `pytest tests/test_add_layer_source_parity.py` | **PASS** | 54 passed（13 case × 3 實作 + 4 條結構斷言） |
| 新增測試：GUI 紅線 | `pytest tests/test_gui_redlines.py` | **PASS** | 13 passed（含 7 條規則的合成片段自檢） |
| 新增測試：統一配置 | `pytest tests/test_unified_config.py` | **PASS** | 21 passed |
| ArcMap 真機全鏈 | — | **NOT RUN** | 授權層故障：`import arcpy` → `RuntimeError: NotInitialized`。P0-3／P0-5 的真機效果（參數真的改變 buffer 距離、12 秒內有事件）因此未驗 |
| ArcGIS Pro 路徑 | — | **NOT RUN** | 本機無 Pro 授權，只有 mock 覆蓋 |
| tkinter 真實模式 modal | — | **NOT RUN** | 會阻塞，需人工操作 |
| `--full` 全集 | `pytest`（不帶路徑） | **NOT RUN** | 會驅動真機 GP 腳本，依 `verify_status.py` 設計刻意不自動跑 |

---

## 需求追蹤

| 需求 ID | 對應程式 | 對應測試 | 結論 |
|---|---|---|---|
| P0-1 反向指引 | `快速開始.md:43/149/常見狀況表` | 人工核對三處 | FIXED VERIFIED（文件類） |
| P0-2 啟動器 | `gui-redesign/bridge/start_console.bat` | 端到端實跑 `rc=0`、CWD 正確、無亂碼 | FIXED VERIFIED |
| P0-3 參數白名單 | `bridge/plan_params.py`、`bridge/service.py:plan()`、`http_api.py:/api/plan`、`arcgis-console.html` 參數列 | `test_bridge_plan_params.py`（19） | FIXED VERIFIED（真機效果 NOT RUN） |
| P0-4 runtime 驅動 | `arcgis-console.html`（`runtimeLabel`／`mapEvent`／`phaseText`） | `test_bridge_run_runtime_view.py`（7） | FIXED VERIFIED |
| P0-5 事件串流 | `qgis_worker._execute_events()`（generator）、`http_api.py:GET /api/runs/<id>` | `test_qgis_worker_streaming.py`（3）、`test_bridge_run_runtime_view.py` | FIXED VERIFIED |
| P0-6 審計備份 | `run_store.py`（`_backup_before_write`／`restore_from_backup`）、`SUPPORT_MATRIX.md`、`PRD.md` | `test_run_store_backup.py`（5） | FIXED VERIFIED |
| P1-7 add_layer parity | （不改實作）`tests/test_add_layer_source_parity.py` | 54 passed | FIXED VERIFIED |
| P1-8 GUI 紅線 | `tests/test_gui_redlines.py`、`GUI_BACKEND_CONTRACTS.md §3.1` | 13 passed | FIXED VERIFIED（測試本身）；紅線合規 **FAIL**（FINDING-001） |
| P1-9 測試全集 | `verify_status.py`、`AGENTS.md` 新章節 | `test_verify_status_parsing.py`（12） | FIXED VERIFIED |
| P1-10 配置與授權路徑 | `src/arcgis_automation/config.py`、`licensing.py`、`license_gate.py`、`real_flow_core.py`、`env_bootstrap.py` | `test_unified_config.py`（21） | FIXED VERIFIED |

---

## 未驗證範圍、限制與風險接受

- **ArcMap 真機全鏈 NOT RUN**：授權層 `RuntimeError: NotInitialized`，全線 GP 不可用。因此
  P0-3「參數真的改變 buffer 距離」與 P0-5「12 秒內有事件」只有單元／契約層證據，
  **沒有真機時序證據**。依 `AGENTS.md R7`，這只能記為「as of 2026-10-29 未驗」，不得寫成已修復。
- **Pro 端 NOT RUN**：無授權，FINDING-006 因此維持 UNVERIFIED。
- **`plan_params` 的邊界防線是下游的**：`merge_params` 本身不檢查工作區邊界，靠
  `assess_risk()`（輸出界外 → danger）與 `execute` 的人工核准兜住。這是既有設計，本輪未改動，
  但讀者不應把 `plan_params` 當成路徑守衛。
- **`.env` 對橋接的效力刻意受限**：只取 `LLM_`。若日後要讓橋接吃更多鍵，必須先解決
  `stage_workspace()` 反向覆寫 `ARCGIS_WORKSPACE_ROOT` 與 `ARCGIS_PREVIEW_DIR` 的衝突，
  否則會重現「照文件填反而起不來」。
- **本輪審查者與實作者為同一模型**：這是流程上的獨立性缺口。`universal-code-review` 明示
  獨立模型不能取代測試——本報告的結論強度因此受限於上表的實跑證據，而非審查者的判斷。

---

## 交付決策與責任

- **阻擋交付的事項**：
  1. **FINDING-001（P1）**：§3-6 GUI 兼任 Orchestrator 未移除。產品主打「可稽核」，
     GUI 進程自建 job 並直接跑 `execute_workflow` 使審計鏈在該入口斷開。**不得對外宣稱紅線合規。**
- **可延期的事項與責任人**：
  - FINDING-002／003／004／005（P2）→ 建議在下一輪功能開發**之前**處理，因為它們都會在
    下一次改動時立刻咬人（同名異義、文件不同步、零餘裕、會掛住的命令）。責任人：本專案主理人。
  - FINDING-006（P3／UNVERIFIED）→ 待取得 Pro 機器，與 capability-matrix 缺口一併處理。
  - FINDING-007（P3）→ 有空再加。
- **本輪 10 條修復的處置**：各自有測試證據，**可合入**；合入不改變 FINDING-001 的阻擋狀態
  （該缺陷在本輪之前即存在，本輪只把它從「靠人記得」變成「機械攔阻」）。
- **人工核准需求**：發佈前需人工確認 FINDING-001 的排程，以及 ArcMap 授權恢復後重跑
  `tests/realmachine_*.py` 與 EXE 全鏈（LLM 段）。專案所有者對生產驗收負最終責任。
