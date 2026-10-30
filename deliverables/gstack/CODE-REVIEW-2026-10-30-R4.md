# Code Review / 驗收報告（第四輪：審查發現整治）

**日期**：2026-10-30
**前一輪**：`CODE-REVIEW-2026-10-29-R3.md`（第一輪 UX 審計十條落地後的獨立審查）
**本輪範圍**：關閉 R3 的 7 條 finding 中可立即關閉的 5 條，另新發現並關閉 1 條

---

## 結論

- **專案 / 版本 / 變更範圍**：ArcGIS 自動化操控（ArcMap 10.4.1 雙引擎自動化）。
  基準 commit `b059828`（R3 那一輪的十條落地）。本輪變更 **17 個檔案**
  （13 modified ＋ 4 new）：`.env.example`、`.gitignore`、`AGENTS.md`、
  `GUI_BACKEND_CONTRACTS.md`、`SUPPORT_MATRIX.md`、
  `arcmap_mcp_server/script_confirm_commit.py`、`real_flow_core.py`、
  `scripts/precommit_gate.py`、`src/arcgis_automation/config.py`、
  `src/arcgis_automation/licensing.py`、`src/arcgis_automation/structured_logger.py`、
  `tests/test_gui_redlines.py`、`verify_status.py`；
  新增 `verify_status_report.py`、`tests/test_verify_status_report.py`、
  `tests/test_executable_dir_semantics.py`、`deliverables/gstack/CODE-REVIEW-2026-10-30-R4.md`。
  （另有 2 份被本輪取代的審查草稿 `CODE-REVIEW-2026-10-29.md`／`-R2.md` 刻意不納入。）
- **審查判定**：**BLOCK（就產品發佈而言）——維持不變**。理由只有一條：
  `GUI_BACKEND_CONTRACTS.md §3-6` 明文要求移除的「GUI 兼任 Orchestrator」
  現況違規仍在（FINDING-001，P1）。**本輪把它從「沒有方案」變成「有三個寫好的方案」**，
  但未選定、未實作，所以不能判為通過。
- **與 R3 的差別**：R3 的 P2 積壓（002／003／004／005）與 P3（007）**本輪全部關閉**，
  另新發現並關閉 FINDING-008。**未關閉的只剩 FINDING-001（P1）與 FINDING-006（環境受限）**。
- **風險分級**：**HIGH**（變更觸及授權路徑解析、配置載入、狀態真相來源、EXE 內產生的 arcpy 程式碼）
- **P0 / P1 / P2 / P3（未關閉）**：0 / 1 / 0 / 1
- **本輪修復總數**：6 條 finding 關閉（002／003／004／005／007／008），
  每條各帶機械測試或可追溯的等價性證明。

---

## 八大關卡

| 關卡 | 狀態 | 證據 / 缺口 |
|---|---|---|
| 1 需求 | PASS | 6 條 finding 的「建議最小修復」逐條落地，各有對應測試或等價性證明，見「需求追蹤」 |
| 2 邊界 | PASS | `config.dotenv_dir()` 在 frozen 與開發機各有明確分支並有測試；`merge_params` 未改動，邊界語意不變 |
| 3 安全 | PASS | `.env` 的 `SECURITY_KEYS` 拒絕邏輯未動（`config.py` 的 `SECURITY_KEYS` 與 `deny_keys` 原封不動）；本輪只新增「讀哪個目錄」的解析，不新增任何可寫環境變數的鍵 |
| 4 效能 | PASS | `config.dotenv_dir()` 是純路徑運算，無 I/O；`verify_status_report.render_markdown` 是純函式（無 I/O／無 subprocess），比原本的 inline 渲染多一次函式呼叫，可忽略 |
| 5 維護 | **PASS（本輪由 CONDITIONAL 升級）** | 三處「同一件事兩個真相」收斂：`executable_dir()` 三份實作 → 一份委派；排除清單兩份副本 → 同一個物件；渲染邏輯 300 行零餘裕 → 抽出純函式模組 |
| 6 測試 | PASS | 安全電池 1447 passed／含 EXE 護欄 1456 passed／mypy 73 files 無誤／ruff 全綠；新增 2 個測試檔 18 案；警告數 4 → 1 |
| 7 監控回滾 | **PASS（本輪由 CONDITIONAL 升級）** | `verify_status.py` 從 300 行降到 212 行（多 88 行餘裕）；`AGENTS.md` 已寫明「全集會驅動真機、卡住是預期」；狀態快照含 `deselected` 實測值 |
| 8 責任驗收 | **BLOCK** | FINDING-001 未實作。§3.2 已寫出三個方案與驗收條件，等主理人選定 |

