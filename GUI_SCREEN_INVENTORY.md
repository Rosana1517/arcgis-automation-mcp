# GUI Screen Inventory

每個畫面的目的、契約來源、狀態與錯誤情境。本清單由 `GUI_USER_JOURNEYS.md` 的旅程步驟與 `GUI_INFORMATION_ARCHITECTURE.md` 的面板模型推導，不是自由發想。

> SPEC §7 順序：Existing GUI Audit → Journey → IA → **Screen Inventory** → Wireframe → State Matrix → Backend Contracts → Vertical Slice POC。

## 畫面清單總覽

| ID | 畫面 | 對應旅程步驟 | Phase | 切片要實作？ |
|---|---|---|---|---|
| S01 | Application Shell（主視窗外殼） | 全部旅程的容器 | A | ✅ 是 |
| S02 | Project 開啟/新建對話框 | M1 | A | ✅ 是 |
| S03 | Environment / Runtime 狀態面板 | M2 | A | ✅ 是 |
| S04 | Tool Explorer（工具瀏覽） | M4 | A | ✅ 是（Buffer only） |
| S05 | Tool Parameter Form（參數表單） | M5、M6 | A | ✅ 是 |
| S06 | Preview / Approval（預覽與核准） | M7 | A | ✅ 是 |
| S07 | Execution Monitor（執行監控） | M8、M9、M10 | A | ✅ 是 |
| S08 | Result / Minimal Map Viewer（結果與最小地圖） | M11 | A | ✅ 是 |
| S09 | Structured Error 對話框 | 全旅程錯誤分支 | A | ✅ 是 |
| S10 | Run History（執行歷史） | M12 | A | ✅ 是 |
| S11 | Settings / License（簡版） | — | A | △ 簡版 |
| S12 | Workflow Builder / Editor | 全部旅程 | C | ❌ 否 |
| S13 | Diagnostic / Log 面板 | — | A | △ 簡版（只做診斷包匯出） |
| S14 | AI Assistant / Context Inspector | A1–A12 | B | ❌ 否 |

---

## S01 — Application Shell

| 項目 | 內容 |
|---|---|
| 目的 | 承載所有面板、維持三條路徑並存（§8：Manual / Workflow / AI 不能互相取代） |
| 版面 | Workspace / Docked Panel：Top bar（Project｜Environment｜Runtime｜License）+ 左 Navigator + 中 Map/Result + 右 AI/Context/Diagnosis + 底部 Monitor/Validation/Logs/Results |
| 主要元件 | TopBar、NavTree、主內容區（可切換 S04/S05/S07/S08/S10）、StatusBar |
| 主要 Query | `EnvironmentStatus`、`LicenseState` |
| 進入條件 | 應用啟動 |
| 狀態 | 唯一全域狀態持有者；各面板 state 由派生而來 |
| 錯誤情境 | Environment 探測失敗 → S09；License 無效 → TopBar entitlement 旗標 |

---

## S02 — Project 開啟 / 新建

| 項目 | 內容 |
|---|---|
| 目的 | 建立或載入本產品自己的 `ApplicationProject`（不是 `.mxd`/`.aprx`；那只是 `MapDocumentRef`/`ArcGISProjectRef` 外部資源） |
| 主要元件 | 路徑輸入、專案名稱、既有專案列表、`Create` / `Open` |
| 主要 Command | `OpenProjectCommand`、`SaveProjectCommand` |
| 主要 Query | `ProjectState` |
| 前置條件 | 目標路徑必須在 workspace 白名單內（見 `APPLICATION_COMMAND_SCHEMA.md` 安全規則） |
| 不可變條件 | `schema_version` 不符 → 只允許 read-only 開啟（見 `PROJECT_SCHEMA.md`） |
| 錯誤情境 | 路徑不存在 / 不在 workspace 內 → S09（帶 rejection_code） |

---

## S03 — Environment / Runtime 狀態

