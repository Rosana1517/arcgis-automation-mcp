# GUI Information Architecture

> SPEC v2.5 §7 順序第 3 步（… → User Journey → **Information Architecture** → …）
> Phase 0.5 deliverable（PART III）
>
> 硬規則來源：
> §8 GUI Workspace Model（Workspace / Docked Panel；三條路徑 Manual / Workflow / AI 並存）
> §9 GUI Phases（A 最小可操作 / B AI / C 進階）、§10 Minimal vs Advanced Map
> §6 GUI State Source of Truth、§54 Entitlement UX、§55 Accessibility Minimum
> PART II hard rule 11、hard rule 30
>
> 事實基礎：`deliverables/gstack/designer-gui-audit-2026-10-12.md`

---

## 1. 頂層模型：Workspace / Docked Panel（§8）

```text
Application Shell
│
├─ Top Bar（常駐，不可捲動）
│    Project ▾  |  Environment  |  Runtime ▾  |  License
│
├─ ─────────────────────────────────────────────────────────────────
│
├─ Left: Navigator          │  Center: Work Area        │  Right: Context
│   Tools / Workflows / Runs│  Parameter / Preview /    │  (docked, collapsible)
│                           │  Result Map               │  AI / Data profile /
│                           │                           │  Diagnosis
│
├─ ─────────────────────────────────────────────────────────────────
│
└─ Bottom Monitor（常駐）
     Validation  |  Progress  |  Logs  |  Results
```

對應 §8 原圖：

```text
┌───────────────────────────────────────────────────────────┐
│ Top: Project | Environment | Runtime | License           │
├───────────────┬─────────────────────────┬─────────────────┤
│ Tool /        │                         │ AI / Context /  │
│ Workflow      │       Map / Result      │ Diagnosis       │
│ Navigator     │                         │                 │
├───────────────┴─────────────────────────┴─────────────────┤
│ Execution Monitor | Validation | Logs | Results          │
└───────────────────────────────────────────────────────────┘
```

### 1.1 與現況的落差（稽核 §3.1）

| §8 區塊 | 現況 | 落差等級 |
|---|---|---|
| Top: Project / Environment / Runtime / License | `gui_layout.py:106-113` 只有硬編碼「系統就緒」LED，無專案、無授權 | Critical |
| Left: Tool / Workflow Navigator | 有，但是 17 張「任務卡」（`gui_presets.py:9-203`），不是 Tool Catalog；無 Runs | Major |
| Center: Map / Result | **完全沒有**。結果只用 `messagebox.showinfo`（`gui_handlers.py:241`） | Critical |
| Right: AI / Context / Diagnosis | **完全沒有** | Critical |
| Bottom: Execution Monitor / Validation / Logs / Results | 只有 Logs（`gui_layout_detail.py:237-263`） | Major |

**結論：現有 UI 不是 Workspace 模型，而是「單欄捲動表單 + 底部 log」。
IA 必須重建，不能增量調整。** 這正是 hard rule 30 要求先做 IA 再動手的原因。

---

## 2. 導覽模型

### 2.1 主要導覽軸

```text
┌─ 層級 1：路徑（§8 三條路徑，永遠並存）───────────────────────────┐
│   [ Manual ]   [ Workflow ]   [ AI ]                            │
│      ▲ 不是 tab 競爭關係，是三條平行入口                          │
└─────────────────────────────────────────────────────────────────┘
        │
        ├─ Manual    → Tool Catalog → Tool → Parameter Form
        ├─ Workflow  → Workflow Library → Workflow → Run View
        └─ AI        → Assistant → Suggestion → Draft（回到 Manual/Workflow 表單）

┌─ 層級 2：工作物件（Runs）──────────────────────────────────────┐
│   [ Runs ]  → Run History → 單一 Run → 重播參數/輸出/錯誤        │
└─────────────────────────────────────────────────────────────────┘
```

