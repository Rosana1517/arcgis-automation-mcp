# QA 驗證盤庫（QA / 收尾與 Phase 1 Coverage Gap 分析）

盤點日期：2026-10-13
執行者：gstack-qa-lead
規格依據：`Portable_AI_GIS_SPEC_v2.5_Canonical_Execution_Edition.md`（只讀 PART I 15–1871、PART II 1873–2171、PART III 2173–2215；PART IV 之後為 ARCHIVED — DO NOT EXECUTE）
專案鐵律：`AGENTS.md` — 證據等級 `real_machine > integration > unit > mock`；`documentation` 不得單獨宣稱功能完成
SPEC PART II Failure policy：**`NOT TESTED is never PASS`**。本文件所有未執行項目一律記 `NOT_TESTED`，不存在 `NOT_TESTED = PASS` 的敘述。

---

## A. 現況測定（實測，非引用）

### A.1 執行環境與指令

| 項目 | 值 |
|---|---|
| 工作目錄 | `C:/Users/Tong/Desktop/Project 2\ArcGIS自動化操控` |
| Python | `C:/Program Files\Python39\python.exe`（3.9.6）＋ pytest 8.4.2 |
| 指令 | `python -m pytest -q --no-header -p no:cacheprovider -rs` |
| 執行時間 | 79.48 秒 |
| 設定的 testpaths | `["tests", "arcmap_mcp_server/tests"]`（`pyproject.toml`） |
| pythonpath | `["src", "."]` |

### A.2 實際結果

```
836 tests collected in 2.13s
1 failed, 832 passed, 3 skipped in 79.48s
```

| 指標 | 數值 |
|---|---|
| collected | **836** |
| passed | **832** |
| failed | **1** |
| skipped | **3** |
| errors | **0** |
| collection errors | **0** |

### A.3 失敗測試清單與原因

| 測試 | 原因 | 歸屬 |
|---|---|---|
| `tests/test_file_size_limit.py::test_no_python_file_exceeds_300_lines` | `ARCH.md` §11 規定單一 `.py` 不超過 300 行，`PROJECT_ROOT.rglob("*.py")` 掃出 8 個檔超限 | KF-001（OPEN） |

失敗訊息中的 8 個超限檔與行數：

| # | 檔案 | 行數 |
|---|---|---|
| 1 | `workflow_server.py` | 353 |
| 2 | `real_flow_core.py` | 340 |
| 3 | `src/arcgis_automation/legacy_bridge_worker.py` | 338 |
| 4 | `src/arcgis_automation/workflow/nodes.py` | 316 |
| 5 | `src/arcgis_automation/adapters/arcpy_legacy_adapter.py` | 315 |
| 6 | `arcmap_mcp_server/runner.py` | 312 |
| 7 | `arcmap_mcp_server/scripts.py` | 305 |
| 8 | `src/arcgis_automation/adapters/arcpy_legacy_data_sources.py` | 304 |

### A.4 skipped 測試清單與原因

| 測試 | 原因 |
|---|---|
| `tests/test_benchmark.py:35` | 需要 `pytest-benchmark` 插件，尚未安裝 |
| `tests/test_benchmark.py:46` | 同上 |
| `tests/test_benchmark.py:55` | 同上 |

> 三個 skip 全部是**工具缺失**造成的環境跳過，不是功能未實作。本文件不將 skipped 視為任何形式的 PASS。

### A.5 與既有文件的比較

| 來源 | 記錄數字 | 與實測差異 |
|---|---|---|
| `VALIDATION_STATUS.md` L9（2026-10-08 舊章節） | 830 passed / 3 skipped / 1 failed | passed **+2** |
| `VALIDATION_STATUS.md` L51（2026-10-12 章節內表格） | 「估 830 passed / 3–4 skipped / 1 failed」 | 標記為**估計值**，skipped 寫成區間 3–4 |
| `KNOWN_FAILURES.md` L9（KF-001 欄位） | 830 passed / 3 skipped / 1 failed | passed **+2** |

說明：

1. 本輪實測 **832 passed / 3 skipped / 1 failed（836 collected）**。
2. 增量 **+2 passed** 的來源可完全解釋：`tests/test_worker_unicode_transport.py`（KF-013 的迴歸測試）新增 2 個測試。此為 2026-10-12 那一輪加入，舊文件的 830 尚未更新。
3. 失敗數與 skipped 數與文件一致；`1 failed` 是同一條 300 行限制測試，非新增退化。
4. **文件建議（寫給文件的 owner）**：`VALIDATION_STATUS.md` L51 把數字寫成「估 830 / 3–4 / 1」，與同章節其他地方不一致。建議改為實測的「832 passed / 3 skipped / 1 failed」並註明量測日期與指令；`KNOWN_FAILURES.md` KF-001 欄位同建議更新為 832。在改寫之前，本文件以本次實測為唯一可引用數字。

### A.6 量測過程可見的環境雜訊（非測試失敗）

```
Error in atexit._run_exitfuncs:
PermissionError: [WinError 5] 存取被拒。: 'C:/Users/Tong/AppData/Local/Temp/pytest-of-Tong/...'
```

這是 pytest 退出時清理暫存目錄的 ACL 問題，發生在測試斷言已結算之後，對下列數字（832 / 3 / 1）沒有影響。對應既有紀錄 KF-002（沙箱 `Path.resolve()` 被拒），分類為 `ENVIRONMENT_LIMITATION`，不是產品缺陷，也不算第二次 failure。

### A.7 本輪套件的證據等級分布（快照）

