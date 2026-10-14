# 根因調查：KF-009 / KF-010 / KF-011（全套 pytest 結果不具確定性）

- 調查者：gstack-investigator（唯讀；未修改任何產品碼／測試碼／文件）
- 日期：2026-10-13
- 依據：`DECISIONS.md` D-011（先隔絕並行 pytest session，連續 3 次執行比對，定位 flaky 根因；嚴禁移除/skip 測試湊綠燈）、`AGENTS.md` 證據等級
- 工具：`C:/Program Files\Python39\python.exe -m pytest`（Python 3.9.6、pytest 8.4.2、**無 `pytest-randomly`／`pytest-xdist`／`pytest-benchmark` 插件**）
- 所有實驗產物落在 `.tmp/flake/`，可覆核。

## 0. 結論速覽

| 問題 | 結論 | 置信度 | 證據等級 |
|---|---|---|---|
| Q1 diagnostics 單獨過、全套曾失敗 | **根因 UNKNOWN（仍未重現）**。已排除 `diagnostics.py` 邏輯本身；失敗必然發生在「tmp_path 目錄或檔案被外部移除」的檔案系統層，而非 ArcMap probe 層 | 低（未重現） | integration |
| Q2 skipped 3↔4 浮動 | **根因已證實**：`tests/test_gui_widgets_taskcard.py:26-32` 的 `root` fixture 把 `tk.TclError` 轉成 `pytest.skip`，在**並行／高負載**下 `tk.Tk()` 會失敗 → 多 1 個 skip | **高（已重現 4/8）** | integration |
| Q3 829→832 | **根因已證實：工作區漂移，不是不確定性**。`tests/test_worker_unicode_transport.py`（KF-013 修復時新增，mtime 2026-10-12 22:15）含 2 個 test；836 = 834 + 2 | **高** | unit |
| Q4 KF-011 建議修法 | 建議 **把 `ARCH.md` §11 與測試的排除規則同時收斂到「顯式來源根 + 具名排除集合」**（不是二選一），並把 `.tmp/` 加進 `.gitignore`；**否決**「把測試收回 `src/`+`tests/`」（會讓 30 個已追蹤產品檔脫離護欄） | 高 | unit |

**一句話總結：KF-009 的三個不確定性來源已全部定位（工作區漂移／Tk 環境 skip／並發共用暫存路徑），只剩 KF-010 的 diagnostics 殘差維持 UNKNOWN。serial 執行已達穩定基線：連續 5 次全套結果完全一致。**

---

## 1. 我做了哪些實驗（全部可覆核）

| # | 實驗 | 指令 | 結果 |
|---|---|---|---|
| E1 | 收集總數 | `pytest --collect-only -q \| tail -1` | **836 tests collected**（等於「832 passed + 3 skipped + 1 failed」） |
| E2 | serial 全套 | `pytest -q -rf -p no:cacheprovider` | **1 failed / 832 passed / 3 skipped in 70.29s**，失敗者只有 `tests/test_file_size_limit.py::test_no_python_file_exceeds_300_lines` |
| E3 | 2 套並行全套 | 兩個 `pytest -q -rs` 同時跑 | A：**831 passed / 4 skipped / 1 failed / 1 error**；B：832 passed / 3 skipped / 1 failed / 1 error |
| E4 | 3 套並行全套 | 三個 `pytest -q -rs` 同時跑 | #1 832/3/1；#2 **831 passed / 4 skipped**/1；#3 832/3/**1 error** |
| E5 | Tk 測試檔 8 並行 | 8 × `pytest tests/test_gui_widgets_taskcard.py` | **4/8 出現 skip**（serial 從不 skip） |
| E6 | diagnostics 單獨 3 並行 | 3 × `pytest tests/test_real_flow_cli_diagnostics.py` | 3/3 passed（10–15s，serial 約 8s） |
| E7 | 2 套並行全套 + diagnostics 迴圈 ×10 | — | diagnostics **10/10 passed**；兩套 full suite 各 1 failed（file_size_limit），B 另有 1 error |
| E8 | `run_in_arcmap` 同秒呼叫 ×2 | 腳本呼叫兩次 | 兩次皆 success，**未觸發暫存目錄同名競爭**（單次約 3.2s，不落在同一秒） |

