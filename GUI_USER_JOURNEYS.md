# GUI User Journeys

> SPEC v2.5 §7 順序第 2 步（Existing GUI Audit → **User Journey** → IA → …）
> Phase 0.5 deliverable（PART III）
>
> 硬規則來源：
> §8（三條路徑 Manual / Workflow / AI 必須並存，AI 不取代傳統 Tool/Workflow UI）
> §9 Phase A/B、§53 GUI Error UX、§54 Entitlement UX、§55 Accessibility、§56 Vertical Slice POC
> PART II hard rule 11（GUI state is derived, not authoritative）
> PART II hard rule 30（GUI design proceeds from journey/IA/contracts before production UI expansion）
>
> 本文件的事實基礎來自 `deliverables/gstack/designer-gui-audit-2026-10-12.md`。

---

## 0. 五態模型（所有旅程共用，硬性）

任何會改變 GIS 資料的東西，在畫面上**只能**處於下列五種狀態之一。
狀態必須以**文字標籤 + 圖示**呈現，不得只靠顏色傳達（§55 non-color-only）；
狀態推進**只能**由明確的使用者動作或後端事件觸發。

```text
┌────────────┬─────────────────────────────┬───────────────────────────┬─────────────────────────────┐
│ 狀態        │ 意義                          │ 誰產生                      │ 畫面義務                       │
├────────────┼─────────────────────────────┼───────────────────────────┼─────────────────────────────┤
│ Suggestion │ 「建議可以這樣做」，尚未成型為   │ AI Assistant（§9 Phase B）、│ 必須顯示「建議」徽章；           │
│            │ 可執行請求                     │ Tool Catalog 推薦           │ 不得出現 執行 / 提交 按鈕        │
│            │                               │                            │                               │
│ Draft      │ 已成型的執行請求，含完整參數與   │ 使用者填表，或 AI 建議轉成    │ 顯示 plan digest 與 diff；      │
│            │ plan digest，尚未被核准         │                            │ 顯示「尚未對地圖做任何變更」；    │
│            │                               │                            │ 唯一出口＝ Approve / Reject     │
│            │                               │                            │                               │
│ Approved   │ 已被具名使用者核准，preview_   │ ApproveToolCommand /       │ 顯示 核准者 + 時間 + digest      │
│            │ token 與 request_digest 已綁定  │ ApproveAIPlanCommand       │ 前 8 碼；參數區轉唯讀           │
│            │                               │                            │                               │
│ Executing  │ 正在執行，進度由 ordered events │ ExecuteToolCommand 之後的   │ 顯示真實進度種類（非假百分比）   │
│            │ 衍生（§5.3）                    │ Run Store 狀態              │ + Cancel + 已耗時              │
│            │                               │                            │                               │
│ Result     │ 終態：Succeeded / Partial /    │ Run Store 終態（§33）       │ 輸出清單 + Diagnostic ID +      │
│            │ Failed / Cancelled             │                            │ 最小地圖（§10 Phase A）         │
└────────────┴─────────────────────────────┴───────────────────────────┴─────────────────────────────┘
```

### 0.1 狀態推進圖

```text
  Suggestion ──(使用者「採用此建議」)──▶ Draft
      │                                   │
      │                    (使用者「核准」) │
      │                                   ▼
      └────(捨棄)──▶ 終止              Approved
                                          │
                            (ExecuteToolCommand ack)
                                          ▼
                                      Executing
                                          │
                   ┌──────────────────────┼──────────────────────┐
                   ▼                      ▼                      ▼
            Result(Succeeded)      Result(Partial)         Result(Failed)
                   ▲                                              │
                   │                                              │
                   └──────── Executing ──(CancelRunCommand)──▶ Result(Cancelled)
```

### 0.2 四條硬規則

1. **`Suggestion` 與 `Draft` 永遠不能直接跳到 `Executing`。**
   中間必須經過 `Approved`（由具名使用者的 approve command 產生）。
2. **`Draft` 不寫入任何 durable truth。**
   Run Store 在 `Approved` 之前不產生 run 記錄（hard rule 11）。
3. **`Executing` 的進度只能由 ordered events 衍生**（§5.3）。
   不得由 log 文字推導。既有 `gui_widgets.py:21-40 _StructuredLog` 必須停用。
4. **狀態徽章至少有三種訊號之一以上**：文字、圖示、邊框樣式。顏色永遠不是唯一訊號。

### 0.3 現況落差（為什麼這份文件必要）

既有「自然語言」分頁流程（稽核 §8.3）是：

```text
選任務卡 → 填需求描述 → ▶ 開始執行 → run_flow        real_flow_gui_main.py:191-199
```