| 證據等級 | 測試檔數 |
|---|---|
| `real_machine` | **0**（pytest 套件內沒有任何一項真的呼叫 ArcPy / ArcGIS runtime） |
| `integration` | 15（真實 SQLite / 真實檔案系統 / 多模組接線） |
| `mock` | 41（以 fake/mock 取代 ArcPy、subprocess、MCP client、LLM client 等外部邊界） |
| `unit` | 28（純邏輯／純資料契約） |
| `unit(static)` | 12（以 `read_text()` 對原始碼做字串斷言，非執行） |
| `script` | 5（非 pytest 收集的手動腳本：4 個 `realmachine_*.py` + `prepare_xlsx_acceptance.py`） |

關鍵事實：套件中每個 `arcpy` 都是注入的假物件（`arcpy_module=fake_arcpy` 或 `patch("...arcpy...")`），或目錄 `arcgis_automation/adapters/`。`arcpy` 模組在本機 Python 3.9 根本無法 import（僅存在於 ArcMap 的 Python 2.7.14）。因此 **pytest 套件的 832 passed 全部屬於 unit / integration / mock 等級，沒有任何一項可當成 `real_machine` 證據**。真機證據只存在於 `VALIDATION_STATUS.md` 的 2026-10-12 章節（真機 Buffer、Unicode path、Dependency Isolation 等），那一輪記錄「已落地、禁止重做」，本文件不再重跑。

---

## B. Phase 1（Buffer 垂直切片）Coverage Gap 分析

### B.0 判讀規則

三個等級的定義，避免模糊：

- **已覆蓋**：有專門測試釘住該邊界的「預期行為」，且斷言打到重點（不只是順帶跑過）。
- **部分覆蓋**：有測試碰到相鄰邏輯，但該邊界的**唯一正確行為沒有被釘住**，或只在非目標層級被釘住。
- **未覆蓋**：沒有任何測試；或底層機制根本不存在（此時同時是實作缺口）。

行號來自 2026-10-13 讀碼結果。

### B.1 邊界覆蓋總表

| # | 邊界 | 狀態 | 現有測試（檔:行） | 缺口說明 |
|---|---|---|---|---|
| 1 | worker 事件協定 — duplicate event → 忽略 | **已覆蓋** | `tests/test_run_store.py:9`（L12–14 `append_event(first) is True` → `is False`）、`tests/test_execution_supervisor.py:8` | Run Store 層的冪等已釘住；測試名稱未明示「duplicate」，只有斷言層可見 |
| 2 | worker 事件協定 — stale sequence → 拒絕 | **部分覆蓋** | `tests/test_run_store.py:21`（L27–29 斷言 `ValueError`「expected 1」） | 只測到「往前跳」（seq 2 在期望 1 時被拒）；「往回走／重複序列」這類 stale 沒有專屬案例 |
| 3 | worker 事件協定 — missing sequence → 恢復 / replay | **部分覆蓋** | `tests/test_run_store.py:9`（replay ordered events）、`tests/test_run_store.py:31`（reopen 後 replay + checkpoint 完好） | replay 有測；**recover 完全沒有** — Run Store 遇到 gap 的實際行為是 `raise ValueError`，沒有恢復語意可測 |
| 4 | worker timeout | **部分覆蓋** | `tests/test_execution_supervisor.py:17`（僅 unit 級：記錄 `WORKER_TIMEOUT`、run 狀態轉 `failed`） | 只有 unit 級：沒有真的殺掉子程序、沒有超時後的輸出清理、沒有區分 `failed` vs `partial` |
| 5 | partial output | **部分覆蓋** | `tests/test_result_finalizer.py:4`（清理未成功的 temp 輸出）、`tests/test_recovery.py:6`（只清 temp root 內既有檔）、`tests/test_output_commit.py`（promote / 拒絕已存在） | 都是檔案層通用邏輯；**Buffer 專屬的 partial 清理沒有測**（shapefile 的 `.shp/.shx/.dbf/.prj` 四個檔要一起處理） |
| 6 | cancel 語意 | **未覆蓋** | `tests/test_execution_supervisor.py:8`（只測 `cancellation_request()` 產出的 bytes 是 `CANCEL_REQUEST`） | worker 端**沒有取消機制**：`arcmap_buffer_worker.main()` 讀一行 request 後一路跑到 `FINISHED` 才返回；`worker_protocol.py:12` 有 `CANCEL_REQUEST/CANCEL_ACK` 定義但沒有實作方。`AGENTS.md`/SPEC hard rule 13「Cancellation must handle partial outputs」目前無符合性 |
| 7 | unicode transport | **已覆蓋** | `tests/test_worker_unicode_transport.py:80`（fake arcpy + ascii-only stdout，斷言輸出為合法 UTF-8 位元組、中文路徑完整保留）、`:101`（走完整 `main()`）、`tests/test_worker_protocol.py:8` | 本項是全垂直切片最完整的一項：unit 有假 stdout 模擬，真機有 `VALIDATION_STATUS.md` 2026-10-12 章節的 `real_machine PASS`（KF-013 RESOLVED） |
| 8 | preview / approval digest 不符 → 拒絕 | **已覆蓋** | `tests/test_application_service.py:59`（改過的 request 不得沿用舊 approval）、`tests/test_execution_service.py:29`（`preview_digest="wrong"` → `ExecutionValidationError`） | `application_service.py:104` 與 `execution_service.py:56` 兩條 digest 比對都有測試釘住 |
| 9 | preview_token 不符 → 拒絕 | **部分覆蓋** | `tests/test_mcp_tools.py:124`（`confirm_commit` 錯 token → 拒絕，且不呼叫 adapter） | **只有 MCPTools 層**。`application_service.py:102` 的 `if approval.preview_token != preview.preview_token` 沒有專門測試 — `test_application_service.py:35` 傳的是**正確** token，只檢驗了 `approved_by` 為空 |
| 10 | approved_by 為空 → 拒絕 | **已覆蓋** | `tests/test_application_service.py:35`（`approved_by=""` → `ApprovalRequiredError`）、`tests/test_execution_service.py:29`（`approved_by` 空 → `ExecutionValidationError`） | 兩層都有 |
| 11 | 輸出已存在 → `OUTPUT_EXISTS` 拒絕 | **已覆蓋** | `tests/test_arcmap_buffer_worker.py:26`（fake arcpy `Exists→True` → `OUTPUT_EXISTS`，且 `arcpy.calls == []` 證明沒跑 Buffer）、`tests/test_application_service.py:70`（preview 前就擋掉） | unit（mock arcpy）完整；真機 `real_machine PASS` 見 `VALIDATION_STATUS.md` 2026-10-12 章節 |
| 12 | workspace 外路徑 → 拒絕 | **未覆蓋（且未實作）** | 無 | `arcmap_buffer_worker.py` **完全沒有路徑邊界檢查**：`grep -rn "workspace_root\|is_relative_to\|ARCGIS_WORKSPACE" src/` 結果為空。現有路徑防護只有 Flask workflow API 的 traversal 測試（`tests/test_workflow_api_security.py:36/46/252`），與 Buffer 執行路徑無關。這同時違反 `AGENTS.md` 鐵律第 4 條「所有輸入與輸出路徑必須限制在工作區，禁止路徑穿越與未確認覆寫」 |

