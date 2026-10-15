# GUI POC 驗證報告

> **本文件是「驗證計畫 + 檢查表」與目前狀態，不是結果。**
> 沒跑的項目一律 `NOT_TESTED`。嚴禁 `NOT_TESTED = PASS`、`BLOCKED = PASS`。
> 依據：`AGENTS.md` 證據等級 `real_machine > integration > unit > mock`；SPEC v2.5 PART II
> Failure policy「NOT TESTED is never PASS」與 hard rule 26。

| 項目 | 值 |
|---|---|
| POC 範圍 | **Buffer 垂直切片全鏈**（＝ `GUI_USER_JOURNEYS.md` 的 Journey M） |
| 目標環境 | ArcMap Desktop **10.4.1**（BuildNumber 5686）、`C:/Python27/ArcGIS10.4/python.exe`（Python 2.7.14 32-bit） |
| 環境狀態 | 本機已安裝，真機可跑（由 `VALIDATION_STATUS.md` 2026-10-12 章節記錄，本文件引用該事實不再重跑環境探測） |
| 對應 SPEC | PART II hard rule 10/11/13/14/16/17/26；PART I §21 Worker Protocol、§30 覆寫政策 |
| 本文件日期 | 2026-10-13（**2026-10-15 真機重新驗收 + 缺口斷言補強 + 第 6/7 章證據映射收口**） |
| 維護者 | gstack-qa-lead（2026-10-15 由主理人沽思航重新驗收並更新） |

### 2026-10-15 真機重跑記錄（本文件主要更新）

| 腳本 | 結果 | 執行方式 |
|---|---|---|
| `tests/realmachine_buffer_orchestrator_acceptance.py` | **4/4 PASS** | 本機實跑：`C:/Program Files/Python39/python.exe` 驅動 + ArcMap 10.4.1 Py2.7 worker（＝產品拓撲） |
| `tests/realmachine_workspace_boundary_acceptance.py` | **5/5 PASS** | 同上 |

本次同時補上三個先前缺斷言的檢查項進驗收腳本：**1.3**（protocol_version 白名單值）、**2.1**（preview 後正式輸出路徑無檔案）、**6.3**（PROGRESS 負載含 kind/completed/total）。補完後重跑仍 4/4 PASS，故此三項有 2026-10-15 的真機證據。

---

## 0. 如何讀這張表

| 狀態 | 意義 |
|---|---|
| `NOT_TESTED` | 本輪**沒有**跑過這項，不構成任何 PASS |
| `PASS（附證據）` | 已跑過且通過，且必須在同一列寫明「證據來源」與「證據等級」 |
| `FAIL` | 跑過且失敗，必須寫明失敗細節 |
| `NOT_IMPLEMENTED` | 產品碼本身沒有這個行為，無法測，屬 Phase 1 實作工作而非測試缺口 |

任何一列標 `NOT_TESTED`，POC 整體結論就是「**尚未通過**」。不允許以其他列的 PASS 彌補。

---

## 1. 事件鏈完整性