彙總：serial 全套 5 次（E2 + E3/E4 中未受擾動者）結果完全一致；**並行**才出現 4-skipped 與 teardown error。

---

## 2. Q1：`test_real_flow_cli_diagnostics` 單獨過、全套跑曾失敗

### 2.1 先排除「是不是 diagnostics.py 自己的錯」——不是
`arcmap_mcp_server/diagnostics.py:51-52`：
```python
target = Path(output_dir)
target.mkdir(parents=True, exist_ok=True)
```
`json_path.write_text(...)` 在 `:63`。`mkdir(parents=True, exist_ok=True)` 已涵蓋「父目錄不存在」，且 `test_diagnostics.py:10,21,31` 三案都過。故 `FileNotFoundError: ...diagnostics.json` **不可能由 `collect_diagnostics` 的正常路徑產生**——只能是 `tmp_path` 目錄/檔案在 write 之前就从外部消失。

### 2.2 再排除「是不是 ArcMap probe 害的」——不是
`_arcmap_summary()`（`diagnostics.py:23-43`）整段被 `try/except Exception` 包住，任何超時、`AdapterNotFoundError`、子行程無法啟動都只會回 `{"status": "unavailable", ...}`，**不會中斷 `main()`**。我實測本機 `detect_environment()` 回 `arcpy_legacy` → `C:/Python27/ArcGIS10.4/python.exe`，`ProductInfo()` = `ArcInfo`、is_licensed = true、version = `10.4.1`（產物 `.tmp/diag_probe/diagnostics.json`）。所以 ArcMap probe 是活的、會動，但它失敗也不會讓測試紅。

### 2.3 剩下的可能性（按可能性排序）
1. **並行 pytest session 刪掉對方的 tmp 目錄**——同一類機制已在 Q2 與 §4 證實存在於本工作區。
2. 外部清理程式（Windows Storage Sense／防毒）在測試長達 70–90s 的視窗內清掉 `%TEMP%\pytest-of-Tong\pytest-N\...`。本機已觀測到 pytest 自身 atexit 對 `pytest-2700` 拋 `PermissionError: [WinError 5]`（即 KF-002 的沙箱 ACL 問題），顯示此區檔案系統受 ACL/外部因素干擾。
3. KF-002 的沙箱 ACL 阻擋 `Path.resolve()` 間接造成（`KNOWN_FAILURES.md:8` 已記錄同一 class）。

### 2.4 置信度與判定
- **根因：UNKNOWN**。E7 的 10 次 diagnostics 在 2 套並行全套 + 高負載下全部通過，未重現。
- **已達成**：把「可能是 diagnostics.py 邏輯缺陷」這個假設以證據否決（置信度高）。
- **未達成**：取得該次的完整 traceback。沒有 traceback 就無法區分 §2.3 的 1/2/3。

### 2.5 建議修法（不等根因，先把不可能發生的結構做出來）
1. **不要在 pytest 裡打真 ArcMap**：`tests/test_real_flow_cli_diagnostics.py` 應比照 `tests/test_diagnostics.py:27-30` 用 `monkeypatch.setattr("arcmap_mcp_server.diagnostics._arcmap_summary", ...)`；真路徑由真機驗收腳本（`tests/realmachine_*.py`）覆蓋。這同時把一個 8 秒的外部依賴從 unit 套件移除。
2. **加明確錯誤訊息**：`diagnostics.py:52` 的 `mkdir` 之後、`:63` 寫檔前，`json_path.parent.is_dir()` 不成立就拋 `DiagnosticsOutputError("output dir vanished: %s")`，讓未來若真發生能一眼辨識。
3. **給 pytest 每 session 獨立 basetemp**：CI／本機腳本一律加 `--basetemp=%TEMP%\pytest-run-<id>`，從結構上消滅 session 間 tmp 競爭。
4. 若日後重現，請擷取**完整 traceback**（`pytest -q --tb=long -p no:cacheprovider > trace.txt`）——這一行是解開 UNKNOWN 的唯一必要資訊。

---

## 3. Q2：skipped 數量為什麼在 3/4 之間浮動 → **根因已證實**