### B.2 統計

| 狀態 | 數量 | 項目 |
|---|---|---|
| 已覆蓋 | **5** | #1 duplicate→ignore、#7 unicode transport、#8 digest 不符、#10 approved_by 空、#11 OUTPUT_EXISTS |
| 部分覆蓋 | **5** | #2 stale sequence、#3 missing sequence→recover/replay、#4 worker timeout、#5 partial output、#9 preview_token |
| 未覆蓋 | **2** | #6 cancel 語意、#12 workspace 外路徑 |

只有 #7（unicode transport）同時具備 unit 與 `real_machine` 證據。#11 具備 mock unit + 真機紀錄。其餘 10 項都只有 unit 或更低的證據等級。

### B.3 逐項缺口細節（含 P 級）

| 缺口 | 優先級 | 性質 | 說明 |
|---|---|---|---|
| **G-12 workspace 外路徑未實作** | **P0** | 實作缺口 | Buffer worker 直接吃 `arguments["input_layer"] / output_path`，沒有 root 邊界。任意路徑可被寫入，違反 `AGENTS.md` 鐵律與 SPEC §30 output policy。這是安全類缺口，同時是商業軟體的資料外洩面 |
| **G-06 cancel 語意未實作** | **P0** | 實作缺口 | SPEC hard rule 13。worker 端沒有事件迴圈、沒有 `CANCEL_ACK`、沒有中途中止。`ExecutionSupervisor.cancellation_request()` 只是組訊息；沒有任何消費者 |
| **G-04 worker timeout 僅 unit** | **P1** | 測試缺口 | `ArcGISWorkerProcess`（`worker_process.py:24` `subprocess.Popen`）的逾時終止與清理沒有測試。`tests/test_worker_process.py` 的 2 個測試都 `patch` 掉 subprocess。超時後 `.shp/.shx` 殘留會被下一個 run 誤判成 `OUTPUT_EXISTS` |
| **G-05 partial output 無 Buffer 專屬清理** | **P1** | 測試缺口 | shapefile 是多檔格式，只清 `.shp` 會留下孤兒 sidecar，後續 read_state / Buffer 會讀到不完整資料 |
| **G-09 preview_token 在 ApplicationService 層未測** | **P1** | 測試缺口 | 一行 `if`（`application_service.py:102-103`）沒有專屬斷言；重構時悄悄刪掉不會讓任何測試變紅 |
| **G-02 stale sequence 語意不完整** | **P2** | 測試缺口 | 「往復重放的 sequence」沒有釘住，重連／網關重送場景沒有保護 |
| **G-03 sequence gap 沒有 recover 語意** | **P2** | 設計缺口（需裁示） | Run Store 目前是 `raise`。產品需要的是「丟棄 gap 之前的所有 event 並 replay」還是「標記 run 為 failed」？這是 SPEC 行為選擇問題，不是純測試問題，需要 owner 決策 |

---

## C. 測試生成計畫（只出計畫，本文件不新增任何測試檔）

### C.0 計畫使用方式

每一列給出：測試名稱、斷言內容、所需證據等級、依賴項。新增測試檔前依團隊規則先取得主理人核准。兩條 P0 缺口（G-12、G-06）**先要有實作才寫測試**，因此這兩列的依賴項寫的是實作前置，不是測試前置。

### C.1 P0 缺口對應計畫

#### T-01（對應 G-12，workspace 外路徑 → 拒絕）