**沒有 Suggestion / Draft / Approved 任何一態，直接進 Executing。**
同時 `gui_handlers.py:95-100` 呼叫 `run_flow` 未傳 `approval_callback`
→ `real_flow_core.py:282-288` 每一步都被擋「未取得人工批准」
→ 真實執行必定回 PARTIAL。

也就是現況同時犯了兩個相反方向的錯：**沒有核准門**，又**沒有執行能力**。
重構時缺的不是後端能力（`ApplicationService.preview_tool/commit_tool` 已具備
preview_token + request_digest 三重比對，`application_service.py:70-106`），
缺的是呈現這五態的 UI。

---

## 1. Journey M — Manual
### 選工具 → 參數 → 預覽 → 核准 → 執行 → 看結果

**適用**：GIS 從業人員知道自己要做什麼（例：「幫 schools 圖層做 500 公尺緩衝區」）。
**對應**：§8 Manual 路徑、§9 Phase A、§56 POC 第 4–13 步。
**畫面**：S1 Shell → S2 Project → S4 Tool Explorer → S5 Parameter Form →
S6 Preview/Approval → S7 Execution Monitor → S8 Result → S9 Run History。

| # | 步驟 | 畫面 | 使用者動作 | 系統回應 | 狀態 | Query / Command |
|---|---|---|---|---|---|---|
| M1 | 啟動 | S1 Shell | 雙擊 bat | 殼層出現；Top bar 顯示 Project=未開啟、Environment=偵測中、Runtime=未知、License=讀取中 | — | `EnvironmentStatus`、`LicenseState` |
| M2 | 開/建專案 | S2 Project | 選既有 `.mxd/.aprx`，或「建立新專案」 | 載入 ProjectState；Top bar 更新專案名與路徑 | — | `OpenProjectCommand` / `SaveProjectCommand` |
| M3 | 環境確認 | S1 Top bar | （自動） | 顯示 Runtime（ArcMap Desktop 32-bit / ArcMap BG 64-bit / ArcGIS Pro）+ evidence level + TTL | — | `EnvironmentStatus` |
| M4 | 選工具 | S4 Tool Explorer | 左側導覽選 `Buffer` | 中央開 S5；右側顯示 tool metadata（風險、前置條件、entitlement） | — | `ToolCatalogView` |
| M5 | 選輸入 | S5 Form | 選 DatasetRef（圖層或檔案） | 觸發 budgeted DataProfile（§37）；顯示要素數估計與取樣標示 | `Draft`(未完成) | `DataProfile` |
| M6 | 填參數 | S5 Form | 輸入 distance=500，單位=meter（canonical unit，§20） | 即時欄位驗證；「預覽」由 disabled 轉 enabled | `Draft` | 本地驗證，不送 command |
| M7 | 預覽 | S6 Preview | 按「預覽」 | 顯示 plan digest、diff、受影響範圍、輸出路徑佔用檢查。**明確標示「尚未執行」** | `Draft` | `ExecuteToolCommand(mode=preview)` |
| M8 | 核准 | S6 Approval | 按「核准並執行」，輸入批准者識別 | 記錄 approved_by + 時間 + digest 前 8 碼；參數區轉唯讀 | `Approved` | `ApproveToolCommand` |
| M9 | 執行 | S7 Monitor | （自動） | 依 ordered events 顯示真實進度（階段 / 已完成要素 / 已耗時）；Cancel 可用 | `Executing` | `ExecuteToolCommand` |
| M10 | 中止（可選） | S7 Monitor | 按「取消」 | Cancelling → cleanup 狀態 → partial output 處理（§30） | `Executing`→`Result` | `CancelRunCommand` |
| M11 | 看結果 | S8 Result | — | 輸出清單 + 最小地圖 overlay（§10 Phase A）+ Diagnostic ID | `Result` | `RunState`、`MapViewState` |
| M12 | 重開歷史 | S9 Run History | 選一筆過往 run | 重現該次參數、輸出、錯誤與 Diagnostic ID | `Result`（重播） | `RunState`（Run Store） |

### M 旅程失敗分支