### 2.2 導覽規則

| 規則 | 說明 | 來源 |
|---|---|---|
| N1 三路徑並存 | AI 上線後不得把 Manual / Workflow 降級或收合 | §8 |
| N2 單一 Work Area | Center 同時只開一個工作物件；切換時未核准的 Draft 要提示保留或捨棄 | hard rule 11 |
| N3 Runs 永不阻塞 | Run History 是唯讀重播，與執行中 run 並行可讀 | §33 |
| N4 全域常駐 | Top bar 與 Bottom Monitor 在任何路徑下都顯示，不被 Center 覆蓋 | §8 |
| N5 Entitlement 標示在入口 | 不可達的功能在**導覽項目上**標示狀態，不是點進去才說 | §54 |
| N6 鍵盤可達 | 導覽項目可 Tab 到達、有可見 focus、邏輯 tab order | §55 |

---

## 3. 資訊層級（Information Hierarchy）

```text
L0  全域狀態（永遠可見）
    ├─ Project：名稱 / 路徑 / 是否有未儲存變更
    ├─ Environment：就緒 / 降級 / 不可用 + evidence level
    ├─ Runtime：ArcMap Desktop 32-bit / ArcMap BG 64-bit / ArcGIS Pro + 切換器
    └─ License：授權狀態 / entitlement 摘要

L1  工作物件（Center 的主體）
    ├─ Tool（Manual 路徑）
    ├─ Workflow（Workflow 路徑）
    └─ Run（任何路徑產生的執行）

L2  工作物件的狀態（五態徽章，見 GUI_USER_JOURNEYS.md §0）
    Suggestion → Draft → Approved → Executing → Result

L3  工作物件的細節
    ├─ 參數 / 輸入 DatasetRef / canonical units（§20）
    ├─ Plan digest / diff（批准前必讀）
    ├─ 驗證結果（Validation）
    └─ 輸出清單

L4  診斷（需要時才展開）
    ├─ Error Surface（§53 七項）
    ├─ Diagnostic ID / Export diagnostic
    └─ Technical details（摺疊）
```

### 3.1 層級之間的視覺權重原則

| 層級 | 權重 | 原則 |
|---|---|---|
| L0 | 最小、固定、低彩度 | 常駐但不搶注意力；異常時才提高權重（例如 Environment 變紅） |
| L1 | 最高 | Center 的主體，最大面積 |
| L2 | 中高、緊貼 L1 標題 | 狀態徽章永遠與工作物件標題同一行，**不可**藏在摺疊區 |
| L3 | 中 | 表單／清單，可捲動 |
| L4 | 低、預設摺疊 | 錯誤發生時才自動展開為 Error Surface |

---

## 4. 面板責任劃分（RACI 式的責任表）

| 面板 | §8 名稱 | 責任 | **不負責** | Phase |
|---|---|---|---|---|
| **Top Bar** | Project / Environment / Runtime / License | 顯示全域狀態；提供 Runtime 切換與授權資訊入口 | 不含任何執行動作；不做工具選擇 | A |
| **Left Navigator** | Tool / Workflow Navigator | 瀏覽 Tool Catalog、Workflow Library、Run History；標示 entitlement | 不含參數編輯 | A |
| **Center** | Map / Result | 參數表單、預覽與 plan diff、結果與最小地圖 | 不含全域狀態；不含診斷展開 | A |
| **Right Context** | AI / Context / Diagnosis | AI 建議（Phase B）、Data profile、Diagnosis | 不含執行按鈕；AI 建議不得直接執行 | B（AI 部分）/ A（Data profile、Diagnosis） |
| **Bottom Monitor** | Execution Monitor / Validation / Logs / Results | 執行進度、取消、驗證訊息、log、結果摘要 | 不含參數編輯；log 不得作為狀態來源 | A |

### 4.1 面板間的資料流（單向）