| 項目 | 內容 |
|---|---|
| 測試名稱 | `test_buffer_worker_rejects_input_layer_outside_workspace_root` |
| 斷言內容 | `execute_request()` 在 `input_layer` 指向 workspace root 之外（例：`C:/Windows/System32/x.shp`）時，事件序列以 `ERROR` + `FINISHED{status: failed}` 收尾，`payload.normalized_error == "OUTPUT_PATH_OUTSIDE_WORKSPACE"`，且 `arcpy_module.Exists` / `Buffer_analysis` **完全沒被呼叫**（`arcpy.calls == []`） |
| 斷言內容 2 | `output_path` 同樣在 root 之外時，拒絕行為一致（同一 normalized_error，不得先跑 `Exists` 再拒絕） |
| 證據等級 | `unit`（fake arcpy，與 `tests/test_arcmap_buffer_worker.py:26` 相同手法） |
| 依賴項 | **實作前置**：`arcmap_buffer_worker.execute_request()` 需要 workspace root 參數（env 或 request payload），並新增 `OUTPUT_PATH_OUTSIDE_WORKSPACE` 常數；`tests/test_arcmap_buffer_worker.py` 的既有 2 個測試要補上 root 參數才會繼續通過 |

#### T-02（對應 G-12，真實子程序的端到端路徑拒絕）

| 項目 | 內容 |
|---|---|
| 測試名稱 | `test_worker_process_rejects_outside_workspace_before_spawn` |
| 斷言內容 | `ArcGISWorkerProcess` 收到 root 之外路徑時，在 `subprocess.Popen` **之前**就丟出錯誤（斷言 `mock_popen.assert_not_called()`），錯誤不是 `WorkerProcessError` 而是路徑驗證錯誤 |
| 證據等級 | `integration`（patch `subprocess.Popen`，驗證未 spawn；真機版另跑一條 `real_machine`） |
| 依賴項 | 同上實作前置；`tests/test_worker_process.py` 現有 2 個測試的 mock 方式需相容 |

#### T-03（對應 G-06，cancel 語意）

| 項目 | 內容 |
|---|---|
| 測試名稱 | `test_buffer_worker_acknowledges_cancel_and_preserves_partial_output` |
| 斷言內容 | worker 在Buffer 進行中收到 `CANCEL_REQUEST` 後，輸出 `CANCEL_ACK`（sequence 嚴格遞增）→ `FINISHED{status: "cancelled"}`；已產生的 partial `.shp` 檔案**保留在 temp 目錄**（不得宣稱成功，`status != "succeeded"`），Run Store 記錄 `RunCancelled` 而非 `RunFinished` |
| 證據等級 | `integration`（fake arcpy 的 `Buffer_analysis` 用可控 sleep，測試執行緒送取消訊號；真的驗證殺程序要用 `real_machine`） |
| 依賴項 | **實作前置**：worker 改成事件迴圈模式（read request → execute → 監聽 cancel 通道），`worker_protocol.py` 已有 `CANCEL_ACK` / `CLEANUP` 事件類型可掛；`execution_supervisor.py:36` 的 `_application_event_type` 已有 `CancelAcknowledged` 對照 |

### C.2 P1 缺口對應計畫

#### T-04（對應 G-04，worker timeout）

| 項目 | 內容 |
|---|---|
| 測試名稱 | `test_worker_process_kills_child_on_timeout_and_cleans_partial_shapefile` |
| 斷言內容 | 把 `ARCGIS_BRIDGE_TIMEOUT_SECONDS` 設成極小值、讓 `Buffer_analysis` 睡超過上限 → 子程序被 `terminate/kill`（斷言 kill 方法被呼叫）、逾時後 temp 目錄下的 `.shp/.shx/.dbf/.prj` 四個檔全數不存在、Run Store 的 run 狀態為 `failed` 且 `normalized_error == "WORKER_TIMEOUT"` |
| 證據等級 | `integration`（真 spawn 一個只 `sleep` 的子程序，不碰 arcpy） |
| 依賴項 | 無實作前置；`tests/test_execution_supervisor.py:17` 可保留為 unit 版 |

#### T-05（對應 G-05，partial output 清理）

| 項目 | 內容 |
|---|---|
| 測試名稱 | `test_buffer_partial_shapefile_artifacts_are_removed_on_failure` |
| 斷言內容 | `execute_request()` 的 `Buffer_analysis` 丟例外 → `FINISHED{status: failed}`；接著 temp 清理後 shapefile 家族四件套全部消失；**獨立的 .shx/.dbf/.prj 不得留下** |
| 斷言內容 2 | 反例：若輸出已經 `Exists`，即使 Buffer 稍後失敗也不得動到既有輸出（保留原檔） |
| 證據等級 | `integration`（真實 tmp_path 檔案，fake arcpy；真機 ArcMap 異常的 partial .gdb 另跑 `real_machine`） |
| 依賴項 | 決定「誰負責清 shapefile 家族」— 建議放 `recovery.py` 而非 worker，需要 owner 確認職責邊界 |

#### T-06（對應 G-09，preview_token 不符）

| 項目 | 內容 |
|---|---|
| 測試名稱 | `test_commit_tool_rejects_mismatched_preview_token` |
| 斷言內容 | `ApplicationService.commit_tool()` 收到 `HumanApproval(preview_token="wrong-token", ...)` 時拋 `ApprovalRequiredError`（訊息含「preview token 不符」），且 `mcp_tools.confirm_commit` **未被呼叫** |
| 證據等級 | `unit`（沿用 `tests/test_application_service.py` 的 Adapter + `tools.confirm_commit = Mock()` 斷言未呼叫） |
| 依賴項 | 無；只需要新測試檔 |

#### T-07（對應 G-09，digest 與 token 的組合敗壞）

| 項目 | 內容 |
|---|---|
| 測試名稱 | `test_commit_tool_rejects_when_digest_matches_request_but_not_preview` |
| 斷言內容 | 傳入 `request_digest == _digest(request)` 但 `!= preview.request_digest` → `ApprovalRequiredError`。這是 `application_service.py:104` 第二半個條件的專屬斷言，目前沒有任何測試打到 |
| 證據等級 | `unit` |
| 依賴項 | 無 |