| # | 檢查項 | 判準 | 證據等級要求 | 目前狀態 |
|---|---|---|---|---|
| 1.1 | `ACCEPTED → STARTED → PROGRESS → RESULT → FINISHED` 五種事件全部出現 | 依序出現、無缺漏、無多餘事件型別 | `real_machine` | **PASS（附證據）**：`realmachine_buffer_orchestrator_acceptance.py` case1（2026-10-15 真機）事件型別序列 == `[RunAccepted, RunStarted, Progress, Result, RunFinished]`、無缺漏、無額外型別。已知取捨：seq1 為核准閘門事件、seq2 為 worker ACCEPTED 映射，故有兩個 RunAccepted（型別不重複；已記錄於 `5797fb0`） |
| 1.2 | 每個事件的 `sequence` 嚴格遞增 | `sequence` 由 1 起連續 +1，無重複、無跳號、無倒退 | `real_machine` | **PASS（附證據）**：同上 case1，斷言 `sequences == 1..N`（實測 1–6）；`real_machine` |
| 1.3 | `protocol_version` 全事件一致（`"1.0"`） | 見 `src/arcgis_automation/worker_protocol.py:12` 白名單 | `real_machine` | **PASS（附證據）**：case1 內 `_protocol_version_problems()` 釘住 `WORKER_PROTOCOL_VERSION == "1.0"`；且 `worker_protocol.decode_message():36` 對任何不一致直接拋錯——真機跑完事件鏈即每條 wire 訊息都過了這道閘；`real_machine` |
| 1.4 | `FINISHED.payload.status == "succeeded"` 且輸出檔真的在磁碟上 | 不是只回報成功；用 `os.path.exists` 逐一驗證 RESULT 宣告的輸出路徑 | `real_machine` | **PASS（附證據）**：case1 終事件 `payload == {"status": "succeeded"}` + `os.path.exists(output_path)` 為真 + 重開 store 後 6 事件仍在；`real_machine` |
| 1.5 | 事件透過 UTF-8 JSONL 邊界（Py2.7 worker → Py3 client）無亂碼 | 中文路徑不得讓 worker crash（KF-013 迴歸） | `real_machine` | **PASS（附證據）**：case2 中文根目錄＋中文輸出檔名全程成功、RESULT `outputs[0].path` 與預期路徑逐字元相同；`real_machine`。輔助：`tests/test_worker_unicode_transport.py`（Py2 ascii-only stdout 模擬）+ 本機 locale cp950（`VALIDATION_STATUS.md` 2026-10-12 環境事實） |

---

## 2. Preview / 核准邊界

| # | 檢查項 | 判準 | 證據等級要求 | 目前狀態 |
|---|---|---|---|---|
| 2.1 | **preview 不產生持久輸出** | 呼叫 preview 後，正式輸出路徑上**不存在任何檔案**（不得有 `.shp`、不得有暫存副本殘留） | `real_machine` | **PASS（附證據）**：case1 斷言 preview 後 `os.path.exists(output_path)` 為假（2026-10-15 新增斷言）＋ preview 後 store run 數為 0；`real_machine` |
| 2.2 | preview 產出落在隔離 preview 目錄，且不覆蓋既有資料 | 對照 `tests/test_export_preview_isolation.py:9,18` 斷言的策略；真機確認 preview_path 與正式 `output_path` 不同 | `real_machine` | `NOT_TESTED`：v2.5 Buffer 鏈的 preview **沒有任何檔案產出**（只做驗證＋digest，見 2.1 證據），故「隔離 preview 目錄」在此鏈不適用；legacy `export_layout` 的 preview 隔離由 unit 層 `tests/test_export_preview_isolation.py` 覆蓋（源碼文字斷言 preview_path 重導向），但表定 `real_machine` 等級未取得 |
| 2.3 | **核准前 Run Store 無 run 記錄** | commit 前以 `RunStoreRepository.get_run()` 查無該 run；commit 後才有 | `integration` | **PASS（附證據）**：case1 —— preview 後 `_run_count == 0`、execute 核准後才建立（real_machine 涵蓋 integration 要求）；輔助 case4：錯 digest 的 execute 零新 run；`real_machine` |
| 2.4 | 核准前 GUI 處於 Draft 態、不得出現「提交/確認」出口 | 見 `GUI_USER_JOURNEYS.md` 五態模型 | `unit`（GUI contract） | `NOT_TESTED`：legacy GUI（`gui_*.py`）**無人工核准概念**（全檔無核准／Draft 態碼），v2.5 的核准態屬 Phase 2 GUI 重建，目前無產品碼可測；五態模型只有文件依據（`documentation` 不單獨宣稱功能完成） |

---

## 3. Digest / Token / 核准者防護