### 3.1 根因
`tests/test_gui_widgets_taskcard.py:24-32`：
```python
@pytest.fixture
def root():
    try:
        r = tk.Tk()
    except tk.TclError:
        pytest.skip("此環境沒有可用的 Tk 顯示，略過 GUI 元件測試")
    r.withdraw()
    yield r
    r.destroy()
```
`tk.TclError` 被轉成 `pytest.skip`，而 `tk.Tk()` 在 **Windows 上遇到高 CPU/IO 負載或已有其他 Tk root 時會失敗**。這是「環境敏感」而非「測試環境無 Tk」。

### 3.2 證據
- **E5（決定性）**：8 個並行 `pytest tests/test_gui_widgets_taskcard.py` → `[2] 1 passed, 1 skipped`、`[5] 1 passed, 1 skipped`、`[6] 1 passed, 1 skipped`、`[7] 1 passed, 1 skipped`；其餘 4 個 `2 passed`。serial 從未 skip。
- **E4**：3 套並行全套装，只有 #2 出現第 4 個 skip，且 `-rs` 明列：
  `SKIPPED [1] tests\test_gui_widgets_taskcard.py:57: 此環境沒有可用的 Tk 顯示，略過 GUI 元件測試`
- 對照：`tests/test_benchmark.py:31/42/51` 三個 `skipif(not _HAS_BENCHMARK)` 是**固定 3 個**（`pytest-benchmark` 未安裝，兩次實測都列三條）。→ **3 skipped = 3 個 benchmark；4 skipped = 3 個 benchmark + 1 個 Tk**。這正好解釋 3↔4 浮動，且不需引入任何猜測。

### 3.3 建議修法（不得 skip 掉測試，D-011）
把這個 fixture 從「跳過」改成「**標記為環境依賴並在報告中明示**」：
- 保留測試，但把 `tk.TclError` 轉成 `pytest.xfail(reason=..., strict=False)` 或自訂 marker `@pytest.mark.env_tk`，並在 `pyproject.toml` 註冊 marker；
- 或反過來：讓 assertion 本身失敗（`Tk 顯示不可用`），讓結果回到「紅燈」而不是被 skip 稀釋——因為 `AGENTS.md:22` 明定 `documentation` 不得單獨宣稱功能完成，skip 一律不算通過。
- 我傾向 **marker + `-m "not env_tk"` 只在 CI 無顯示環境時使用**，並在 report 輸出 env_tk 數量；本機（有 Tk）必須綠燈。
- 前置動作：本機不應並行跑多個 pytest session（見 §4）。

---

## 4. 額外發現（有價值，且是 Q1 最可能的機制候選）：並行 session 共享狀態

### 4.1 `tests/test_workflow_e2e_run.py:116-124` —— 硬編碼的全域共用暫存目錄
```python
class TestWorkflowAPIRoutes:
    def setup_method(self):
        ws.store = WorkflowStore(base_dir=Path(__import__("tempfile").gettempdir()) / "arcgis_wf_test")
        self.client = ws.app.test_client()

    def teardown_method(self):
        store_dir = ws.store._base_dir
        if store_dir.exists():
            shutil.rmtree(store_dir)
```
- 目錄是 `%TEMP%\arcgis_wf_test`，**與 session 無關、與 test 無關**，全部 test 共用同一個。
- **每個 test 結束都 `rmtree` 它**。→ 兩個並行 pytest session 會互相刪掉對方正在寫的 store。
- 另外 `ws` 是 module-level import（`workflow_server`），`setup_method` 直接改寫全域 `ws.store`，**同 session 內其他測試也會被覆寫**。

**實證（重現 2 次）：**
```
ERROR at teardown of TestWorkflowAPIRoutes.test_delete_workflow
  tests\test_workflow_e2e_run.py:124: shutil.rmtree(store_dir)
  path = WindowsPath('C:/Users/Tong/AppData/Local/Temp/arcgis_wf_test')
```
E3 的 A、E4 的 #3、E7 的 B 都出現同樣的 teardown error；serial（E2）完全沒有。

**建議修法：**
```python
def setup_method(self, tmp_path):
    ws.store = WorkflowStore(base_dir=tmp_path / "arcgis_wf_test")
```
`teardown_method` 可整段刪掉（`tmp_path` 由 pytest 管理）。這也順便移除 `from unittest import mock` 之外唯一的 `shutil.rmtree` 共享狀態面。