### C.3 P2 缺口對應計畫

#### T-08（對應 G-02，stale sequence）

| 項目 | 內容 |
|---|---|
| 測試名稱 | `test_run_store_rejects_replayed_and_backward_sequence` |
| 斷言內容 | 已 append seq 1, 2, 3 後，再送 seq 2 或 seq 1 → `ValueError`；且 `replay_events()` 結果長度仍是 3（不得把 stale event 寫進去） |
| 證據等級 | `integration`（真實 SQLite tmp_path，與 `tests/test_run_store.py` 同手法） |
| 依賴項 | 若 Run Store 目前只擋 forward gap，需要補 backward 判斷（實作小改） |

#### T-09（對應 G-03，sequence gap 的 recover 語意）

| 項目 | 內容 |
|---|---|
| 測試名稱 | （**待裁示後命名**）兩種候選行為各一條測試 |
| 斷言內容 | 方案 A「容忍 + 重放」：送 seq 1, 3（缺 2）→ 不 raise，`replay_events()` 回傳可對終態。方案 B「嚴格標記失敗」：送 seq 1, 3 → raise 且 run 狀態被標記 `failed`（不是留在 `running`） |
| 證據等級 | `integration` |
| 依賴項 | **需 owner 裁示**採 A 或 B；這是 SPEC 行為選擇，不是測試問題 |

### C.4 建議新增順序（依「風險 ÷ 成本」排序）

1. **T-06 / T-07**（preview_token / digest 組合）— 零依賴、零實作成本、直接補上 B.1 #9 的部分覆蓋。
2. **T-08**（stale sequence）— 零依賴或極小改動。
3. **T-01**（workspace root 拒絕）— 需先做 P0 實作，但這是唯一會影響資料安全的缺口，優先度最高。
4. **T-05**（partial shapefile 清理）— P1 且不需真機即可推進。
5. **T-04**（timeout）與 **T-03**（cancel）— 需要 worker 結構調整（事件迴圈），放同一批改動。
6. **T-09** 等裁示。

> 以上全部是**計畫**。依團隊規則，實際新增任何測試檔前會先問主理人，不自行動筆。

---

## D. 本文件未執行清單（不宣稱任何結果）

以下項目在 2026-10-13 本輪**沒有執行**，一律記為 `NOT_TESTED`，不得被任何文件引用為通過依據：

| 項目 | 狀態 | 原因 |
|---|---|---|
| 真機 Buffer（任何路徑） | `NOT_TESTED`（本輪） | 已由 `VALIDATION_STATUS.md` 2026-10-12 章節記錄為 `real_machine PASS`；該輪「已落地、禁止重做」，本輪不重跑、不複製、不引用 |
| ArcGIS Pro probe | `NOT_TESTED` | 本機未安裝 ArcGIS Pro |
| worker kill / timeout 的真子程序驗證 | `NOT_TESTED` | 需先有 T-04 |
| cancel 的真機驗證 | `NOT_TESTED` | worker 端無取消機制（G-06） |
| Run Store 跨程序 resume 真機驗證 | `NOT_TESTED` | 尚未整合 |
| 端到端 GUI（Launch → Buffer → Result） | `NOT_TESTED` | POC 檢查表見 `GUI_POC_VALIDATION_REPORT.md`，全部項目尚未跑 |
| 300 行限制的拆檔 | `NOT_TESTED` | 有 8 檔待拆（見 A.3），屬 KF-001 |
| `tests/test_benchmark.py` 三個效能測試 | `SKIPPED` | `pytest-benchmark` 外掛未安裝。skipped 不等於 PASS |

## E. 附註：本輪可確認的環境事實

為了讓後續測試有正確前提，本輪重新確認（非產品行為，屬環境事實）：

| 項目 | 值 |
|---|---|
| ArcMap 版本 | `C:/Program Files (x86)\ArcGIS\Desktop10.4`，`GetInstallInfo('desktop')` → Version `10.4.1`、BuildNumber `5686` |
| ArcGIS Python | `C:/Python27/ArcGIS10.4/python.exe` → Python 2.7.14 32-bit |
| `arcpy` 於主程序 Python 3.9 | **無法 import**（`ModuleNotFoundError`）— 這正是套件中所有 arcpy 都必須是注入假物件的原因 |
| 授權 | `CheckProduct('ArcInfo')` → `Available` |
| pytest 收集數 | `836 tests collected` |

以上環境事實與 `VALIDATION_STATUS.md` 2026-10-12 章節一致，沒有推翻其中的任何一項。

---

## 附：本文件自身的證據等級

本文件屬 `documentation`。其中的 Python 執行結果（A 節）為實際命令輸出，可重現；B 節為讀碼推論；C 節為計畫。依 `AGENTS.md`，本文件**不得單獨**用於宣稱任何功能完成。

## B. Phase 1 Buffer 垂直切片 coverage gap 分析

盤點範圍以 team-lead 指定的 10 個邊界為準，另補入 2 個在讀碼時發現、同一條鏈上的實際缺口（preview 持久輸出與核准前 run 記錄、進度衍生來源），共 **12 項**。

判定標準：

| 等級 | 定義 |
|---|---|
| 已覆蓋 | 有專門測試直接斷言該邊界行為，失敗路徑真的被觸發 |
| 部分覆蓋 | 有斷言，但只覆蓋其中一個分支、或只到外層而內層分支未測、或只有 unit 而缺 real_machine |
| 未覆蓋 | 沒有任何測試斷言該邊界；若程式碼也不存在該行為，記為「未覆蓋（未實作）」 |

