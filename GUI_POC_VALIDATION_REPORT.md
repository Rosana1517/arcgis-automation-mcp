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
| 本文件日期 | 2026-10-13 |
| 維護者 | gstack-qa-lead |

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
| 1.1 | `ACCEPTED → STARTED → PROGRESS → RESULT → FINISHED` 五種事件全部出現 | 依序出現、無缺漏、無多餘事件型別 | `real_machine` | `NOT_TESTED` |
| 1.2 | 每個事件的 `sequence` 嚴格遞增 | `sequence` 由 1 起連續 +1，無重複、無跳號、無倒退 | `real_machine` | `NOT_TESTED` |
| 1.3 | `protocol_version` 全事件一致（`"1.0"`） | 見 `src/arcgis_automation/worker_protocol.py:12` 白名單 | `real_machine` | `NOT_TESTED` |
| 1.4 | `FINISHED.payload.status == "succeeded"` 且輸出檔真的在磁碟上 | 不是只回報成功；用 `os.path.exists` 逐一驗證 RESULT 宣告的輸出路徑 | `real_machine` | `NOT_TESTED` |
| 1.5 | 事件透過 UTF-8 JSONL 邊界（Py2.7 worker → Py3 client）無亂碼 | 中文路徑不得讓 worker crash（KF-013 迴歸） | `real_machine` | `NOT_TESTED` |

---

## 2. Preview / 核准邊界

| # | 檢查項 | 判準 | 證據等級要求 | 目前狀態 |
|---|---|---|---|---|
| 2.1 | **preview 不產生持久輸出** | 呼叫 preview 後，正式輸出路徑上**不存在任何檔案**（不得有 `.shp`、不得有暫存副本殘留） | `real_machine` | `NOT_TESTED` |
| 2.2 | preview 產出落在隔離 preview 目錄，且不覆蓋既有資料 | 對照 `tests/test_export_preview_isolation.py:9,18` 斷言的策略；真機確認 preview_path 與正式 `output_path` 不同 | `real_machine` | `NOT_TESTED` |
| 2.3 | **核准前 Run Store 無 run 記錄** | commit 前以 `RunStoreRepository.get_run()` 查無該 run；commit 後才有 | `integration` | `NOT_TESTED` |
| 2.4 | 核准前 GUI 處於 Draft 態、不得出現「提交/確認」出口 | 見 `GUI_USER_JOURNEYS.md` 五態模型 | `unit`（GUI contract） | `NOT_TESTED` |

---

## 3. Digest / Token / 核准者防護

| # | 檢查項 | 判準 | 證據等級要求 | 目前狀態 |
|---|---|---|---|---|
| 3.1 | **digest 不符的 commit 被拒** | 改過 request（例如換 `output_path`）後沿用舊核准 → `ApprovalRequiredError`，且 adapter 的 `confirm_commit` **未被呼叫** | `unit` | `NOT_TESTED` |
| 3.2 | **preview_token 不符的 commit 被拒** | `HumanApproval.preview_token` ≠ 有效 token → 拒絕，`confirm_commit` 未被呼叫 | `unit` | `NOT_TESTED` |
| 3.3 | `approved_by` 為空／空白 → 被拒 | `""` 與 `"   "` 兩種都測；不可只測一種 | `unit` | `NOT_TESTED` |
| 3.4 | `approved=False` → 被拒 | 即使 digest/token 全對 | `unit` | `NOT_TESTED` |
| 3.5 | 核准資訊為「具名」而非匿名 | 畫面上顯示核准者 + 時間 + digest 前 8 碼 | `unit`（GUI contract） | `NOT_TESTED` |

> 3.1–3.4 的相依產品碼已在 `src/arcgis_automation/application_service.py:100-106`；
> 但 `application_service.py:102-103` 的 token 比對分支目前**無測試**（見
> `deliverables/gstack/qa-validation-inventory-2026-10-13.md` 的 gap #9）。
> 那一列的真機驗收要等 unit 迴歸先補上。

---

## 4. 中文路徑迴歸（KF-013）

| # | 檢查項 | 判準 | 證據等級要求 | 目前狀態 |
|---|---|---|---|---|
| 4.1 | 完整中文目錄 + 中文檔名跑通 Buffer 全鏈 | 全程成功、**無 `UnicodeEncodeError`**、worker exit 0 | `real_machine` | `NOT_TESTED` |
| 4.2 | 中文路徑在事件流中完整保留 | RESULT 的 `outputs[0].path` 與實際寫出的檔名逐字元相同，無 `?`／無 mojibake | `real_machine` | `NOT_TESTED` |
| 4.3 | Windows locale 為 cp950 的環境下仍成立 | `locale.getpreferredencoding()` = cp950；不得依賴系統預設編碼 | `real_machine` | `NOT_TESTED` |
| 4.4 | 單元層迴歸測試在 | `tests/test_worker_unicode_transport.py:80,101` 模擬 Py2 ascii-only stdout | `unit` | **尚未實跑** |

---

## 5. Cancel 語意