| # | 檢查項 | 判準 | 證據等級要求 | 目前狀態 |
|---|---|---|---|---|
| 3.1 | **digest 不符的 commit 被拒** | 改過 request（例如換 `output_path`）後沿用舊核准 → `ApprovalRequiredError`，且 adapter 的 `confirm_commit` **未被呼叫** | `unit` | **PASS（附證據）**：unit —— `tests/test_application_service.py::test_changed_request_cannot_reuse_old_approval` 與 `..._and_adapter_untouched`（`41ae291` 補，斷言 adapter 未被呼叫）；`real_machine` —— case4 錯 `preview_digest` → `ExecutionValidationError` + 零新 run（2026-10-15）。已知取捨：`command_digest` 排除 `approved_by`（否則 preview→execute 指紋永遠不符），其餘身份欄位（command_id/issued_at/actor/project_id/tool_id/arguments/runtime_id）全綁定（記錄於 `5797fb0`） |
| 3.2 | **preview_token 不符的 commit 被拒** | `HumanApproval.preview_token` ≠ 有效 token → 拒絕，`confirm_commit` 未被呼叫 | `unit` | **PASS（附證據）**：unit —— `tests/test_application_service.py::test_wrong_preview_token_is_rejected`（**閉合 inventory gap #9**，2026-10-15 隨套件 932 passed 實跑通過） |
| 3.3 | `approved_by` 為空／空白 → 被拒 | `""` 與 `"   "` 兩種都測；不可只測一種 | `unit` | **PASS（附證據）**：unit —— `tests/test_application_service.py::test_blank_approved_by_is_rejected`（parametrize 兩種空白） |
| 3.4 | `approved=False` → 被拒 | 即使 digest/token 全對 | `unit` | **PASS（附證據）**：unit —— `tests/test_application_service.py::test_approved_false_alone_is_rejected` |
| 3.5 | 核准資訊為「具名」而非匿名 | 畫面上顯示核准者 + 時間 + digest 前 8 碼 | `unit`（GUI contract） | `NOT_TESTED`：GUI 畫面上的具名核准顯示在 legacy GUI 無對應產品碼；v2.5 GUI 屬 Phase 2 重建 |

> 3.1–3.4 的相依產品碼在 `src/arcgis_automation/application_service.py` 的核准閘。
> **2026-10-15 更新**：inventory 的 gap #9（token 比對分支無測試）已由 `41ae291` 補上
> `test_wrong_preview_token_is_rejected` 閉合；真機層另有 case4 的 digest 閘證據。
> 3.5 仍 `NOT_TESTED`：GUI 畫面上的具名核准顯示屬 Phase 2 GUI 重建範圍。

---

## 4. 中文路徑迴歸（KF-013）

| # | 檢查項 | 判準 | 證據等級要求 | 目前狀態 |
|---|---|---|---|---|
| 4.1 | 完整中文目錄 + 中文檔名跑通 Buffer 全鏈 | 全程成功、**無 `UnicodeEncodeError`**、worker exit 0 | `real_machine` | **PASS（附證據）**：case2（2026-10-15 真機）——中文根目錄 `中文工作區` + 中文輸出 `緩衝輸出.shp`，status succeeded、事件鏈完整；輔助 KF-013 真機（`VALIDATION_STATUS.md` 2026-10-12：修復後全程成功、中文路徑完整保留） |
| 4.2 | 中文路徑在事件流中完整保留 | RESULT 的 `outputs[0].path` 與實際寫出的檔名逐字元相同，無 `?`／無 mojibake | `real_machine` | **PASS（附證據）**：case2 —— RESULT `outputs[0].path` 與 `zh_output` 逐字元比對（字串相等斷言）＋ `os.path.exists(zh_output)` 為真；`real_machine` |
| 4.3 | Windows locale 為 cp950 的環境下仍成立 | `locale.getpreferredencoding()` = cp950；不得依賴系統預設編碼 | `real_machine` | **PASS（附證據）**：本機 `locale.getpreferredencoding() = cp950`（`VALIDATION_STATUS.md` 2026-10-12 環境事實）；worker 明確以 UTF-8 位元組輸出事件（KF-013 修正），不依賴系統預設編碼；case2 在該環境 2026-10-15 實跑成功 |
| 4.4 | 單元層迴歸測試在 | `tests/test_worker_unicode_transport.py:80,101` 模擬 Py2 ascii-only stdout | `unit` | **PASS（附證據）**：`tests/test_worker_unicode_transport.py` 存在且模擬 Py2 ascii-only stdout；隨完整套件 2026-10-15 **932 passed** 實跑通過 |