### B.1 三級清單

| # | 邊界 | 狀態 | 現有測試（檔:行） | 缺口描述 |
|---|---|---|---|---|
| 1 | duplicate event → ignore | **已覆蓋** | `tests/test_run_store.py:9`（L12–14 斷言同一 event 第二次 `append_event` 回 `False`）；`tests/test_execution_supervisor.py:8` | 只在 Run Store 層驗證冪等；未寫成「重送 duplicate 走 `supervisor.ingest()` 回 `False`」的具名測試 |
| 2 | stale sequence → reject | **部分覆蓋** | `tests/test_run_store.py:21`（L27–29：append seq 2 但期望 1 → `ValueError "expected 1"`） | 只測「跳號」；**未測 sequence 倒退**（在 seq 2 之後重送 seq 1）、也未測 duplicate sequence |
| 3 | missing sequence → recover/replay | **部分覆蓋** | `tests/test_run_store.py:9`（replay 有序事件）；`:31`（reopen 後 replay + checkpoint 完整） | **recover 完全未覆蓋**：Run Store 遇缺號目前只 `raise`，沒有任何補洞/恢復行為，也沒有對應測試 |
| 4 | worker timeout | **部分覆蓋** | `tests/test_execution_supervisor.py:17`（supervisor 記 `WORKER_TIMEOUT`，run status→`failed`） | 只有 supervisor 記錄層；**未測真的 kill 子行程**（`subprocess.Popen().kill()`）、未測 timeout 後不確定輸出的清理、未區分 `failed` vs `partial` |
| 5 | partial output | **部分覆蓋** | `tests/test_result_finalizer.py:4`（未成功時清 temp output）；`tests/test_output_commit.py:23`（promote 拒絕已存在輸出）；`tests/test_recovery.py:6` | 全為通用 file-level；**無 Buffer 專屬**：worker 中途失敗後 `.shp/.shx/.dbf/.prj` 這組 sidecar 是否被清乾淨沒有測試 |
| 6 | cancel 語意 | **未覆蓋** | 僅 `tests/test_execution_supervisor.py:8` L12 斷言 `cancellation_request()` 編出 `CANCEL_REQUEST` 訊息 | **worker 端根本沒有 cancel 實作**：`src/arcgis_automation/arcmap_buffer_worker.py` 的 `main()` 只 `readline()` 一次後跑到結束，無 `CANCEL_ACK`、無事件迴圈。對應 SPEC Part II hard rule 13「Cancellation must handle partial outputs」 |
| 7 | unicode transport | **已覆蓋** | `tests/test_worker_unicode_transport.py:80`、`:101`（含 ascii-only stdout 模擬）；`tests/test_worker_protocol.py:8` | unit 層完整；real_machine 層證據已由 `VALIDATION_STATUS.md` 2026-10-12 章節記錄（KF-013 `RESOLVED (real_machine)`），本輪不再重跑 |
| 8 | preview/approval digest 不符 → 拒絕 | **已覆蓋** | `tests/test_application_service.py:59`（改過的 request 無法沿用舊核准）；`tests/test_execution_service.py:29`（`preview_digest` 不符 → `ExecutionValidationError`） | `src/arcgis_automation/application_service.py:104` 的 `approval.request_digest != preview.request_digest` 分支（當兩者都不等於新 digest 的第二半條件）無獨立測試 |
| 9 | preview_token 不符 → 拒絕 | **部分覆蓋** | `tests/test_mcp_tools.py:124`（MCPTools 層：錯 token → raise，且 adapter 未被呼叫） | **ApplicationService 層沒有**：`src/arcgis_automation/application_service.py:102-103` 的 `approval.preview_token != preview.preview_token` 無專門測試——`tests/test_application_service.py:35` 傳入的 token 其實是**正確的**，測的是 `approved_by` 空 |
| 10 | approved_by 為空 → 拒絕 | **已覆蓋** | `tests/test_application_service.py:35`（`approved_by=""` → `ApprovalRequiredError`）；`tests/test_execution_service.py:29`（同樣空值 → `ExecutionValidationError`） | 無 |
| 11 | 輸出已存在 → `OUTPUT_EXISTS` | **已覆蓋** | `tests/test_arcmap_buffer_worker.py:26`（fake arcpy `Exists=True` → ERROR `OUTPUT_EXISTS` 且 `arcpy.calls == []`，確認沒呼叫 GP）；`tests/test_application_service.py:70`（preview 前即拒） | unit 層完整；real_machine 層證據已由 `VALIDATION_STATUS.md` 記錄。`arcmap_buffer_worker.py:32` 只接受終態字串，未區分「輸出存在」與「覆寫政策」，可再細化 |
| 12 | workspace 外路徑 → 拒絕 | **未覆蓋（未實作）** | 僅 `tests/test_workflow_api_security.py:36,46,252` 覆蓋 workflow API 的 `..` 穿越 | **`grep` `src/` 全目錄找 `workspace_root` / `ARCGIS_WORKSPACE_ROOT` / `is_relative_to` → 0 命中**；`arcmap_buffer_worker.py` 對 `input_layer` / `output_path` 沒有任何路徑邊界檢查。直接違反 `AGENTS.md`：「所有輸入與輸出路徑必須限制在工作區，禁止路徑穿越與未確認覆寫」。**P0** |

統計：**已覆蓋 5 / 部分覆蓋 5 / 未覆蓋 2**。

### B.2 Top 5 gaps（按優先序）