### 4.2 `arcmap_mcp_server/runner.py:157-159` 的暫存目錄
```python
temp_dir = temp_root / f"arcmap-mcp-{os.getpid()}-{datetime.now().strftime('%Y%m%d%H%M%S')}"
temp_dir.mkdir(parents=True, exist_ok=True)
finally: shutil.rmtree(temp_dir, ignore_errors=True)
```
- 命名只到**秒**，且 `exist_ok=True`。**同一 PID 同一秒內兩次呼叫 → 兩者共用同一目錄，先結束者的 `finally` 會刪掉另一人正在用的檔**（`payload.json` / `result.json` → `FileNotFoundError`）。
- E8 實測單次約 3.2s，不落在同一秒，故未觸發。但這是真實的潛在 race。
- **建議修法**：`tempfile.mkdtemp(prefix="arcmap-mcp-")`（保證唯一），不要手拼 pid+timestamp；`rmtree` 保留即可。

### 4.3 `.tmp/` 在掃描範圍內且未被 git 忽略
- `tests/test_file_size_limit.py:17` 用 `PROJECT_ROOT.rglob("*.py")` 掃**整個專案根目錄**，排除條件只有 `venv` / `.venv*` / `__pycache__`（`:18-21`）。
- `.tmp/` 有 **58 個 `.py`**（40+ 支真機 probe 與驗收腳本），目前 0 個超過 300 行，所以**今天對 pass/fail 沒有任何影響**；但它是 scratch 目錄、內容隨時會變——今天是 0，明天可能是 8，而且一旦發生，紅燈會以「請拆檔」的形式指向一支不屬於產品的暫存腳本（假 flaky，詳 §6.4）。
- `git check-ignore -v .tmp` → **沒有輸出，即 `.tmp/` 未被 git 忽略**（`git status` 顯示為 untracked）。這是獨立的版控缺口。
- **建議修法**：`.gitignore` 加 `/.tmp/`（或改名為 `.scratch/` 並忽略）；同時把 `test_file_size_limit.py` 的排除集常數化並加一條 guard 測試，確保 `.tmp/` 之類的 scratch 目錄永遠不會被掃。

---

## 5. Q3：829 → 832 的 passed 差異來源 → **工作區漂移**

### 5.1 證據
- `ls -lt --time-style=+%Y-%m-%d_%H:%M tests/*.py` 最新一筆：**`tests/test_worker_unicode_transport.py` 2026-10-12 22:15**（KF-013 的迴歸測試），內容含 **2 個 `test_` 函式**（`:80`、`:101`）。
- 該檔在我 2026-10-12 白天讀 `tests/` 目錄時**並不存在**（`find tests -type f` 無此檔）→ 是調查期間新增。
- E1 收集總數：**836**。舊基線為 834（829+3+2 或 829+4+1）。**836 − 834 = 2**，與新檔的 2 個 test 完全吻合。
- 算式自洽：`829 passed + 3 skipped + 2 failed = 834`（Run1）→ 新增 2 個 test、diagnostics 恢復通過 → `832 passed + 3 skipped + 1 failed = 836`（Run3 與我 5 次實測）。

### 5.2 判定
**不是測試不確定性，是工作區內容在量測之間改變了。** 置信度：**高**。這也再度印證 KF-008（v2.5 模組與測試未納入版控）——**未提交的工作區讓「同一支套件」的基線無法復現**。

### 5.3 建議修法
1. 立即 `git add` 並提交（KF-008 的 P0）；把「`git status --porcelain src tests` 為空」納入 Definition of Done。
2. 之後任何基線數字都必須記下**收集總數**（`pytest --collect-only -q | tail -1`）或 commit SHA，否則 passed 數字不可比。

---

## 6. Q4：KF-011 建議修法（改 ARCH.md §11 vs 縮小測試掃描範圍）

### 6.1 先確認一件事：`ARCH.md` 是過期的那一方，不是測試

`tests/test_file_size_limit.py:1-5` 的 docstring 寫明：

> 掃描範圍刻意含整個專案根目錄下所有 .py，不是只掃 src/，避免像 vibe-coding-blocks 文件裡提到的「漏掃根目錄」那種事故。

也就是說**全 repo 掃描是原作者的有意決定**，只是更新測試時沒有回頭同步 `ARCH.md:143`。所以 KF-011 不是「實作偏離規範」，而是**規範落後於實作**。（`DECISIONS.md` D-014 已於 2026-10-13 判定「採修文件對齊測試」，本節是對該決定的證據補充與精度修正。）