---

## 5. Cancel 語意

| # | 檢查項 | 判準 | 證據等級要求 | 目前狀態 |
|---|---|---|---|---|
| 5.1 | cancel 後保留 partial output 狀態 | Run 記錄為 `partial` / `cancelled`，**不得**為 `succeeded` | `real_machine` | `NOT_TESTED`（**真機取消演練本機不可取得，如實記錄**）：無長時 GP 作業可鑽，Buffer 秒級完成，CANCEL_REQUEST 時序無法誠實控制。已有 unit+integration 證據（`test_execution_runtime.py` 合作取消斷言 run 狀態 == `cancelled`、`test_worker_cancel.py` 斷言 FINISHED{cancelled}），但表定 `real_machine` 等級未取得 |
| 5.2 | **不假稱成功** | `FINISHED.payload.status != "succeeded"`；若 GP 已產出部分資料，必須如實反映 | `real_machine` | `NOT_TESTED`（同 5.1 原因）；unit+integration 證據：`test_worker_cancel.py` 斷言終事件 `payload.status == "cancelled"` 且部分輸出已刪；`test_run_store.py` KF-018 專節驗證四終態原樣落地、未知回落 `failed` |
| 5.3 | worker 收到 `CANCEL_REQUEST` 後回 `CANCEL_ACK` | 見 `worker_protocol.py:12` 已宣告 `CANCEL_ACK` 型別 | `integration` | **PASS（附證據）**：`integration` —— `tests/test_worker_cancel.py`（確定性握手零睡眠、CANCEL_REQUEST→CANCEL_ACK→CLEANUP→FINISHED{cancelled} 完整序列＋sequence 斷言）＋ `tests/test_worker_process.py`（`sys.executable` spawn 真子程序：合作型發完整鏈、強制型忽略 stdin 被 kill）。殘留：真 Py2.7 worker 由同源碼＋單元覆蓋 |
| 5.4 | cancel 不留下半套 shapefile | `.shp/.shx/.dbf/.prj` 四件一組狀態一致，不得留孤兒 `.shx` | `integration` | **PASS（附證據）**：`integration` —— `test_worker_cancel.py` 斷言 CLEANUP `removed == [output_path + .shx/.dbf/.prj/.cpg 全部邊車]` 且逐一 `os.path.exists(...) is False`（`105bf3c` 家族刪除修正後的迴歸） |
| 5.5 | cancel 後不 promote 部分輸出 | `FileCommitStrategy.promote` 未被呼叫，正式輸出路徑無檔案 | `integration` | **PASS（附證據）**：`integration` + code reading —— `promote()` 唯一呼叫點在 `result_finalizer.py:24`，而 `ResultFinalizer` 在 `src/` 全 repo **零呼叫點**（2026-10-15 grep 確認），promote 在產品路徑不可達；取消鏈整合測試（真子程序 cancel）完全不經過 result_finalizer，正式輸出路徑由 worker 端刪除（見 5.4） |

> **2026-10-15 更正**：本段原記載「5.3 標 `NOT_IMPLEMENTED`、worker `main()` 只
> `readline()` 一次沒有事件迴圈」爲 KF-016 修復前的狀態。KF-016 取消語意已實作並
> RESOLVED（worker 兩檢查點 + daemon stdin watcher、CANCEL_REQUEST→CANCEL_ACK→
> CLEANUP→FINISHED{cancelled} 完整鏈，見帳本 KF-016 與 `b4eadeb`），5.3 現為
> **PASS（integration）**——上文 5.3 列即現行狀態，本段保留是為記錄該錯誤陳述的更正。

---

## 6. 進度衍生來源