| 順位 | Gap | 嚴重度 | 理由 |
|---|---|---|---|
| 1 | #12 workspace 路徑邊界未實作 | **P0** | 同時違反 `AGENTS.md` 明文鐵律與 SPEC「路徑限制在工作區」；在 Buffer 是唯一正式執行入口的前提下，這是資料外洩/覆寫洞，屬安全問題不是 refactor |
| 2 | #6 cancel 語意未覆蓋 + worker 無 cancel 實作 | **P0** | SPEC Part II hard rule 13。且需改 `arcmap_buffer_worker.py` 架構（單次 readline → 事件迴圈），屬 Phase 1 實作工程而非補測，必須排進排程 |
| 3 | #4 worker timeout 只有 supervisor 記錄層 unit test | **P1** | 「真的殺掉子行程」與「timeout 後未知輸出清理」都沒測，逾時處理是客戶環境最容易踩的故障模式 |
| 4 | #5 partial output 無 Buffer 專屬測試 | **P1** | shapefile 是多檔群組，部分輸出會留下孤兒 `.shx`/`.dbf`，後續 run 的 `OUTPUT_EXISTS` 判斷會被污染 |
| 5 | #9 ApplicationService 層 preview_token 比對未測 | **P1** | 核准邊界是商業軟體的核心把手，缺一條迴歸線 |

第五名之後（同列 P1）：#2 stale sequence 倒退、#3 recover via replay、#8 `preview.request_digest` 第二半分支。

### B.3 與 KF-009 / KF-010 / KF-011 的關係

- **KF-009（套件不具確定性）**：紀錄 Run1 829/3/2、Run2 829/4/1。本輪我連續兩次實測皆為 **832/3/1**（76.92s、79.48s），兩次完全一致。這是正向數據點但**不足以關閉 KF-009**——KF-009 建議的是「連續 3 次比對」，本輪只做 2 次。KF-009 維持 `OPEN P1`。
- **KF-010（`--diagnostics` 偶發寫檔失敗）**：本輪兩次 `-rs` 輸出中 `test_real_flow_cli_diagnostics` 皆在 passed 區，未複現。但同 KF-009 邏輯，未複現 ≠ 已修，維持 `OPEN P1`。
- **KF-011（`ARCH.md` §11 與測試掃描範圍不一致）**：本輪實測再次確認 8 個超限檔中有 4 個（`real_flow_core.py` 340、`workflow_server.py` 353、`arcmap_mcp_server\runner.py` 312、`arcmap_mcp_server\scripts.py` 305）落在 `ARCH.md:143` 宣稱的「`src/` 與 `tests/`」範圍之外。KF-011 給的兩個選項仍未決定，這個決定會直接影響 A.3 那 8 個檔是「拆 8 個」還是「拆 4 個」。**這是本輪 1 failed 的前置決策，不應繼續擱置。**

---

## C. 測試生成計畫（只出計畫，不寫測試檔）

> 本節僅為計畫。未經 team-lead 核准不得新增任何測試檔；相依項中標 `BLOCKED` 者表示需先有產品碼變更。

### C.1 #12 workspace 外路徑 → 拒絕（P0）

| 測試名稱 | 斷言內容 | 證據等級 | 依賴項 |
|---|---|---|---|
| `test_buffer_worker_rejects_output_outside_workspace_root` | `output_path` 解析後不在 workspace root 之下（四種變體：`..` 穿越、絕對路徑跳到其他磁碟、UNC `\\host\share`、symlink 逃逸）→ 回 `ERROR` 事件且 `normalized_error="OUTPUT_PATH_OUTSIDE_WORKSPACE"`，`arcpy.Buffer_analysis` 未被呼叫（`arcpy.calls == []`） | unit（fake arcpy） | **BLOCKED**：需先在 `arcmap_buffer_worker.execute_request()` 加入 workspace root 參數或讀 `ARCGIS_WORKSPACE_ROOT`；契約名稱需 team-lead 核准 |
| `test_buffer_worker_rejects_input_layer_outside_workspace_root` | 同上四種變體作用於 `input_layer` → `INPUT_PATH_OUTSIDE_WORKSPACE`，未呼叫 GP | unit（fake arcpy） | 同上 |
| `test_workspace_root_allows_legitimate_relative_and_absolute_inside_root` | 反向斷言：工作區內的相對路徑與絕對路徑都應放行，不得誤殺 | unit（fake arcpy） | 同上 |
| `test_real_unicode_path_inside_workspace_buffer_succeeds` | 工作區內完整中文目錄＋中文檔名 → 成功，KF-013 迴歸 | real_machine | ArcMap Desktop 10.4.1 / `C:/Python27/ArcGIS10.4/python.exe`（本機已確認可用，`VALIDATION_STATUS.md` 2026-10-12 章節） |

### C.2 #6 cancel 語意（P0）