---

## 問題清單

### FINDING-001 — P1 — GUI 紅線第 6 條（GUI 兼任 Orchestrator）仍違規 → **仍 OPEN，但已備妥方案**

- **現況**：與 R3 相同。tkinter GUI 直接 `detect_environment()` → `jobs_store.open_or_restore()`
  → `build_mcp_tools()` → `store.create_job()` → `execute_workflow()`。
- **本輪新增的事實基礎**（全部當場取證）：
  1. tkinter GUI **完全沒有 HTTP 客戶端**——`gui_*.py`／`real_flow_gui*.py` 內
     `urllib`／`requests`／`http.client`／`8765` **零命中**。它是獨立行程、行程內直做一切。
  2. 橋接端**完全沒有工作流能力**——`bridge/service.py` 內 `workflow` **零命中**。
     既有端點：`/api/environment`、`/api/runs`、`/api/mapstate`、`/api/templates`、
     `/api/diagnostics`、`/api/preview`、`/api/plan`、`/api/execute`、`/api/dispatch`、
     `/api/cancel`、`/api/reveal`——全部是單工具或查詢，沒有 DAG 編排。
  3. tkinter **不是淘汰路徑**——`快速開始.md` 仍列它為「ArcMap 已授權用戶」的正式入口，
     且必須能**單獨啟動**（不依賴橋接行程）。
- **為什麼本輪仍不動**：修掉它需要「新增服務端能力 + 新增 GUI 客戶端 + 改寫 4 個模組」，
  而可行解有三個（全面 REST 化／行程內服務層／下架 tkinter 工作流），
  每個都有**產品層後果**（改變部署模型／改變契約字面／移除功能）。
  在**無法真機驗收**的環境下（ArcGIS 授權層 `RuntimeError: NotInitialized`、
  tkinter 互動流程無法 headless 驗收）直接改寫，只會把一種「已取證的違規」
  換成另一種「未驗證的新行為」。
- **本輪產出**：`GUI_BACKEND_CONTRACTS.md §3.2` 寫入三方案的優劣對照、
  方案 A／B 所需的新增端點清單、四條驗收條件，以及「為什麼本輪沒動它」的完整理由。
- **狀態**：**OPEN**（已備妥可執行的方案，等主理人選定方向後即可執行）

### FINDING-002 — P2 — `executable_dir()` 一名兩義 → **FIXED**

- **根因**：三份同名函式。`licensing.executable_dir()` 回**模組**目錄
  （`src/arcgis_automation`），`real_flow_core.executable_dir()` 回**repo 根**
  （`.env` 實際所在），`structured_logger.executable_dir()` 又是第三份獨立實作。
  frozen 之後三者收斂成 exe 同目錄，所以分岔**只在開發機現形**。
- **修法**：
  1. `real_flow_core` 的那份改名為 `dotenv_dir()` 並移入既有的單一配置載入器
     `src/arcgis_automation/config.py`——「讀 `.env` 找 `config.dotenv_dir()`」，
     「找授權金鑰找 `licensing.executable_dir()`」，名稱自明。
  2. `structured_logger.executable_dir()` 改為**委派** `licensing.executable_dir()`
     （licensing 只依賴標準函式庫、不依賴本模組 → 無循環風險；
     worker 閉包實測不含 `structured_logger`／`licensing` → 不影響 EXE 打包清單）。
  3. `licensing.py` 裡說反了的 docstring（「`.env`／`license.key` 都透過 `executable_dir()`」
     ——開發機的 `.env` 根本不走那條路）一併更正。
- **證據**：`tests/test_executable_dir_semantics.py`（6 passed）——斷言開發機兩者
  **刻意不同**、frozen 兩者**收斂**、`structured_logger` 與 `licensing` **值永遠相同**，
  且 `real_flow_core` 不得再長出舊名 `executable_dir`。
- **狀態**：**FIXED**

### FINDING-003 — P2 — `.env.example` 未分段，使用者照填對橋接不生效 → **FIXED**

- **修法**：`.env.example` 改成兩段——【A】兩個入口都生效（`LLM_*`）與
  【B】僅 CLI／EXE 生效（`ARCGIS_*`），每個鍵下方寫明「對哪個入口有效、為什麼」。
  `SUPPORT_MATRIX.md` 新增「設定檔的生效範圍」章節，以表格對照兩入口 × 四類設定來源。