| # | 檢查項 | 判準 | 證據等級要求 | 目前狀態 |
|---|---|---|---|---|
| 6.1 | **進度只從 ordered events 衍生** | 讀碼確認沒有任何程式用 stdout 文字推導進度條數值 | `unit`（code reading） | **PASS（附證據）**：`unit` —— ① `tests/test_worker_process.py::test_run_rejects_non_protocol_stdout`（含第二處斷言）：worker 輸出任何非 protocol 行 → `WorkerProcessError("worker emitted non-protocol stdout")`，結構上排除以 stdout 文字推導狀態；② code reading：`src/arcgis_automation/` 中 stdout 的消费者只有 `worker_process.py` 傳輸層（逐行 `decode_message`，見 `:80`）與兩個 worker 自身的輸出端，application/orchestrator/GUI 層零 stdout 解析（2026-10-15 grep 確認）；`real_machine` 輔助——真機 4/4 的進度資料全部來自 Run Store replay 的 `Progress` 事件 |
| 6.2 | 進度由 Run Store 狀態驅動，GUI state 為 derived | 對照 SPEC PART II hard rule 11「GUI state is derived, not authoritative」 | `unit` | **PASS（附證據）**：`unit` —— run 狀態單一推導鏈 `run_store.py:100 replay_events` + `_status_from_event`（四終態原樣、未知回落 failed，KF-018），由 `tests/test_run_store.py`（7 案例，KF-018 專節）與 `tests/test_buffer_orchestrator.py:100-109`（execute 結果 status 斷言來自 replay）釘住；真機驗收亦以 `store.replay_events()` 為唯一狀態來源。範圍限制：UI 呈現層本身的 GUI 綁定屬 Phase 2 重建（同 2.4），本項 unit 判準（Run Store 驅動、無 GUI 端權威狀態）已達成 |
| 6.3 | PROGRESS 事件含 `kind`/`completed`/`total` | 見 `arcmap_buffer_worker.py` 的 `STEP_BASED` 進度事件 | `real_machine` | **PASS（附證據）**：`realmachine_buffer_orchestrator_acceptance.py` 的 `_chain_assertions()` 釘住 Progress payload 必含 `kind`/`completed`/`total`（2026-10-15 新增斷言），重跑仍 4/4 PASS；`real_machine` |

---

## 7. 路徑與輸出邊界

| # | 檢查項 | 判準 | 證據等級要求 | 目前狀態 |
|---|---|---|---|---|
| 7.1 | 輸出已存在 → 拒絕（`OUTPUT_EXISTS`） | 拒絕時 `arcpy.Buffer_analysis` 未被呼叫 | `real_machine` | **PASS（附證據）**：`real_machine` —— `realmachine_buffer_orchestrator_acceptance.py` case3_output_exists_gate（POC 7.1 標註）：同參數再次 execute → `status == failed`、Error 事件 `normalized_error == "OUTPUT_EXISTS"`、首次輸出未被修改（size 比對），2026-10-15 真機 4/4 PASS；輔助 `VALIDATION_STATUS.md` 2026-10-12 真機第二次拒絕紀錄 |
| 7.2 | 工作區外路徑 → 拒絕 | `input_layer` / `output_path` 解析後不在 workspace root 內 → 結構化錯誤 | `unit` + `real_machine` | **PASS（附證據）**：`unit` + `real_machine` —— KF-015 已 RESOLVED（`ARCGIS_WORKSPACE_ROOT` + `workspace_paths.py`，三處 enforcement）；unit：`tests/test_arcmap_buffer_worker.py`（9 案例邊界）+ `test_output_commit.py` / `test_arcpy_adapter_utils.py` 邊界案例；real_machine：`realmachine_workspace_boundary_acceptance.py` case2（input 在 root 外 → `INPUT_PATH_OUTSIDE_WORKSPACE`）+ case3（output 在 root 外 → `OUTPUT_PATH_OUTSIDE_WORKSPACE`）+ case4（root 未設定 → `WORKSPACE_ROOT_UNSET`），5/5 PASS（KF-015 真機驗收，主理人獨立復現） |
| 7.3 | `..` 穿越不得逃出工作區 | 見 `AGENTS.md`：「所有輸入與輸出路徑必須限制在工作區」 | `unit` | **PASS（附證據）**：`unit` + `real_machine` —— case5_traversal_escape_output：`output_path = root/../escape5.shp` → `OUTPUT_PATH_OUTSIDE_WORKSPACE` 且 `escape5.shp` 未在 root 外落盤（real_machine，同上 5/5 PASS）；unit 邊界案例見 7.2 所列測試。殘留已知限制：Py2.7 `realpath` 不解析 Windows symlink/junction（記於 KF-015 與 `workspace_paths.py` docstring） |