```text
        ┌──────────────────────────────────────────────┐
        │              Query Service（讀）               │
        └───────────────┬──────────────────────────────┘
                        │ Query DTO
                        ▼
   ┌───────────────────────────────────────────────────────┐
   │              ViewModel / Presenter（derived）           │
   │   · 由 Query state + ordered event reducer 推導         │
   │   · 不持久化、不作為執行事實（hard rule 11）             │
   └───────────────┬───────────────────────────────────────┘
                   │ ViewModel
                   ▼
        Top Bar / Navigator / Center / Context / Monitor
                   │ 使用者動作
                   ▼
        ┌──────────────────────────────────────────────┐
        │              Command Bus（寫）                 │
        └───────────────┬──────────────────────────────┘
                        │ Command → Orchestrator → Ack → Events
                        └──────────────▶ 回到 Query/Event 迴路
```

**禁止的旁路**（現況已存在的違規，見稽核 §4.2 / §4.3）：

```text
✗ GUI → composition_root.engine_router.detect_environment()   gui_handlers.py:23
✗ GUI → jobs_store.open_or_restore() / create_job()           gui_workflow.py:126,132
✗ GUI → WorkflowStore().list_all() / load() / delete()        gui_workflow_tabs.py:99,201
✗ GUI → 解析 run_flow log 文字推導進度                         gui_widgets.py:21-40
✗ GUI → import arcpy                                          （目前未發生，維持禁令）
```

---

## 5. Phase 對應（§9）

### Phase A — Minimum Operational GUI

```text
Application shell                 → S1
Project open/save                 → S2
Environment/runtime status        → S1 Top bar + S3
Basic Tool Explorer               → S4
Tool parameter form               → S5
Workflow run view                 → S10（唯讀執行既有 workflow）
Execution Monitor                 → S7
Progress / Cancel                 → S7
Structured errors                 → S12
Diagnostics                       → S12 + S9
Settings                          → S13
License status                    → S1 Top bar
Minimal Result Map Viewer         → S8
```

### Phase B — AI GUI

```text
AI Assistant                      → Right Context（S11）
Context inspector                 → Right Context
Tool recommendations              → S11（Suggestion 態）
Workflow Draft Preview            → S6
Plan Diff                         → S6
Approval                          → S6（ApproveAIPlanCommand）
Unsupported-capability UX         → S11 建議條目
Provider/model selector           → S11 + S13
Local Only state                  → S11 常駐
```

### Phase C — Advanced Product UX

```text
Advanced Interactive Map          → S8（§10 Phase C）
Workflow Builder / Editor         → S10
Workflow History / Diff           → S9
Scenario comparison               → 新畫面（本輪不設計）
Skills / Recipes                  → 新畫面（本輪不設計）
Diagnosis Assistant               → Right Context
Advanced result comparison        → S8
Advanced visualization            → S8
```

### 5.1 Phase 未上線功能的入口規則（§54）

Phase B / C 的功能在 Phase A 期間**不得隱藏**。規則：

| 情境 | entitlement 狀態 | 呈現 |
|---|---|---|
| 功能存在但目前版本未授權 | `UPGRADE_REQUIRED` | 顯示項目 + 「此功能需 XX 版本」+ 了解詳情 |
| 功能需要偵測不到的 runtime | `RUNTIME_UNAVAILABLE` | 顯示項目 + 「需要 XX runtime」+ 重新偵測 |
| 功能存在但此授權不允許寫入 | `READ_ONLY` | 顯示項目 + 可瀏覽不可編輯 + 「唯讀」標籤 |
| 授權失效/被撤銷 | `LICENSE_BLOCKED` | 顯示項目 + 「授權狀態異常」+ 重新驗證 |
| 暫時不適用（例如無專案） | `DISABLED` | 顯示項目 + 「請先開啟專案」 |
| 不適用於此客戶部署 | `HIDDEN` | **唯一**允許不顯示的狀態；需在 decision log 記錄理由 |