- **實測基礎**（非憑印象）：橋接實際呼叫
  `config.apply_project_config(REPO_ROOT, deny_keys=SECURITY_KEYS, allow_prefixes=("LLM_",), root_files=False)`
  → 只吃 `.env` 的 `LLM_`、不吃 `workspace_root.txt`／`qgis_root.txt`；
  `service.py` 會反向覆寫 `ARCGIS_WORKSPACE_ROOT` 為橋接自己的 workspace。
- **狀態**：**FIXED**（文件類，無自動測試；以人工核對三處文件一致）

### FINDING-004 — P2 — `verify_status.py` 恰好 300 行，零餘裕 → **FIXED**

- **修法**：把 markdown 渲染段抽成 `verify_status_report.py` 的**純函式**
  `render_markdown(...)`（不碰 subprocess、不碰檔案系統）。`verify_status.py`
  從 **300 行 → 212 行**，多出 88 行餘裕。
- **等價性證明**（本輪最硬的一條）：把 commit `b059828` 裡的舊渲染段抽成參考函式，
  與新純函式跑 **10 組 fixture 逐字比對**（涵蓋 `deselected=0` 紅旗分支、
  解析失敗分支、確定性失敗、flaky、full 模式、GP 有無 tail、EXE 護欄紅）→
  **10/10 組逐字一致**。
- **連帶修正**：`scripts/precommit_gate.py` 的 `EXCLUDED_MARKERS` 是**第二份副本**
  （靠人工維持的「一致」）。改為 `from verify_status_report import EXCLUDED_MARKERS`——
  現在兩邊是**同一個物件**，並有測試斷言 `is` 同一性。
- **狀態**：**FIXED**（`tests/test_verify_status_report.py` 12 passed）

### FINDING-005 — P2 — 「測試全集」命令會驅動真機、可能掛住 900s → **FIXED**

- **修法**：`AGENTS.md`「測試全集（單一命令）」章節補上警示框——
  全集不做任何排除，因此會跑進 `realmachine` 那批以 subprocess 驅動真機的測試，
  GP 卡死時整輪掛到 **900 秒逾時**；日常請用安全電池（`verify_status.py` 或
  `scripts/precommit_gate.py`），兩者都排除真機／GP／EXE 三類。
- **狀態**：**FIXED**（文件類，人工核對）

### FINDING-006 — P3 — pro 端 `resolve_add_layer_source` 的 docstring 與程式碼矛盾 → **仍 UNVERIFIED**

- **不動的理由（R3 已定案，本輪維持）**：本機無 Pro 授權、無真機可驗，改動只會把一種
  未驗證狀態換成另一種。應在 capability-matrix 標明缺口，待有 Pro 機器時一併修。
- **狀態**：**UNVERIFIED（環境限制）**

### FINDING-007 — P3 — `test_gui_redlines` 的綠燈容易被誤讀為「紅線已合規」 → **FIXED**

- **問題的真正所在**：docstring 早就寫明「綠燈只代表沒有新增」，但**只看 pytest 摘要行
  「N passed」的人看不到 docstring**。
- **修法**：新增 `test_green_is_not_compliance()`——
  1. 發一個 `RedlineBaselineOutstandingWarning`，把「綠燈 ≠ 合規」帶進**每一份 pytest 輸出**
     （摘要行變成 `N passed, 1 warning`，訊息全文出現在 warnings summary）。
  2. 斷言基線**非空**——基線清空代表紅線真的乾淨了，此時這條轉紅，逼人同步刪掉
     `GUI_BACKEND_CONTRACTS.md §3.1` 的欠帳表並把 FINDING-001 標為已關閉
     （與 `test_baseline_is_not_stale` 是同一個棘輪的兩端）。
- **同步**：`GUI_BACKEND_CONTRACTS.md §3.1` 加上對應的警告框。
- **實測**：pytest 輸出現為 `14 passed, 1 warning`，warning 全文可見。
- **狀態**：**FIXED**

### FINDING-008 — P3（新發現）— 生成的 arcpy 模板含非法跳脫序列，每次 EXE 護欄跑都噴 3 個警告 → **FIXED**

- **位置**：`arcmap_mcp_server/script_confirm_commit.py:129`（模板內的註解）
- **現況**：模板是非 raw 三引號字串，註解裡的 `..\..\Desktop\Project 2\...` 含
  `\.`／`\D`／`\P` 三種**非法跳脫序列**。`tests/test_dist_exe_smoke.py:79` 的
  `ast.parse()` 走訪該檔時觸發 `DeprecationWarning: invalid escape sequence \.`，
  **每次跑 EXE 護欄都噴 3 個**（cli.exe、gui.exe 各一次 + 閉包走訪一次）。