| 分支 | 觸發 | 畫面行為 |
|---|---|---|
| M3 環境不可用 | `EnvironmentStatus.status != ready` | Shell 進 `RUNTIME_UNAVAILABLE`（§54）：**不隱藏工具**，顯示「此工具需要 XX，目前偵測不到」+ 已偵測清單 + 「重新偵測」+「匯出診斷」。禁止進 M4。 |
| M5 資料過大 | feature_count / byte_size 超 §13 budget | 顯示降級策略（simplify / sample / tile）與警告；仍可繼續但必須告知（§13）。 |
| M6 驗證失敗 | 欄位格式或單位錯 | 欄位高亮 + `VALIDATION_FAILED` 錯誤面（§53 七項），不送 command。 |
| M7 輸出已存在 | preview 回 `OUTPUT_EXISTS` | 顯示既有路徑＋大小＋修改時間；覆寫需獨立 policy/approval，**不提供一鍵覆寫**。 |
| M7 preflight 被拒 | entitlement 不足 | 轉 `UPGRADE_REQUIRED` 或 `LICENSE_BLOCKED`（§54），不是 generic disabled。 |
| M9 鎖衝突 | `LOCK_*` | Monitor 顯示 lock 類型、建議關閉的程式、safe retry 是否可用。 |
| M9 超時 | `WORKER_TIMEOUT` | 顯示「已取消 / 清理中」，**不得假稱成功**；說明已產生 partial output 的處理方式（§30）。 |

---

## 2. Journey W — Workflow
### 建/載工作流 → 驗證/編譯 → 預覽 → 核准 → 執行 → 監控

**適用**：重複性作業、需要多步驟編排與稽核紀錄的客戶流程。
**對應**：§8 Workflow 路徑、§34 Workflow Definition / Compiler / ExecutionPlan、
§35 Workflow Resume Integrity、§9 Phase A「Workflow run view」。
**畫面**：S1 → S2 → S4（Workflows 分頁）→ S10 Workflow Run View → S6 → S7 → S8。

| # | 步驟 | 畫面 | 使用者動作 | 系統回應 | 狀態 | Query / Command |
|---|---|---|---|---|---|---|
| W1 | 載入工作流 | S4 Navigator / Workflows | 從 Workflow Library 選一條（builtin 或自訂） | 顯示節點 DAG、節點數、版本、上次執行結果 | — | `WorkflowLibraryView` |
| W2 | 建新（可選） | S10 Builder（§9 Phase C） | 編輯節點與邊 | 即時 DAG 驗證（無環、型別吻合）。Phase A/B 此入口為 `UPGRADE_REQUIRED` 或 `READ_ONLY` | — | `SaveWorkflowCommand` |
| W3 | 綁定專案與輸入 | S10 Run View | 指定 `.mxd/.aprx` 與各節點輸入 | 逐節點 preflight；列出會被寫入的輸出 | `Draft` | `ProjectState`、`DataProfile` |
| W4 | 編譯 | S10 Run View | 按「驗證/編譯」 | WorkflowDraft → ExecutionPlan（hard rule 8）；顯示 plan digest、步驟數、預估寫入數 | `Draft` | `CompileWorkflowCommand` |
| W5 | 預覽 | S6 Preview | 檢視 plan diff（新增/修改/刪除的圖層與輸出） | 標示「尚未執行」；列出不可逆步驟 | `Draft` | `ExecuteWorkflowCommand(mode=preview)` |
| W6 | 核准 | S6 Approval | 按「核准並執行」+ 批准者識別 | 綁定 plan digest；鎖定參數 | `Approved` | `ApproveWorkflowPlanCommand` |
| W7 | 執行 | S7 Monitor | （自動） | 依節點進度 events 顯示 `節點 i/N` + 每節點真實進度 | `Executing` | `ExecuteWorkflowCommand` |
| W8 | 中止 / 續跑 | S7 Monitor | 取消 /（中斷後）續跑 | Cancel 走 §30；Resume 走 §35 resume integrity 檢查 | `Executing` / `Result` | `CancelRunCommand` / `ResumeRunCommand` |
| W9 | 看結果 | S8 Result | — | 逐節點成功/失敗 + 輸出 + Diagnostic ID | `Result` | `RunState` |

### W 旅程失敗分支

- **W2 DAG 有環** → 在圖上標出環路節點，不清空表單。
- **W4 編譯失敗** → 逐節點列出錯誤與缺參數位置。
- **W7 某節點失敗** → 依 §35 判斷可續跑與否；畫面必須區分「可續跑」與「需重跑」，
  **不得一律給「重試」**。

---

## 3. Journey A — AI
### 描述需求 → 看建議 → 轉草稿 → 看 plan diff → 核准 → 執行

**適用**：不確定該用哪個工具、或想讓 AI 先給方案的使用者。
**對應**：§9 Phase B（AI Assistant / Context inspector / Tool recommendations /
Workflow Draft Preview / Plan Diff / Approval / Unsupported-capability UX /
Provider-model selector / Local Only state）、§41 Portable Agent Feature Baseline。
**畫面**：S1 → S2 → S4 → S11 AI Assistant（右側 Context 面板）→ S5 → S6 → S7 → S8。