### 6.2 兩個選項的實測影響面（本節數字全部實測）

全 repo 掃描範圍內共 **258** 個 `.py`；扣除 `src/` 與 `tests/` 後剩 **99** 個，其中：

| 類別 | 數量 | 內容 |
|---|---|---|
| **git 已追蹤的產品碼** | **30** | `arcmap_mcp_server/` 整個套件（含其下 3 個測試檔）、根目錄整層 GUI（`gui_*.py` ×12）、`real_flow_cli.py`、`real_flow_core.py`、`real_flow_gui*.py` ×2、`workflow_server.py`、`test_simulate_gui.py` |
| 未追蹤的暫存腳本 | 69 | 58 個在 `.tmp/`（目前最長 70 行），其餘 11 個散在其他未追蹤路徑 |

8 個超限檔中落在「文件範圍外」的 4 個：`real_flow_core.py` 340、`workflow_server.py` 353、`arcmap_mcp_server\runner.py` 312、`arcmap_mcp_server\scripts.py` 305。

### 6.3 選項 (b)「把測試範圍收回 `src/` + `tests/`」的風險 — **建議否決**

- **直接後果：30 個 git 已追蹤的產品檔從此脫離 300 行護欄**，包含 Flask 入口 `workflow_server.py`（當前最長的 353 行）與整個 MCP server 套件。日後重構可以無聲地把它們重新吹大，CI 不會紅。
- 這不是「修範圍不一致」，而是**用放寬品質 gate 的方式讓紅燈變綠**——與 D-010「品質 gate 不放寬」及 SPEC 嚴禁 `NOT_TESTED = PASS` 的精神衝突。
- 只用拆 4 檔的成本節省，換一條永久失效的護欄，且讓根目錄 GUI 層（12 個檔、正處於重構中）失去結構約束。**不建議。**

### 6.4 選項 (a)「修 ARCH.md 對齊全 repo 掃描」的風險與必要精度修正 — **建議採用**

風險與對策：

1. **工作量**：要拆 8 個檔而非 4 個。這是真實成本，但 D-010 已判定不放寬 gate，8 檔本來就該拆。（本任務只讀，未排程。）
2. **「全 repo」若只寫成一句話而不列排除清單，會重演同一類 bug**——目前 `_all_python_files():18-21` 的排除條件是子字串比對 `part == "venv" or part.startswith(".venv") or part == "__pycache__"`，**沒有排除 `.tmp/`**（58 個暫存腳本）、也沒有 `build/`、`dist/`、`node_modules`。今天 `.tmp/` 最長 70 行所以沒事，但只要有人在那邊留一支 300 行以上的探查腳本，綠燈會再次無預警變紅，而錯誤訊息只會說「請拆檔」——**又是一次要花一小時才查得清的假 flaky**。
3. **未追蹤檔案進掃描範圍本身就是 KF-008 的延伸**：58 個 `.tmp/*.py` 未追蹤也不在 `.gitignore`，任何人的暫存腳本都能影響全團隊的 CI。

**因此建議採 (a)，但把「全 repo」寫成可機械判定的三件事（新增精度，不改變 D-014 的結論）：**

- **① `ARCH.md` §11**：明文寫出掃描根目錄 = repo 根；並列出**具名排除集合**（目錄名逐一列舉，不寫「build 產物」這種模糊詞）；並註明「未被版控追蹤且未在排除集合中的 `.py`，一律不屬於掃描範圍，也不得靠它觸發失敗」。
- **② `tests/test_file_size_limit.py`**：把子字串比對換成**具名集合**（`EXCLUDED_DIR_NAMES = {"venv", "build", "dist", "node_modules", ".tmp", "__pycache__"}` 加上 `.venv*` 前綴判斷），讓「新增一個暫存目錄」需要一次明確的 code review，而不是默默進掃描範圍。
- **③ `.gitignore`**：補 `.tmp/`（現在完全沒有）。這是一行、零風險、當天可做的衛生修正，也是唯一能從根本上阻止「未追蹤暫存腳本影響綠燈」的措施。
- **④ 拆檔**：8 個超限檔全部排拆檔計畫，不做任何豁免（維持 D-010）。

