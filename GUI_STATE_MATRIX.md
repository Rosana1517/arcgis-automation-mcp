# GUI 狀態矩陣

> SPEC v2.5 §7 順序第 6 步。上游：`GUI_USER_JOURNEYS.md`（五態模型 §0）、`GUI_SCREEN_INVENTORY.md`（S01–S14）、`GUI_WIREFRAMES.md`（W-01–W-12）。
> 撰寫：2026-10-13 主理人（設計顧問未落盤，降級親撰）。

## 0. 閱讀方式

- 五態：`Suggestion`、`Draft`、`Approved`、`Executing`、`Result`（終態細分 Succeeded / Partial / Failed / Cancelled）。
- 矩陣儲存格語意：**顯示什麼 / 可觸發什麼 / 禁止什麼**。
- 所有狀態由 Run Store 的 durable truth 與有序事件派生（hard rule 11）；ViewModel 不得持久化為執行事實。

## 1. 畫面 × 五態矩陣

| 畫面 | Suggestion | Draft | Approved | Executing | Result |
|---|---|---|---|---|---|
| S01 Shell | 工具列項目帶「建議」徽章；Top bar 無 run 進行中指示 | Top bar 顯示 `«Draft»`；主區路由到 S05/S06 | Top bar 顯示核准者前 8 碼；主區轉 S07 | Monitor 區即時更新；允許取消 | Results/History tab 可切換；顯示 Diagnostic ID |
| S02 Project | 不使用 | 專案未開啟前不得離開；Draft 未送 command | 不適用 | 不適用 | 開啟後路由到 S04 |
| S03 Environment | 不使用 | Runtime 可切換；能力附 evidence/TTL | 同 Draft（環境狀態與 run 狀態正交） | preflight 結果常駐；失敗即中止 | 顯示本 run 實際使用的 runtime 與 evidence |
| S04 Tool Explorer | 建議來源列表；每項只有「採用此建議」 | 選定工具開 S05；metadata 可讀 | 工具選擇鎖定（如需換工具＝捨棄目前 Draft） | 工具瀏覽仍可（唯讀） | 可選新工具開始新 Draft |
| S05 Parameter Form | 建議轉入時徽章換成 `«Draft»`；常駐「尚未對地圖做任何變更」 | 表單可編輯；本地驗證；Preview enabled 條件見 §3 | 參數區唯讀；顯示核准者+時間+digest 前 8 碼 | 表單鎖定；只保留取消 | 「再跑一次」以舊參數開新 Draft（新 approval） |
| S06 Preview/Approval | 建議不得直接進入本畫面（須先轉 Draft） | 顯示 plan digest、diff、風險、「尚未執行」；出口只有 Approve/Reject | 顯示 approved_by + 時間 + digest；ExecuteToolCommand 已派發 | 畫面可留但只剩监控連結 | 可重看該次 preview 快照（不可修改） |
| S07 Execution Monitor | 不使用 | 不使用 | 不使用 | 真實進度種類+已耗時+Cancel；禁第二個同 lane execute | 完成後自動轉 S08 |
| S08 Result/Minimal Map | 不使用 | 不使用 | 不使用 | 不使用 | 輸出清單+最小地圖+Diagnostic ID；超限 fallback 明示 |
| S09 Structured Error | 不适用 | 驗證失敗可帶草稿值返回（欄位高亮） | 不適用（核准後錯誤走監控） | timeout/crash/partial 走此畫面，附 safe retry 判定 | Failed/Cancelled 的錯誤內容 |
| S10 Run History | 不使用 | 不使用 | 不使用 | 顯示進行中 run（唯讀監控） | 重播任一历史 run 的參數/輸出/事件/錯誤 |
| S11 Settings/License | 不使用 | 不使用 | 不使用 | 可使用（與 run 正交） | 可使用 |

## 2. 狀態轉換表

