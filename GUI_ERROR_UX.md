# GUI 錯誤 UX

> SPEC v2.5 §53（GUI Error UX）+ §55（Accessibility）。上游：`GUI_USER_JOURNEYS.md` 失敗分支、`GUI_SCREEN_INVENTORY.md` S09、`GUI_WIREFRAMES.md` W-09、`APPLICATION_EVENT_SCHEMA.md`。
> 撰寫：2026-10-13 主理人（設計顧問未落盤，降級親撰）。

## 1. Structured Error Surface 七項欄位（固定，不可增減）

| # | 欄位 | 內容規則 | 來源 |
|---|---|---|---|
| 1 | What happened | 一句正常語言描述「發生了什麼」，不用術語；注明是否已產生任何輸出 | run 終態 + `Result`/`Error` event |
| 2 | Probable cause | normalized_error 對應的可讀原因；附 evidence 與 confidence；confidence 低時明說「不確定」 | normalized error code + cause evidence |
| 3 | Recommended action | 具體下一步（改欄位/換路徑/關程式/重試）；不可執行動作說明為何不可執行 | error code → action 對照表（§2） |
| 4 | Retry availability | safe retry 是否可用、條件為何；unsafe retry 說明理由 | retry policy + 失敗階段判定 |
| 5 | Diagnostic ID | 一律顯示；客戶回報時只需提供此 ID | Run Store run_id + diagnostic manifest |
| 6 | Technical details | 預設**折疊**；展開才顯示 raw error、事件尾端、環境快照 | event payload（raw_error 只進此處） |
| 7 | Export diagnostic | 匯出按鈕；套用資料分類與 redaction（§3） | diagnostics package |

規則：
- raw ArcPy error（例：`arcpy.ExecuteError 000426`）**不得**作為第一眼內容，只能出現在折疊後的 Technical details。
- 錯誤訊息不得暴露內部堆疊、絕對路徑（未 redact 時）、secret 或 worker 協定細節。
- 同一 run 的多個錯誤必須收斂為一個 surface，逐事件堆叠會嚇退使用者。

## 2. Normalized error code → cause / action 對照表

| Normalized error | Probable cause（UI 文案要點） | Recommended action | Safe retry |
|---|---|---|---|
| `OUTPUT_EXISTS` | 輸出路徑已存在，系統刻意不放行覆寫 | 換輸出路徑；如需覆寫走獨立 policy/approval（不提供一鍵覆寫） | 是（改路徑後） |
| `VALIDATION_FAILED` | 欄位格式、單位或 schema 不符 | 依標示修正欄位後重新 preview | 是（修正後） |
| `INPUT_PATH_OUTSIDE_WORKSPACE` | 輸入圖層路徑不在 workspace 根目錄內（SA-01/KF-015 邊界政策） | 將資料移進工作區，或在環境設定調整 `ARCGIS_WORKSPACE_ROOT` 後重新 preview | 是（移入工作區或改根後） |
| `OUTPUT_PATH_OUTSIDE_WORKSPACE` | 輸出路徑不在 workspace 根目錄內（含 `..` 穿越解析後越界） | 改用工作區內的輸出路徑；不得引導使用者移到別處寫入 | 是（改路徑後） |
| `WORKSPACE_ROOT_UNSET` | 環境未設定 `ARCGIS_WORKSPACE_ROOT`，邊界政策預設拒絕（fail closed） | 聯繫部署者設定工作區根目錄；屬環境配置問題，非使用者輸入錯誤 | 否（先設根目錄） |
| `INVALID_DISTANCE_VALUE` | 距離數值不合法：非數值、bool、零/負數、科學記號，或字串距離無法解析（SA-02/KF-022） | 改為大於 0 的十進位數值（如 500 或 500.5）；字串形式用「數值 單位」（如 "500 Meters"） | 是（修正後） |
| `INVALID_DISTANCE_UNIT` | 距離單位不在白名單：只接受 Meters／Kilometers（大小寫寬容）；feet 等單位本契約不定義轉換語意 | 改用 Meters 或 Kilometers；需要其他單位時聯繫產品方評估契約擴充 | 是（換單位後） |
| `RUN_CANCEL_TIMEOUT` | 取消請求送出後 worker 在寬限時間內未回應（GP 執行中無法中斷），系統已強制終止並清理部分輸出（KF-016） | 顯示「已強制取消」+ 清理結果；部分輸出可能殘留時提示檢查輸出路徑；不必重試同等取消 | 是（重新執行） |
| `ARCPY_EXECUTION_ERROR` | ArcGIS 工具在執行期回错（資料、授權或工具狀態） | 展開 technical details 看 raw error；依指示修正資料或環境後重試 | 視原因；不明時匯出診斷 |
| `WORKER_UNICODE_TRANSPORT_ENCODE_ERROR` | worker 與主程序傳輸邊界編碼失敗（KF-013 真實案例：Buffer 已成功但事件無法回傳） | 升級/回報此 build；輸出可能已產生，先檢查輸出路徑 | 升級前不應重試同等路徑 |
| `WORKER_TIMEOUT` | worker 超過 timeout_policy 被終止 | 顯示「已取消／清理中」；說明 partial output 處理方式；不得假稱成功 | 是（加大 timeout 或縮小資料） |
| `LOCK_*` | 輸出或資料被其他程式/ArcMap 鎖定 | 顯示 lock 類型與建議關閉的程式；safe retry 可用性 | 是（解鎖後） |
| `RUNTIME_UNAVAILABLE` | 偵測不到可用 ArcGIS runtime 或能力 TTL 過期 | 顯示已偵測清單 + 「重新偵測」+「匯出診斷」；不得隱藏工具 | 否（先修環境） |
| `LICENSE_BLOCKED` | 授權過期、簽章失敗或 key 撤銷 | 聯繫授權管理員；顯示 entitlement 狀態與支援範圍 | 否 |
| `UNKNOWN` | 無法分類 | 顯示原始資訊 + Diagnostic ID；**不臆測根因** | 匯出診斷後人工判定 |