> ⚠️ 規格落差備註：SPEC §54 條列為 **6 種**狀態。本文件按 6 種 entitlement 狀態
> + 1 種基準態 `ENABLED` = 7 列處理（見 `GUI_STATE_MATRIX.md` §4）。
> 任務書稱「七種」，建議回饋主理人確認 SPEC 是否漏列。

---

## 6. 最小地圖的 IA 定位（§10 / §11 / §13 / §14）

地圖在 IA 裡**不是獨立畫面，是 Center 的一種呈現模式**。

```text
Center Work Area
├─ 模式 1：Parameter Form   （Draft / Approved 前）
├─ 模式 2：Preview + Diff   （Draft / Approved）
├─ 模式 3：Execution        （Executing — 顯示進度，不顯示地圖互動）
└─ 模式 4：Result Map       （Result — §10 Phase A 最小地圖）
```

**Phase A 最小地圖必須具備（§10）：**

```text
display result
basic input/result overlay
layer visibility
zoom-to-result
basic identify
basic viewport
```

**Phase A 明確不做（§10 Phase C）：**

```text
advanced styling
scenario comparison
rich selection
large-data rendering
advanced basemap options
before/after comparison
complex layer interaction
```

### 6.1 地圖資料鏈（§11）— GUI 只能站在最末端

```text
GIS Resource
→ Map Data Service          ← GUI 不得碰這一層以下
→ Display Transform
→ Display Representation    ← GUI 拿到的是這個（map_contracts.py:24-43）
→ Map Visualization Adapter
→ Renderer                  ← MapLibre GL JS 為首選候選，但必須可替換（§14）
```

GUI 拿到的永遠是 `MapViewState` 中的 `DisplayRepresentation`：
`kind`（geojson / vector_tile / raster_tile / sampled_features / summary）、
`uri`、`feature_count`、`byte_size`、`analysis_spatial_reference`、
`display_spatial_reference`、`transform`（§12 Analysis CRS 與 Display CRS 分離）。

---

## 7. 鍵盤與焦點順序（§55）

```text
Tab Order（每個畫面一致）：
  1. Top Bar（Project → Runtime → License）
  2. Left Navigator（Tools → Workflows → Runs → 目前選取項）
  3. Center（表單欄位由上到下 → 預覽 → 核准/執行）
  4. Right Context（若展開）
  5. Bottom Monitor（Progress → Cancel → Logs → Results 分頁）
  6. 對話框（modal，focus trap）
```

- 所有互動元素可 Tab 到達、有可見 focus ring。
- **狀態不以顏色單獨傳達**：每個狀態徽章皆為「圖示 + 文字 + 邊框」。
- 文字可縮放（不得寫死 px 字級；現況 `gui_theme.py` 寫死 9–16 級需調整）。
- 互動元素有 screen-reader label（Tk 需 `text` 或明確 label；Canvas 手繪元件必須補）。

> 現況違規：`real_flow_gui_main.py:155-189` 的 tab 與 `gui_widgets.py:103-136`
> 的任務卡都是 Canvas 手繪 + `<Button-1>` 座標命中，**完全無法鍵盤操作**。

---

## 8. 與其他 Phase 0.5 文件的對應

```text
本文件（IA）
  ├─ 面板責任      → GUI_SCREEN_INVENTORY.md（每個畫面歸屬哪個面板）
  ├─ 層級與權重    → GUI_WIREFRAMES.md（ASCII 線框的視覺層級）
  ├─ 面板 × 狀態   → GUI_STATE_MATRIX.md
  ├─ 單向資料流    → GUI_BACKEND_CONTRACTS.md（Query/Command 清單）
  ├─ Entitlement   → GUI_ERROR_UX.md（§54 呈現規格）
  └─ Phase 對應    → GUI_POC_VALIDATION_REPORT.md（14 步驗收）
```