| # | 步驟 | 畫面 | 使用者動作 | 系統回應 | 狀態 | Query / Command |
|---|---|---|---|---|---|---|
| A1 | 切到 AI | S11 AI Assistant | 開啟右側 AI 面板 | 顯示 ProviderState（本地/雲端、模型、Local Only 標示） | — | `ProviderState` |
| A2 | 描述需求 | S11 | 輸入白話需求（可附 GIS context） | 送出**不具寫入意圖**的建議請求 | `Suggestion` | `SuggestToolPlanCommand`（唯讀） |
| A3 | 看建議 | S11 | 檢視建議工具/步驟 | 每條建議顯示 **「建議」徽章**、信心度、來源（工具目錄 / AI）、不支援能力說明 | `Suggestion` | suggestion payload + `ToolCatalogView` |
| A4 | 轉草稿 | S5 / S10 | 按「採用此建議」 | 建議轉成完整參數表單；**徽章從「建議」換成「草稿」**；使用者可改任何參數 | `Draft` | — |
| A5 | 看 plan diff | S6 Preview | 按「預覽」 | 顯示 AI plan diff：會新增/修改/刪除什麼；標示「尚未執行」 | `Draft` | `ExecuteToolCommand(mode=preview)` |
| A6 | 核准 | S6 Approval | 按「核准並執行」+ 批准者識別 | 綁定 digest；畫面明確寫「核准後才會真正修改你的地圖」 | `Approved` | `ApproveAIPlanCommand` |
| A7 | 執行 | S7 Monitor | （自動） | 同 M9 | `Executing` | `ExecuteToolCommand` |
| A8 | 看結果 | S8 Result | — | 同 M11，外加「AI plan vs 實際執行」差異紀錄 | `Result` | `RunState` |

### A 旅程的五條硬約束（不得讓 AI 建議看起來像已執行）

1. **`Suggestion` 區塊禁止出現「執行」「提交」「套用並執行」按鈕。**
   唯一可用動詞是「採用此建議（轉為草稿）」。
2. **`Suggestion` → `Draft` 時必須換掉徽章文字**（建議 → 草稿），
   並在參數表單上方常駐一行「這是草稿，尚未對你的地圖做任何變更」。
3. **不支援的能力**（§9 Unsupported-capability UX）必須在建議條目上標示
   「此能力目前不支援」，且**不得**讓它進入 `Draft`。
4. **`Local Only` 狀態常駐顯示**（§41），讓使用者知道需求描述有沒有出境（§39、§62）。
5. **AI 沒有直接執行路徑**（hard rule 6）。執行一律是
   `ApproveAIPlanCommand` 之後的 `ExecuteToolCommand`。

### A 旅程失敗分支

- **A2 無 provider**（Local Only 且無本地模型）→ 面板顯示 `RUNTIME_UNAVAILABLE`
  + 「可改用 Manual 旅程」的引導，**不得靜默禁用**。
- **A3 信心度低** → 標示「低信心」並建議改用 Manual 旅程。
- **A5 diff 為空** → 顯示「此建議不會產生任何變更」，禁用核准按鈕並說明原因。

---

## 4. 三條旅程的共同契約

1. **並存義務（§8）**：三條路徑在導覽列同時存在。
   AI 上線後**不得**把 Manual / Workflow 收進次級選單或標為「舊版」。
2. **入口可達性（§54）**：任一功能不可達時必須顯示「為什麼」與「怎麼辦」，
   不是灰掉、也不是隱藏。
3. **狀態可回看**：任一 run 都能從 S9 Run History 重開，
   重現參數、輸出、錯誤與 Diagnostic ID（§56 第 14 步）。
4. **錯誤一致性**：三條旅程共用同一個 Error Surface（S12），七項欄位一致（§53）。
5. **進度一致性**：三條旅程共用同一個 Execution Monitor（S7），進度語意一致（§29）。
6. **可及性一致性**：三條旅程的所有互動元件可鍵盤到達、有可見 focus、
   狀態非顏色單獨傳達（§55）。

---

## 5. Vertical Slice 範圍（Phase 1 第一個切片 = Buffer）

本切片**只實作 Journey M 的 Buffer 子路徑**：

```text
M1 → M2 → M3 → M4(Buffer) → M5 → M6 → M7 → M8 → M9 → M10 → M11 → M12
```

**明確不在切片範圍**（hard rule 30：不要設計成最終產品 UI）：
Journey W 全條、Journey A 全條、S10 Workflow Builder、進階互動地圖（§10 Phase C）、
Scenario / Skills / Diagnosis Assistant。

這些入口在切片中以 **entitlement 狀態標示**（`UPGRADE_REQUIRED`），
**不是隱藏**（§54）。理由：隱藏會讓使用者以為功能不存在，
而 entitlement UX 的核心是讓「為什麼不能用」可被理解。