對照表維護規則：新增 normalized_error 時必須同票加進本表與 `KNOWN_FAILURES.md`；沒有 cause/action 的錯誤碼不得上線。

## 3. 診斷包匯出與資料分類

| 分類 | 內容 | 匯出政策 |
|---|---|---|
| SAFE | 事件序列、錯誤碼、工具與 runtime 版本、耗時 | 可匯出 |
| SENSITIVE | 絕對路徑、圖層名、專案名、要素數 | 預設 redact（path/identifier 以雜湊或相對呈現）；可在 Settings 關閉 redact 但需二次確認 |
| SECRET | 授權 key、token、provider 憑證 | 永不匯出 |
| DO_NOT_EXPORT | 客戶明示不可外帶的資料內容 | 不進入診斷包；只記錄中繼資料 |

- 匯出檔名固定帶 Diagnostic ID：`diagnostics-<diag-id>.zip`。
- 匯出前顯示將包含哪幾類資訊（§1 欄位 7 的延伸），避免「不知道按下去會帶出什麼」。

## 4. 可及性（§55）

1. 錯誤不得只靠顏色傳達；圖示 + 文字並存（例：`! Buffer failed`）。
2. Technical details 的展開/折疊必須鍵盤可達，有可見 focus。
3. Export diagnostic、Retry、Close 都在預設 tab order 上；對話框開啟時 focus 落在「接下來做什麼」而不是 raw error。
4. 長錯誤文本不截斷為「…」而無展開途徑。

## 5. 與其他畫面的關係

- S05 欄位驗證失敗：走本 surface 的第 2 型（`VALIDATION_FAILED`），附欄位高亮返回表單，不中斷已填資料。
- S07 執行期失敗：Monitor 轉本 surface，附事件尾端與 partial output 狀態。
- S10 歷史 run 的錯誤：重放時以相同 surface 呈現當時的 normalized error 與 Diagnostic ID。
- 三條旅程（M/W/A）共用同一 surface 實作，不得各寫一套。

## 6. 已知教訓（KF-013）

`WORKER_UNICODE_TRANSPORT_ENCODE_ERROR` 的存在本身就是 UX 教訓：舊行為中 Buffer 已成功、輸出已落盤，但客戶端只看得到 `worker exited with 1`——使用者完全無法判斷資料是否安全。因此本 surface 的第 1 欄必須回答「是否已產生任何輸出」，第 4 欄必須在輸出可能已存在時指向檢查而非盲目重試。