| # | 檢查項 | 判準 | 證據等級要求 | 目前狀態 |
|---|---|---|---|---|
| 5.1 | cancel 後保留 partial output 狀態 | Run 記錄為 `partial` / `cancelled`，**不得**為 `succeeded` | `real_machine` | `NOT_TESTED` |
| 5.2 | **不假稱成功** | `FINISHED.payload.status != "succeeded"`；若 GP 已產出部分資料，必須如實反映 | `real_machine` | `NOT_TESTED` |
| 5.3 | worker 收到 `CANCEL_REQUEST` 後回 `CANCEL_ACK` | 見 `worker_protocol.py:12` 已宣告 `CANCEL_ACK` 型別 | `integration` | `NOT_IMPLEMENTED`（worker 端無 cancel 處理） |
| 5.4 | cancel 不留下半套 shapefile | `.shp/.shx/.dbf/.prj` 四件一組狀態一致，不得留孤兒 `.shx` | `integration` | `NOT_TESTED` |
| 5.5 | cancel 後不 promote 部分輸出 | `FileCommitStrategy.promote` 未被呼叫，正式輸出路徑無檔案 | `integration` | `NOT_TESTED` |

> 5.3 標 `NOT_IMPLEMENTED`：`src/arcgis_automation/arcmap_buffer_worker.py` 的 `main()`
> 只 `readline()` 一次後跑到結束，沒有事件迴圈、沒有 `CANCEL_ACK`。這是
> **Phase 1 實作工作**，不是測試缺口。詳見 inventory 的 gap #6。

---

## 6. 進度衍生來源

| # | 檢查項 | 判準 | 證據等級要求 | 目前狀態 |
|---|---|---|---|---|
| 6.1 | **進度只從 ordered events 衍生** | 讀碼確認沒有任何程式用 stdout 文字推導進度條數值 | `unit`（code reading） | `NOT_TESTED` |
| 6.2 | 進度由 Run Store 狀態驅動，GUI state 為 derived | 對照 SPEC PART II hard rule 11「GUI state is derived, not authoritative」 | `unit` | `NOT_TESTED` |
| 6.3 | PROGRESS 事件含 `kind`/`completed`/`total` | 見 `arcmap_buffer_worker.py` 的 `STEP_BASED` 進度事件 | `real_machine` | `NOT_TESTED` |

---

## 7. 路徑與輸出邊界

| # | 檢查項 | 判準 | 證據等級要求 | 目前狀態 |
|---|---|---|---|---|
| 7.1 | 輸出已存在 → 拒絕（`OUTPUT_EXISTS`） | 拒絕時 `arcpy.Buffer_analysis` 未被呼叫 | `real_machine` | `NOT_TESTED` |
| 7.2 | 工作區外路徑 → 拒絕 | `input_layer` / `output_path` 解析後不在 workspace root 內 → 結構化錯誤 | `unit` + `real_machine` | `NOT_IMPLEMENTED`（產品碼無 workspace root 檢查） |
| 7.3 | `..` 穿越不得逃出工作區 | 見 `AGENTS.md`：「所有輸入與輸出路徑必須限制在工作區」 | `unit` | `NOT_IMPLEMENTED` |

---

## 8. 目前 POC 總覽

| 章節 | 項目數 | `PASS` | `NOT_TESTED` | `NOT_IMPLEMENTED` |
|---|---|---|---|---|
| 1 事件鏈 | 5 | 0 | 4 | 0 |
| 2 Preview/核准 | 4 | 0 | 4 | 0 |
| 3 Digest/Token | 5 | 0 | 5 | 0 |
| 4 中文路徑迴歸 | 4 | 0 | 4 | 0 |
| 5 Cancel 語意 | 5 | 0 | 4 | 1 |
| 6 進度衍生 | 3 | 0 | 3 | 0 |
| 7 路徑與輸出邊界 | 3 | 0 | 1 | 2 |
| **合計** | **29** | **0** | **25** | **3** |

### 結論

**POC 尚未通過。** 29 個檢查項中 0 個有本輪實測證據，25 個 `NOT_TESTED`、3 個 `NOT_IMPLEMENTED`。
本文件不得被引用為「功能完成」或「POC 通過」的依據。

### 解除 Blocked 的前置條件（依序）

1. 補 unit 層核准邊界迴歸（inventory 的 gap #8/#9 三個測試）→ 解鎖第 3 章。
2. workspace 路徑邊界契約定案並實作 → 解鎖第 7 章 7.2/7.3。
3. worker 改事件迴圈並實作 `CANCEL_ACK` → 解鎖第 5 章。
4. 以上就緒後，在 ArcMap 10.4.1 上跑一次完整 POC，逐項把 `NOT_TESTED` 改為 `PASS`＋證據附註。

> 引用 `VALIDATION_STATUS.md` 2026-10-12 章節的真機 Buffer / Unicode / Dependency Isolation
> 結果時，只能視為「個別 Gate 項目已有 `real_machine` 證據」，不得整章視為本 POC 已通過——
> 那些不是在這份 Buffer 垂直切片全鏈檢查表下逐項驗收的。