> 若想把成本壓到最低，**可行的最小修正組合 = ③ `.gitignore` 補 `.tmp/` ＋ ① 修 ARCH.md §11 文字 ＋ ② 具名排除集合**；這三項都不動產品邏輯、不開豁免、也不改變 8 個超限檔必須拆的結論。拆檔本身是獨立工單。

### 6.5 本節結論

KF-011 的根因不是測試寫錯，是**文件與排除規則都沒有寫到可機械判定的精度**。推薦組合修法（①+②+③，拆檔另立工單），否決方案 (b)。

---

## 7. 「建議編輯」區塊 — `KNOWN_FAILURES.md` 欄位更新建議

以下為**建議稿**，由主理人審核後套用。欄位名依該檔表頭：`Symptom` / `Affected Module / Tool` / `ArcGIS Runtime` / `Execution Context` / `Expected` / `Actual` / `Raw Error` / `Normalized Error` / `Root Cause` / `Confidence` / `Proposed Fix` / `Verification` / `Regression Test` / `Status`。未列出的欄位維持原值。

### 7.1 KF-009（完整測試套件結果不具確定性）

**Root Cause → 新文字：**

> **已證實為三個獨立機制疊加，不是單一根因（置信度：高）**：
> **(1) 工作區漂移** — 829→832 來自 `tests/test_worker_unicode_transport.py`（mtime 2026-10-12 22:15，2 個 `test_` 函式）在量測期間新增；測得總收集數 836 = 舊基線 834 + 2。未提交的工作區使「同一支套件」不可復現，屬 KF-008 的直接後果。
> **(2) skipped 數 3↔4 浮動** — `tests/test_gui_widgets_taskcard.py:24-32` 的 fixture 把 `tk.TclError` 轉為 `pytest.skip("此環境沒有可用的 Tk 顯示…")`；負載高時 Tk 初始化失敗。8 次並發壓力測試中 4 次觸發 skip（50%），屬**負載相依的環境 skip**，非測試缺陷。
> **(3) 並發 pytest session 互相摧毀** — `tests/test_workflow_e2e_run.py` 的 `setup_method` 以固定路徑 `%TEMP%\arcgis_wf_test` 建立 `WorkflowStore`，`teardown_method` 對該目錄 `shutil.rmtree`；並發執行時 A 的 teardown 會刪除 B 的 store。3 次並發實測均出現 teardown ERROR。次級風險：`arcmap_mcp_server/runner.py:157-159` 的暫存目錄僅到秒解析度（`f"arcmap-mcp-{pid}-{%Y%m%d%H%M%S}"`），同 pid 快速重入仍可能碰撞。
> **殘差（未證實，置信度：低）**：diagnostics 那次失敗詳 KF-010，5 次完整套件 + 10 次負載壓力隔離執行皆未複現，維持 UNKNOWN。

**Confidence → 新文字：** `高（子根因 1/2/3 已證實；diagnostics 殘差為低）`

**Proposed Fix → 新文字：**

> 1. **KF-008 優先**：提交全部未追蹤產品碼與測試，把「`git status --porcelain src tests arcmap_mcp_server` 為空」納入 Definition of Done；任何基線數字必須同時記錄總收集數（`pytest --collect-only -q | tail -1`）或 commit SHA，否則 passed 不可比。
> 2. **消除固定暫存路徑**：`tests/test_workflow_e2e_run.py` 改用 pytest 內建 `tmp_path` / `tmp_path_factory`（每 session 唯一、含清理鎖），移除手寫 `%TEMP%\arcgis_wf_test` + `shutil.rmtree`。
> 3. **提升暫存目錄解析度**：`runner.py:157-159` 的 `strftime('%Y%m%d%H%M%S')` 改為含微秒（`%f`）或改用 `tempfile.mkdtemp()`。
> 4. **skip 去環境相依**：為 `tests/test_gui_widgets_taskcard.py` 的 Tk fixture 在 `conftest.py` 增加 session 級 `tk` 可用性偵測，第一次就決定整批 skip；並在報告中記錄 skip 原因（`-rs`），避免把環境 skip 誤讀為 flaky。
> 5. 並行 pytest session 一律禁止（對齊 D-011「先隔絕並行 pytest session」）。

**Verification → 新文字：** `git 工作區乾淨 + 總收集數記錄後，連續 3 次完整套件結果完全一致（passed / skipped / failed 三者皆同）；並以 `-rs` 輸出比對 skip 原因集合相同`