| # | From → To | 觸發者 | 觸發條件 | 產生物 / 事件 |
|---|---|---|---|---|
| T1 | Suggestion → Draft | 使用者按「採用此建議」 | 建議 payload 工具+參數齊全；不支援能力不得進入 | 草稿建立（尚無 command） |
| T2 | Draft → Draft | 使用者編輯參數 | 本地驗證通過 | plan digest 重算 |
| T3 | Draft → 終止 | 使用者捨棄/Reject | — | 無任何 durable 記錄 |
| T4 | Draft → Approved | 使用者按「核准並執行」+ 填批准者 | preview 已生成；preview_digest 與當前參數一致 | `ApproveToolCommand` → Run Store approval（preview_token + request_digest 綁定） |
| T5 | Approved → Executing | `ExecuteToolCommand` ack | approved_by / preview_digest / preview_token 三重比對通過 | `RunAccepted` event（sequence 起算） |
| T6 | Executing → Result(Succeeded) | `RunFinished(succeeded)` + `Result` | 事件有序到達、無缺口 | outputs + Diagnostic ID |
| T7 | Executing → Result(Partial) | `RunFinished(status=partial)` | cleanup 完成 | partial outputs 明確標示，不得混同成功 |
| T8 | Executing → Result(Failed) | `Error` event | normalized_error 落地 | S09（七項欄位） |
| T9 | Executing → Result(Cancelled) | `CancelRunCommand` → `CancelAcknowledged` | cleanup status 可知 | partial output 處理權歸使用者 |
| T10 | Result → Draft | 使用者「再跑一次」 | 必为新 command；不得沿用舊 approval | 新 Draft（重新走 T4/T5） |
| T11 | any → S09 | 結構化錯誤 | normalized_error 產生 | error surface + Diagnostic ID |

## 3. 禁止轉換（硬規則）

| # | 禁止 | 原因 |
|---|---|---|
| F1 | Suggestion → Executing | 跳過 Draft 與人工核准（§0.2-1） |
| F2 | Suggestion → Approved | 核准必須面對完整參數與 diff，不是一句建議 |
| F3 | Draft → Executing | 未經具名核准（hard rule：preview → approval → commit 三閘門） |
| F4 | Approved → Draft（原地編輯） | 核准綁定 immutable digest；改參數＝捨棄重來（T10 路徑） |
| F5 | Executing → Approved | 執行中不得追加或變更核准 |
| F6 | Result → Executing（無新 command） | 重跑必須是新 Draft/新核准 |
| F7 | 任何 AI 路徑 → Executing | AI 沒有直接執行路徑（hard rule 6；A 旅程一律經 ApproveAIPlanCommand → ExecuteToolCommand） |
| F8 | Draft 期間寫入任何 durable truth | Run Store 在 Approved 前不產生 run 記錄 |

## 4. 元件級 enabled / entitlement 矩陣

| 元件 | enabled 條件 | 不可用時的呈現（禁止只灰掉） |
|---|---|---|
| Preview 按鈕（S05） | Draft + 本地驗證全過 + DataProfile 未超預算或已確認降級 | 欄位高亮 + `VALIDATION_FAILED`；超預算顯示降級策略與警告 |
| Approve & Run（S06） | Draft + preview 已生成 + digest 存在 + approved_by 已填 | 缺 digest → 說明「請先預覽」；空批准者 → 欄位錯誤 |
| Execute（派發） | Approved 且三重比對通過 | digest/token 不符 → 拒絕訊息（不暴露堆疊） |
| Cancel（S07） | Executing | Cancelling → disabled + cleanup 指示 + 已耗時 |
| Retry（S09） | Failed 且 policy 判定 safe retry 可用 | unsafe retry → 說明為何不可重試 |
| 工具列項目（S04） | entitlement 允許 | `UPGRADE_REQUIRED` / `RUNTIME_UNAVAILABLE` 徽章 + 原因 + 可行動作 |
| Runtime 下拉（S03） | environment probe ready | probe 失敗 → 重新偵測 + 匯出診斷入口 |
| AI 面板（S14） | Phase B 未上線 | `UPGRADE_REQUIRED` + 「可改用 Manual 旅程」引導，不得靜默禁用 |

## 5. 派生與可及性規則

1. 每個畫面狀態 = f(Query state, 已排序事件 reducer)；不得由 log 文字推導（KF-013 相關的 `_StructuredLog` 停用）。
2. 徽章至少具備三種訊號之一以上（文字、圖示、邊框樣式）；顏色永遠不是唯一訊號（§55）。
3. 事件重播語意：duplicate → ignore；stale sequence → reject；missing sequence → recover/replay；恢復期間顯示 recovery indicator，不得閃爍假狀態。
4. 五態徽章文案固定在 `GUI_WIREFRAMES.md §0`；任何畫面不得自創第六態。