| 項目 | 內容 |
|---|---|
| 目的 | 顯示本機 ArcGIS runtime 集合與能力；使用者可切換 runtime |
| 顯示內容 | runtime 清單（ArcMap Desktop 32-bit / ArcMap Background GP 64-bit / ArcGIS Pro / 未來 runtime）、每個 runtime 的 capability（value / evidence / source / timestamp / TTL / confidence）、授權與 extension 狀態 |
| 主要 Query | `EnvironmentStatus` |
| 主要 Command | `ChangeRuntimeCommand` |
| 狀態語意 | 能力探測分 probe class（STATIC / CHEAP_DYNAMIC / EXPENSIVE_DYNAMIC / ON_DEMAND）；**TTL 到期的能力不得顯示為已驗證** |
| 每次執行前 preflight | runtime / ArcPy / license / extension / input accessibility / output writability / execution context |
| 錯誤情境 | runtime 無效、license 過期、extension 缺失 → 以 entitlement `RUNTIME_UNAVAILABLE` / `LICENSE_BLOCKED` 呈現，不是灰掉就算 |

---

## S04 — Tool Explorer

| 項目 | 內容 |
|---|---|
| 目的 | 瀏覽、搜尋 Tool Catalog；讓使用者選一個工具 |
| 顯示內容 | 工具清單，每項含 name / tool_id / risk_level / destructive / requires_confirmation / idempotency / 相容 runtime |
| 主要 Query | `ToolCatalogView` |
| 硬規則 | 本畫面**不得執行任何工具**（Tool Catalog 只負責 definitions/schemas/versions/metadata/risk/compatibility metadata） |
| 錯誤情境 | 無執行，故無執行失敗 |

---

## S05 — Tool Parameter Form

| 項目 | 內容 |
|---|---|
| 目的 | 填工具參數，送出前先本地驗證 |
| 主要元件 | 由 `input_schema` 生成的表單、單位選擇（`{"value":500,"unit":"meter"}`）、CRS 欄位（wkid / wkt / name，Analysis CRS 與 Display CRS 分離）、輸出路徑欄位 |
| 主要 Query | `ToolCatalogView`、`DataProfile`（勾選輸入後） |
| 行為 | 送出 → 只呼叫 preview，不直接執行；輸出已存在時必須在 preview 階段停止，不得無提示覆寫 |
| 錯誤情境 | schema 驗證失敗、既有輸出、路徑穿越、輸入不可讀 → 全部停在 preview 前，錯誤走 S09 |

---

## S06 — Preview / Approval

| 項目 | 內容 |
|---|---|
| 目的 | 讓人類看懂「將發生什麼」，並明確核准才能執行 |
| 顯示內容 | tool、arguments 摘要、diff_summary、preview 圖、執行風險（destructive / requires_confirmation / idempotency / timeout_policy / retry_policy）、核准者識別 |
| 主要 Command | `ExecuteToolCommand`（帶 `approved_by` + immutable `preview_digest`） |
| 硬規則 | preview 與 approval 不可由 AI 代為接管；approval 的 approved_by / digest / preview_token 必須與 preview 完全一致才能 commit |
| 風險呈現 | 不可逆或高風險操作必須在此畫面具體說明後果，不做「下一步」直接放行 |
| 錯誤情境 | digest 不符、token 不符、批准者為空 → 一律拒絕；拒絕訊息不得暴露內部堆疊 |

---

## S07 — Execution Monitor

| 項目 | 內容 |
|---|---|
| 目的 | 執行中的即時進度、日誌、取消控制 |
| 主要元件 | 進度條（progress semantics：DETERMINATE / INDETERMINATE / STEP_BASED / ITEM_BASED）、步驟列表、日誌區、`Cancel` 按鈕、逾時指示 |
| 主要 Query | `RunState`（單一來源 = Run Store） |
| 主要 Command | `CancelRunCommand`、`RetryRunCommand`、`ResumeRunCommand` |
| 硬規則 | 進度只從有序版本化 Application Event（`event_id / aggregate_id / run_id / sequence / schema_version / timestamp`）派生；**禁止解析 stdout/log** |
| 節流 | worker 不得每 feature 發一個事件；GUI 預設 5–10 次/秒（實際值由 POC benchmark 修訂） |
| 狀態語意 | `Executing` 期間不得顯示任何看起來像成功的東西；取消後必須保留 partial output 狀態供使用者決定 |
| 錯誤情境 | 逾時、worker crash、partial output → S09；不得假裝成功 |