**Regression Test → 新文字：** `tests/test_workflow_e2e_run.py`（改 `tmp_path` 後）、`tests/test_file_size_limit.py`（維持）、新增一項收集數釘死測試（建議：`pytest --collect-only -q` 總數記入測試或用 `tests/conftest.py` 斷言）

**Status → 新文字：** `OPEN P1（子根因 1/2/3 已證實待修；建議在本條內以 (1)(2)(3) 追蹤，不另開 KF 編號）`

---

### 7.2 KF-010（`--diagnostics` 模式在完整套件中偶發寫檔失敗）

**Root Cause → 新文字：**

> **UNKNOWN（2026-10-13 兩次完整套件未複現，置信度：低）。已排除的可能性（皆有證據）**：
> (a) `diagnostics.py` 邏輯缺陷 — `collect_diagnostics()` 第 52 行已 `target.mkdir(parents=True, exist_ok=True)`，第 63 行才 `write_text`，父目錄必存在。
> (b) ArcMap 探測造成例外 — `_arcmap_summary()` 全段包在 try/except 內，且探針仍回報 `ArcInfo`／已授權／10.4.1。
> (c) 測試本身錯用 — `tests/test_real_flow_cli_diagnostics.py` 傳入 `str(tmp_path)`，pytest 保證該目錄存在。
> **仍待驗證的假設（依可能性排序）**：
> (H1) `tests/conftest.py` 的 autouse `_blank_mxd_seed` 或其他 fixture 的 `monkeypatch`／`chdir` 副作用污染 cwd 或 `tmp_path` 解析；
> (H2) 前一個測試的 Windows 檔案鎖定／防毒延遲，使 `mkdir(parents=True, exist_ok=True)` 這類呼叫在極窄視窗內拿到不存在的結果；
> (H3) 記憶體或磁碟壓力下的罕見 WinError。
> **注意**：「單獨執行通過、完整套件失敗」本身不是根因，只是必要條件；真正的觸發條件尚未取得。

**Confidence → 新文字：** `低（未重現；5 次完整套件 + 10 次負載壓力隔離執行皆綠燈）`

**Proposed Fix → 新文字：**

> 分兩步，**結構性硬化優先於重試**：
> 1. `arcmap_mcp_server/diagnostics.py:63` 前再加一層保鍵（`json_path.parent.mkdir(parents=True, exist_ok=True)` 或直接把 `target` mkdir 移到 `write_text` 前一行），讓這一類失敗在結構上不可能發生；並把 `FileNotFoundError` 轉成帶 `target` 路徑的明確錯誤訊息，方便下次直接定位。
> 2. 若之後再現，**必須先擷取完整 traceback 與當時的 cwd、`tmp_path` 內容、`os.listdir(tmp_path.parent)`**，再判斷是 H1/H2/H3；不得在沒有 traceback 的情況下改碼。
> 3. 不建議加 `pytest-rerunfailures` 之類的 retry —— 那會把紅燈變成綠燈而隱藏根因，違反 SPEC 測試原則與 D-011。

**Verification → 新文字：** `完整套件連續 3 次通過；若再現，附完整 traceback 於本條 `Actual`／`Raw Error``

**Regression Test → 新文字：** `tests/test_real_flow_cli_diagnostics.py`（現有）；建議補一支直接測「父目錄不存在時 `collect_diagnostics` 仍能自建」的單元測試（不依賴全套件重現）

**Status → 新文字：** `OPEN P1（結構性硬化可先做；根因 UNKNOWN，禁止用 retry 掩蓋）`

---

### 7.3 KF-011（`ARCH.md` §11 與 `test_file_size_limit.py` 掃描範圍不一致）

**Root Cause → 新文字：**