---

## 8. 目前 POC 總覽

| 章節 | 項目數 | `PASS` | `NOT_TESTED` | `NOT_IMPLEMENTED` |
|---|---|---|---|---|
| 1 事件鏈 | 5 | 5 | 0 | 0 |
| 2 Preview/核准 | 4 | 2 | 2 | 0 |
| 3 Digest/Token | 5 | 4 | 1 | 0 |
| 4 中文路徑迴歸 | 4 | 4 | 0 | 0 |
| 5 Cancel 語意 | 5 | 3 | 2 | 0 |
| 6 進度衍生 | 3 | 3 | 0 | 0 |
| 7 路徑與輸出邊界 | 3 | 3 | 0 | 0 |
| **合計** | **29** | **24** | **5** | **0** |

### 結論（2026-10-15 更新）

**POC 仍未整體通過，但差距已縮小為 5 項且全部有明確性質判定。** 29 個檢查項中 24 項
`PASS（附證據）`、5 項 `NOT_TESTED`、0 項 `NOT_IMPLEMENTED`（原 3 項
`NOT_IMPLEMENTED` 已由 KF-015/KF-016 實作閉合並取得證據）。

剩餘 5 項 `NOT_TESTED` 的性質（**沒有的證據不假造**）：

| # | 原因性質 |
|---|---|
| 2.2 | legacy `export_layout` 的 preview 隔離有 unit 覆蓋，但表定 `real_machine` 等級未取得；v2.5 Buffer 鏈 preview 無檔案產出，本項對該鏈不適用 |
| 2.4 | 核准前 GUI Draft 態五態模型——legacy GUI 無核准概念，v2.5 GUI 屬 Phase 2 重建，無產品碼可測 |
| 3.5 | 具名核准的 GUI 呈現——同上，Phase 2 GUI 範圍 |
| 5.1 / 5.2 | **真機取消演練本機不可取得**（無長時 GP 作業可鑽，Buffer 秒級完成，CANCEL_REQUEST 時序無法誠實控制）；已有 unit+integration 證據（真子程序雙向傳輸/kill），但表定 `real_machine` 等級未取得 |

### 解除 Blocked 的前置條件（依序）

1. ~~補 unit 層核准邊界迴歸~~ → **已完成**（`41ae291`，3.1–3.4 PASS）。
2. ~~workspace 路徑邊界契約定案並實作~~ → **已完成**（KF-015，7.2/7.3 PASS）。
3. ~~worker 改事件迴圈並實作 `CANCEL_ACK`~~ → **已完成**（KF-016，5.3 PASS）。
4. ~~跑真機 POC 逐項轉 PASS~~ → **已完成**（2026-10-15 真機 4/4，第 1/3/4/6/7 章轉 PASS）。
5. **尚缺**：① 第 2.4/3.5 兩項 GUI 態需 Phase 2 GUI 重建後才有產品碼可測；② 5.1/5.2 需長時 GP 作業的真機環境才能誠實演練；③ 真機 Gate 矩陣（KF-004，SPEC §66 共 22 項）尚未跑。

> 引用 `VALIDATION_STATUS.md` 2026-10-12 章節的真機 Buffer / Unicode / Dependency Isolation
> 結果時，只能視為「個別 Gate 項目已有 `real_machine` 證據」，不得整章視為本 POC 已通過——
> 那些不是在這份 Buffer 垂直切片全鏈檢查表下逐項驗收的。本文件 2026-10-15 的 PASS 項
> 均已逐一映射到「本檢查表下」的具體案例/斷言（案例編號與檔案行址見各列）。

> 引用 `VALIDATION_STATUS.md` 2026-10-12 章節的真機 Buffer / Unicode / Dependency Isolation
> 結果時，只能視為「個別 Gate 項目已有 `real_machine` 證據」，不得整章視為本 POC 已通過——
> 那些不是在這份 Buffer 垂直切片全鏈檢查表下逐項驗收的。