- **影響**：功能無礙（非法跳脫序列在 Python 中原樣保留），但**恆定存在的警告會訓練人
  忽略警告**——真正的警告就淹在裡面。這是訊號品質問題，不是正確性問題。
- **修法與等價性證明**：把那三處反斜線轉義加倍（`\\.`）。非 raw 字串裡 `\\` 展開成
  單一反斜線，**模板字串值完全不變**。實測比對 `git show HEAD:` 的舊版：
  `build_confirm_commit_code()` 產生的程式碼 **7221 字元、逐位元相同**（`a == b` → True），
  且編譯警告由 1 → 0。
- **狀態**：**FIXED**（等價性證明 + 警告數 4 → 1）

---

## 驗證記錄

取證時間：**2026-10-30 18:55–19:19（GMT+8）**

| 檢查項目 | 命令 | 結果 | 重要輸出 / 原因 |
|---|---|---|---|
| 全量安全電池 | `"C:\Program Files\Python39\python.exe" -m pytest -m "not realmachine and not gp and not dist_smoke" -q -p no:cacheprovider` | **PASS** | `1447 passed, 4 skipped, 11 deselected, 1 warning in 71.10s` |
| 全量＋EXE 護欄 | 同上，改 `-m "not realmachine and not gp"` | **PASS** | `1456 passed, 3 skipped, 3 deselected, 1 warning in 72.86s`（warning 由 4 → 1） |
| 狀態快照生成 | `python verify_status.py` | **PASS** | `0 failed / 1448 passed / 3 skipped / 11 deselected`；`.tmp/status_snapshot_20261030_191848.md` |
| EXE 新舊度護欄 | `pytest tests/test_dist_exe_smoke.py`（快照內嵌） | **PASS** | `0 failed / 8 passed`；「EXE 与源码同步，无需重建」 |
| 型別檢查 | `python -m mypy` | **PASS** | `Success: no issues found in 73 source files` |
| 靜態檢查 | `python -m ruff check src tests scripts` | **PASS** | `All checks passed!` |
| 檔案行數 | `pytest tests/test_file_size_limit.py` | **PASS** | 1 passed；`verify_status.py` 212 行（原本 300）、`test_gui_redlines.py` 290 行、`config.py` 141 行 |
| EXE 重建 | `Remove-Item build\arcgis_automation_smoke_test_*`; `$env:PATH="C:\Program Files\Python39;$env:PATH"; & .\build_exe.ps1` | **PASS** | `Building Analysis because Analysis-00.toc is non existent` → 全量重分析；exit 0；兩顆 EXE 產出 |
| **渲染等價性**（FINDING-004 專屬） | `python .tmp/verify_render_equivalence.py` | **PASS** | **10/10 組 fixture 逐字一致**（舊版渲染段 vs 新純函式） |
| **產碼等價性**（FINDING-008 專屬） | 舊版 vs 新版 `build_confirm_commit_code()` 逐位元比對 | **PASS** | `generated code identical: True | len 7221`；編譯警告 1 → 0 |
| 新增測試：渲染層 | `pytest tests/test_verify_status_report.py` | **PASS** | 12 passed |
| 新增測試：目錄語意 | `pytest tests/test_executable_dir_semantics.py` | **PASS** | 6 passed |
| 紅線護欄 | `pytest tests/test_gui_redlines.py` | **PASS** | 14 passed, 1 warning（warning 是刻意設計的語意提醒） |
| ArcMap 真機全鏈 | — | **NOT RUN** | 授權層故障：`import arcpy` → `RuntimeError: NotInitialized`。FINDING-001 的驗收條件第 3 條因此無法在本機確認 |
| ArcGIS Pro 路徑 | — | **NOT RUN** | 本機無 Pro 授權，FINDING-006 維持 UNVERIFIED |
| tkinter 真實模式 modal | — | **NOT RUN** | 會阻塞，需人工操作 |
| `--full` 全集 | `pytest`（不帶路徑） | **NOT RUN** | 會驅動真機 GP 腳本，依 `verify_status.py` 設計刻意不自動跑；`AGENTS.md` 已寫明此風險 |

**關於 skipped 數在 3 ↔ 4 之間浮動**：`tests/test_gui_widgets_taskcard.py` 的 docstring
明載這是**設計行為**——每個 session 只探測一次 headless Tk，瞬時 `tk.TclError`
轉成 skip，負載高時 `tk.Tk()` 會偶發失敗。兩次跑的**失敗數都是 0**，
且 `FLAKY_REGISTRY.txt` 目前**沒有**登記事項（上一條已於 2026-10-27 真修並移出）。
**這不是回歸。**