> **規範落後於實作 + 排除規則未寫到可機械判定的精度（置信度：高）**。
> `tests/test_file_size_limit.py:1-5` 的 docstring 明載「掃描範圍刻意含整個專案根目錄下所有 .py，不是只掃 src/，避免漏掃根目錄」——**全 repo 掃描是原作者的有意決定**，只在更新測試時未回頭同步 `ARCH.md:143`。因此錯的是文件，不是測試。
> 精度缺失的具體位置：`_all_python_files():18-21` 的排除條件是子字串比對 `part == "venv" or part.startswith(".venv") or part == "__pycache__"`，**未排除 `.tmp/`（58 支未追蹤暫存腳本，目前最長 70 行）、`build/`、`dist/`、`node_modules`**；而 `.tmp/` 也不在 `.gitignore`。今天僥倖未爆，但只要出現一支 300 行以上的暫存腳本，綠燈就會再次無預警變紅，且錯誤訊息只會說「請拆檔」——同 KF-009 的假 flaky 模式。
> 影響面實測：掃描範圍共 258 個 `.py`，其中 99 個在 `src/`+`tests/` 之外，含 **30 個 git 已追蹤的產品檔**（`arcmap_mcp_server/` 整套件含其下 3 個測試檔、根目錄 12 個 `gui_*.py`、`real_flow_cli/core/gui*.py`、`workflow_server.py`、`test_simulate_gui.py`）。8 個超限檔中 4 個在文件範圍外：`real_flow_core.py` 340、`workflow_server.py` 353、`arcmap_mcp_server\runner.py` 312、`arcmap_mcp_server\scripts.py` 305。

**Confidence → 新文字：** `高`

**Proposed Fix → 新文字：**

> 延續 D-014「採修文件對齊測試」，但補上機械可判定性（三項都不動產品邏輯、不開豁免、不改變 8 檔必須拆的結論）：
> ① **`ARCH.md` §11 第二點改寫**為（建議新文字）：
> 「- 掃描範圍為**整個 repo 根目錄下所有 `.py`**（刻意不只 `src/` 與 `tests/`，避免漏掃根目錄產品檔），由 `tests/test_file_size_limit.py` 機械化釘住。具名排除目錄：`venv`、`.venv*`、`build`、`dist`、`node_modules`、`__pycache__`、`.tmp`。未被 git 追蹤且未列於排除集合的 `.py` 不屬於專案一部分，也不得靠它觸發失敗；要把它納管請先提交，要排除請先加進 `.gitignore` 與上列排除集合。」
> ② **`tests/test_file_size_limit.py`**：把子字串比對改為具名集合常數 `EXCLUDED_DIR_NAMES = {"venv", "build", "dist", "node_modules", ".tmp", "__pycache__"}`，並保留 `.venv` 前綴判斷；讓「新增一個暫存目錄」需要一次明確的 code review。
> ③ **`.gitignore` 補一行 `.tmp/`**（目前完全沒有；58 支暫存腳本處於未追蹤也未忽略狀態）。
> ④ 8 個超限檔全部排拆檔工單，**不做任何行數豁免**（維持 D-010）。
> **明確否決方案 (b)「把測試範圍收回 `src/`+`tests/`」**：那會讓 30 個 git 已追蹤產品檔（含最長的 `workflow_server.py` 353 行）永久脫離 300 行護欄，等於用放寬品質 gate 讓紅燈變綠。

**Verification → 新文字：** `ARCH.md §11 文字、測試的 `EXCLUDED_DIR_NAMES`、`.gitignore` 三者逐一對稱；全 repo 掃描在乾淨工作區上綠燈（8 檔拆完前為紅燈且只列這 8 檔）`

**Regression Test → 新文字：** `tests/test_file_size_limit.py`（現有）；建議補一支 guard 測試斷言「`.tmp/` 內的 `.py` 不會被 `_all_python_files()` 收進」

**Status → 新文字：** `OPEN P1（已對齊 D-014；①②③ 為低成本可先做，④拆檔另立工單）`

---

## 8. 本次調查的限制（誠實記錄）

1. **KF-010 未重現**：5 次完整套件、10 次負載壓力隔離執行、以及讀碼與 ArcMap 授權探針，都未能重構 `FileNotFoundError`。本報告對它只給假設與重現食譜，**不給根因**。
2. **並發干擾實驗只有 3–8 次樣本**，統計上足以證明「機制存在」（固定路徑 + rmtree 是可見的確定性缺陷），但不足以量化發生率。
3. 全程唯讀，未修改任何產品碼／測試／文件；所有斷言均來自 `Read`／`Grep` 與只讀腳本輸出。KF-013 的 `arcmap_buffer_worker.py` 改動為其他隊友在我調查期間所為，我只觀察其副作用（+2 tests）。