---

## S08 — Result / Minimal Map Viewer

| 項目 | 內容 |
|---|---|
| 目的 | 顯示輸出結果；Phase A 只做最小可用地圖 |
| 能力邊界 | 只做：display result、input/result overlay、layer visibility、zoom-to-result、basic identify、basic viewport。**不做**進階樣式、情境比較、大資料渲染、複雜圖層互動 |
| 資料鏈 | GIS Resource → Map Data Service → Display Transform → Display Representation → Map Visualization Adapter → Renderer |
| 硬規則 | Renderer 不得直接讀 `.shp` / FileGDB / ArcPy layer；Analysis CRS 永不為顯示而改寫 |
| 預算 | 直接 GeoJSON ≤ 10,000 features 或 10 MB；超限 → simplify → sample → tile → warn → fallback；不得讓 GUI freeze |
| 錯誤情境 | 資料量超限 fallback、CRS 無法轉換 → 明確告知降級，不靜默顯示壞圖 |

---

## S09 — Structured Error 對話框

| 項目 | 內容 |
|---|---|
| 目的 | 把內部錯誤轉成使用者可行動的訊息 |
| 必顯示 | What happened / Probable cause / Recommended action / Retry availability / Diagnostic ID / Technical details / Export diagnostic |
| 硬規則 | 不只顯示 raw ArcPy error；Technical details 預設可折疊，不得在第一次對話就嚇退使用者 |
| 錯誤分類 | 依 normalized error code（例：`OUTPUT_EXISTS`、`ARCPY_EXECUTION_ERROR`、`WORKER_UNICODE_TRANSPORT_ENCODE_ERROR`、`VALIDATION_FAILED`）對應 cause/action 表 |
| 隱私 | 匯出診斷包時套用資料分類（SAFE / SENSITIVE / SECRET / DO_NOT_EXPORT），path/identifier 需 redact；不帶出 secret |

---

## S10 — Run History

| 項目 | 內容 |
|---|---|
| 目的 | 重看過去 run 與其結果 |
| 主要 Query | `RunState`（由 Run Store 讀） |
| 顯示內容 | run 清單（status / tool / runtime / created_at / duration）、單一 run 的有序事件串、相關 artifacts |
| 硬規則 | 事件重播時：duplicate event → ignore、stale sequence → reject、missing sequence → recover/replay |
| 錯誤情境 | Run Store corruption → read-only recovery，**不得假裝 resume 成功** |

---

## S11 — Settings / License（簡版）

| 項目 | 內容 |
|---|---|
| 目的 | 顯示授權狀態與基本設定，不做完整 Settings UI |
| 主要 Query | `LicenseState` |
| 顯示內容 | license 型態（perpetual）、feature entitlement、key_id、key rotation 狀態 |
| 硬規則 | 永久授權 ≠ 永久相容所有未來環境；須標示目前支援範圍 |
| 錯誤情境 | license 簽章驗證失敗 / key 撤銷 → 明確 `LICENSE_BLOCKED` 與處理方式 |

---

## S12 / S13 / S14（非切片）

| 畫面 | 為什麼現在不做 |
|---|---|
| S12 Workflow Builder | 屬 Phase C；現有 `workflow_editor.html` 是 v1 產物，不得直接當最終 UI |
| S13 Diagnostic / Log | 只做「匯出診斷包」入口，完整可觀測性 Phase C |
| S14 AI Assistant | Phase B；必須先有 Provider Capability Profile 與 Untrusted Context 防護 |

## 畫面之間的禁止事項（硬規則）

1. 任何畫面不得直接 `import arcpy`。
2. 任何畫面不得直接讀 `jobs_store` / `WorkflowStore` / 任何持久層。
3. 任何畫面不得解析 stdout / log 文字當狀態。
4. 任何畫面不得讓 AI 建議與已核准/已執行的操作視覺上無法區分。
5. 任何畫面不得只以「灰掉」表達不可用（entitlement 七態必須區分）。