---

## 需求追蹤

| Finding | 對應程式 | 對應測試／證明 | 結論 |
|---|---|---|---|
| 002 一名兩義 | `config.dotenv_dir()`（新增）、`real_flow_core.py`、`structured_logger.py`、`licensing.py`（docstring） | `test_executable_dir_semantics.py`（6） | FIXED |
| 003 `.env.example` 未分段 | `.env.example`、`SUPPORT_MATRIX.md` | 人工核對三處文件一致 | FIXED |
| 004 `verify_status.py` 零餘裕 | `verify_status_report.py`（新增）、`verify_status.py`、`scripts/precommit_gate.py` | `test_verify_status_report.py`（12）＋ 10/10 逐字等價性 | FIXED |
| 005 全集會驅動真機 | `AGENTS.md` | 人工核對 | FIXED |
| 007 紅線綠燈誤讀 | `tests/test_gui_redlines.py`、`GUI_BACKEND_CONTRACTS.md §3.1` | `pytest tests/test_gui_redlines.py` → `14 passed, 1 warning` | FIXED |
| 008 非法跳脫序列 | `arcmap_mcp_server/script_confirm_commit.py` | 產碼逐位元比對（7221 字元相同）＋ 警告 4 → 1 | FIXED |
| 001 GUI 兼任 Orchestrator | `GUI_BACKEND_CONTRACTS.md §3.2`（方案，非實作） | — | **OPEN**（方案已備妥，等主理人選定） |
| 006 pro 端 docstring 矛盾 | — | — | UNVERIFIED（無 Pro 授權） |

---

## 未驗證範圍、限制與風險接受

- **ArcMap 真機全鏈 NOT RUN**：授權層 `RuntimeError: NotInitialized`。FINDING-001 的
  驗收條件第 3 條（真機工作流仍能跑完）**無法在本機確認**——這是本輪不動它的
  主要理由之一。依 `AGENTS.md R7`，只能記為「as of 2026-10-30 未驗」。
- **Pro 端 NOT RUN**：無授權，FINDING-006 維持 UNVERIFIED。
- **FINDING-001 的方案選擇是產品決策，不是技術決策**：§3.2 的方案 A 會讓 tkinter
  依賴另一個行程（部署模型改變）、方案 B 與契約字面「REST」不符（契約需修）、
  方案 C 會移除功能。三者的取捨只有主理人能定，本報告不代為選擇。
- **本輪審查者與實作者為同一模型**：流程上的獨立性缺口依然存在。
  本報告的結論強度因此受限於上表的實跑證據，而非審查者的判斷。
- **`config.dotenv_dir()` 的 frozen 分支未經真機驗證**：分支邏輯與
  `licensing.executable_dir()` 完全一致（同一種 `sys.frozen` 判斷），
  且該分支在既有 `licensing` 側已被 EXE 交付流程實測覆蓋；本輪新增的
  `dotenv_dir()` 本身仍只有單元測試覆蓋。

---

## 交付決策與責任

- **阻擋交付的事項**：
  1. **FINDING-001（P1）**：§3-6 GUI 兼任 Orchestrator 未移除。產品主打「可稽核」，
     GUI 進程自建 job 並直接跑 `execute_workflow` 使審計鏈在該入口斷開。
     **不得對外宣稱紅線合規。** 整治方案已寫入 `GUI_BACKEND_CONTRACTS.md §3.2`，
     三選一即可開工，但**需要主理人先拍板**（涉及部署模型／契約／功能範圍）。
- **可延期的事項與責任人**：
  - FINDING-006（P3／UNVERIFIED）→ 待取得 Pro 機器，與 capability-matrix 缺口一併處理。
- **本輪 6 條 finding 的處置**：各自有機械測試或等價性證明，**可合入**；
  合入不改變 FINDING-001 的阻擋狀態。
- **人工核准需求**：發佈前需人工確認 FINDING-001 的方案選擇，以及 ArcGIS 授權恢復後
  重跑 `tests/realmachine_*.py` 與 EXE 全鏈（LLM 段）。專案所有者對生產驗收負最終責任。

---

> 本報告由 AI 協作生成；**關鍵決策請由人類工程負責人複核**。
> 引用本報告的任何結論時，請同時引用「驗證記錄」表的取證命令與原始輸出（AGENTS.md R2）。