| 測試名稱 | 斷言內容 | 證據等級 | 依賴項 |
|---|---|---|---|
| `test_worker_loop_acknowledges_cancel_request_before_started` | worker 讀到 `CANCEL_REQUEST` → 回 `CANCEL_ACK`，不再呼叫 `Buffer_analysis`，以 `FINISHED{status:"cancelled"}` 結束，輸出目錄無任何檔案 | unit（fake arcpy + 假 stdin/stdout） | **BLOCKED**：`arcmap_buffer_worker.main()` 須由單次 `readline()` 改為事件迴圈 |
| `test_cancel_during_execution_preserves_partial_output_state` | `Buffer_analysis` 中途 raise cancel → worker 保留既有部分輸出、送 `CANCEL_ACK` + 以 `FINISHED{status:"partial"}` 收尾，不可為 `succeeded` | integration（fake worker + 真 `RunStoreRepository`） | **BLOCKED**：需 `ExecutionSupervisor` 有 cancel 傳遞路徑（目前只有 `cancellation_request()` 編碼函式） |
| `test_cancel_cleans_or_reclaims_partial_shapefile_sidecars` | 取消後 `.shp/.shx/.dbf/.prj` 四件一組狀態一致（全清或全留），不得留下孤兒 `.shx` | integration | **BLOCKED**：`recovery.py` 需具備 shapefile sidecar group 感知 |
| `test_real_cancel_mid_buffer_on_arcmap_runtime` | 真機送大 buffer 後發 cancel → 收到 `CANCEL_ACK`、run 記為 `partial/cancelled`、無半套 shapefile | real_machine | ArcMap 10.4.1；需 C.2 前三項先綠 |

### C.3 #4 worker timeout（P1）

| 測試名稱 | 斷言內容 | 證據等級 | 依賴項 |
|---|---|---|---|
| `test_supervisor_timeout_kills_worker_process` | 送一支 sleep 超過 timeout 的 worker → 逾時後 `process.poll()` 非 `None`（真的死掉），run status=`failed`，事件含 `WORKER_TIMEOUT` | integration（真 `ArcGISWorkerProcess`） | 需一支可注入的慢 worker fixture；`worker_process.py` 需暴露 wait/timeout 介面 |
| `test_timeout_cleans_unknown_output_from_interrupted_run` | worker 已產出部分檔案才逾時 → 逾時後不確定輸出被清或被標記，不得留孤兒 sidecar | integration | 依賴 C.3 第一項 |
| `test_real_timeout_on_arcmap_runtime_records_structured_error` | 真機讓 GP 卡住（或注入）→ 觀察到 `WORKER_TIMEOUT` 且 ArcMap 子行程無殘留 | real_machine | ArcMap 10.4.1；需前兩項先綠 |

### C.4 #5 partial output（P1）

| 測試名稱 | 斷言內容 | 證據等級 | 依賴項 |
|---|---|---|---|
| `test_buffer_partial_failure_leaves_no_orphan_shapefile_sidecar` | fake arcpy `Buffer_analysis` 在產出 `.shp` 後失敗 → `tmp_path` 內無半套 `.shp/.shx/.dbf/.prj` | integration（fake arcpy + `tmp_path`） | **BLOCKED**：`recovery.py`/`result_finalizer.py` 需 sidecar 感知 |
| `test_cancelled_run_does_not_promote_partial_output` | cancelled 時 `FileCommitStrategy.promote` 未被呼叫，臨時目錄被清，正式輸出路徑不存在 | integration | 需 `OutputCommit` + `ResultFinalizer` 在 cancel 路徑接線 |
| `test_real_buffer_failure_mid_gp_leaves_no_partial_output` | 真機以無效輸入觸發 GP 中途失敗 → 無殘留、`FINISHED{status:"failed"}` | real_machine | ArcMap 10.4.1；需前兩項先綠 |

### C.5 #9 / #8 preview_token 與 digest 邊界（P1，成本最低，可立刻做）

| 測試名稱 | 斷言內容 | 證據等級 | 依賴項 |
|---|---|---|---|
| `test_commit_rejects_mismatched_preview_token` | `HumanApproval(preview_token="wrong-token")` → `ApprovalRequiredError("人工批准的 preview token 不符")`，且 `Adapter.confirm_commit` 未被呼叫 | unit | 無（純補測，釘住 `application_service.py:102-103`） |
| `test_commit_rejects_approval_digest_differing_from_preview_digest` | `approval.request_digest` == 新 request 的 digest，但 != `preview.request_digest` → 拒絕（釘住 `application_service.py:104` 第二半） | unit | 無 |
| `test_commit_rejects_when_preview_token_matches_but_digest_stale` | token 對、digest 舊 → 拒絕；與 C.5 前兩項組成三維組合 | unit | 無 |

### C.6 #2 / #3 sequence 語意（P1）

| 測試名稱 | 斷言內容 | 證據等級 | 依賴項 |
|---|---|---|---|
| `test_run_store_rejects_stale_regressed_sequence` | append seq 2 成功後再 append seq 1（同 run、同或不同 event id）→ `ValueError` | integration（真 SQLite） | **BLOCKED**：Run Store 對「倒退」的目前行為未定義（只測過跳號），需先確認規格預期 |
| `test_run_store_recovers_missing_sequence_via_replay` | 模擬中間 event 遺失 → 以既有 ordered events 重新建構 checkpoint，`get_run()` 狀態回到 `running`，不得 raise 後卡死 | integration | **BLOCKED**：Run Store 需實作 recover；目前只有 raise |

### C.7 執行順序建議

| 批次 | 內容 | 理由 |
|---|---|---|
| 第一批 | C.5 全部 3 個 + C.6 的 `stale_regressed` | 無 `BLOCKED` 相依、純補測、當天可綠、直接提升核准邊界迴歸覆蓋 |
| 第二批 | C.1 的 2 個單元測試 + 需求方確認 `ARCGIS_WORKSPACE_ROOT` 契約與錯誤碼命名 | 需要 team-lead 先核契約，是本輪唯一 P0 中「可只靠加碼 + 小改動」完成的 |
| 第三批 | C.4 + C.2 + C.3 的 real_machine 項目 | 需前兩批的 unit/integration 先綠，且需在 ArcMap 真機上跑，佔用授權機台 |
