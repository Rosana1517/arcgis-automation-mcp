# GUI Wireframes

> SPEC v2.5 §7 順序第 5 步（Existing GUI Audit → Journey → IA → Screen Inventory → **Wireframe** → State Matrix → Backend Contracts → Vertical Slice POC）
> 上游依據：`GUI_SCREEN_INVENTORY.md`（S01–S14）、`GUI_USER_JOURNEYS.md`（五態 + M/W/A 三旅程）、`GUI_INFORMATION_ARCHITECTURE.md`（面板模型）
> 本文件只做 low-fidelity wireframe（hard rule 30）；最終視覺設計不在 Phase 0.5 範圍。
> 撰寫：2026-10-13 主理人（設計顧問兩度回報完成但檔案未落盤，降級親撰）。

## 0. Wireframe 公約

- 寬度基準 80 欄（mono font）；線框內標籤為英文 ASCII，陳述為中文。
- `(n)` = 鍵盤可聚焦元素，n 為 tab order；`[ ]` = 按鈕；`[......]` = 文字輸入；`[x]` = checkbox；`[... v]` = 下拉；`(*)`/`( )` = radio；`v` = 匯出；`*` = evidence dot；`>>` = 目前步驟。
- 五態徽章（非顏色單獨傳達，§55）：`(Suggestion)` 建議、`«Draft»` 草稿、`[Approved: <name>]` 已核准、`>Executing` 執行中、`+Result(succeeded)` / `!Result(failed)` / `xResult(cancelled)`。
- 每張線框下方標注：對應旅程步驟、Query/Command 綁定、畫面硬規則。
- 全局禁止：任何線框不得包含 `import arcpy`、解析 stdout/log 文字、直接讀 `jobs_store`/`WorkflowStore`/SQLite，或把 AI 建議與已執行操作在視覺上混同。

---

## W-01 — S01 Application Shell（主視窗外殼）

```text
┌──────────────────────────────────────────────────────────────────────────────┐
│ (1)Project[schools.mxd v] (2)Env[ready *] (3)Runtime[ArcMap 10.4 v] (4)License[OK] │
├──────────────────────┬──────────────────────────────────────────┬─────────────┤
│ NAVIGATOR            │ MAIN CONTENT                             │ CONTEXT          │
│                      │ routes: S04 Tools / S05 Params / S07     │                  │
│ (5)> Tools           │ Monitor / S08 Result / S10 History       │ > Diagnosis      │
│     Buffer           │                                          │   export pkg     │
│     Clip             │                                          │ > AI             │
│     ...              │                                          │  [UPGRADE..]     │
│ (6)> Workflows       │                                          │                  │
│     [UPGRADE..]      │                                          │                  │
│ (7)> Runs            │                                          │                  │
├──────────────────────┴──────────────────────────────────────────┴─────────────┤
│ MONITOR run-7f3a  state:[>Executing]  progress:STEP_BASED 2/5  elapsed 00:42       │
│         (8)[Cancel]  [details]  [export diagnostic]                                │
├──────────────────────────────────────────────────────────────────────────────┤
│ TABS  (9)[Validation]  [Logs]  [Results]                                           │
└──────────────────────────────────────────────────────────────────────────────┘
```

| 項目 | 內容 |
|---|---|
| 旅程步驟 | M1–M12 的容器；W、A 旅程共用同一外殼 |
| Query | `EnvironmentStatus`、`LicenseState`（Top bar 徽章唯一來源） |
| Command | `ChangeRuntimeCommand`、`CancelRunCommand` |
| 硬規則 | 全域狀態唯一持有者；各面板 state 由 Run Store / Query 派生，不得自存權威；Environment 失敗進 S09，License 無效顯示 entitlement 旗標（不得只灰掉） |

---

## W-02 — S02 Project 開啟 / 新建（modal）

```text
┌─ Open / New Project ─────────────────────────────────────────────┐
│ (1) Path [D:\projects\           ] [Browse..]                    │
│ (2) Project name [schools_basemap     ]                          │
│ Recent projects:                                                 │
│   (3) ( ) schools.mxd    D:\data    opened 2026-10-11            │
│   (3) ( ) parcels.aprx   E:\data    opened 2026-10-02            │
│ ───────────────────────────────────────────────────────────────  │
│ NOTE: .mxd/.aprx are MapDocumentRef / ArcGISProjectRef           │
│ (external resources), not the application project itself.        │
│ [Cancel]                        (4) [Open]  (4) [Create New]     │
└─────────────────────────────────────────────────────────────┘
```

| 項目 | 內容 |
|---|---|
| 旅程步驟 | M2 |
| Command | `OpenProjectCommand` / `SaveProjectCommand` |
| Query | `ProjectState` |
| 硬規則 | 路徑必須在 workspace 白名單內，否則帶 rejection_code 進 S09；`schema_version` 不符只能 read-only 開啟；此對話框不得列出或探測 ArcGIS 安裝內容 |

---

## W-03 — S03 Environment / Runtime 狀態面板

```text
┌─ Environment / Runtime ──────────────────────────────────────────────────────┐
│ (1)[Re-detect]  (2)[Export diagnostic]                                        │
│ Detected runtimes (evidence + TTL):                                           │
│  (*) ArcMap Desktop 10.4.1 (32-bit)            [SELECTED]                     │
│       python 2.7.14 - license ArcInfo - evidence: real_machine                │
│       extensions: 3D Analyst ok - Spatial Analyst ok - Network ok             │
│       capability TTL 24h (12h remaining)                                      │
│  ( ) ArcMap Background Geoprocessing (64-bit)  [Select]                       │
│       python 2.7.14 - evidence: real_machine                                  │
│  ( ) ArcGIS Pro 3.x                            [NOT INSTALLED]                │
│       evidence: static_probe - action: install or choose another runtime      │
│ Preflight before every run: runtime / arcpy / license / extension /           │
│   input accessibility / output writability / execution context                │
└──────────────────────────────────────────────────────────────────────────────┘
```

| 項目 | 內容 |
|---|---|
| 旅程步驟 | M3 |
| Query | `EnvironmentStatus`（probe class STATIC / CHEAP_DYNAMIC / EXPENSIVE_DYNAMIC / ON_DEMAND + TTL） |
| Command | `ChangeRuntimeCommand` |
| 硬規則 | 本面板只渲染 service 層快取的 probe 結果；GUI 不得自行 `import arcpy` 或呼叫 `detect_environment()`；TTL 到期的能力不得顯示為已驗證；探測失敗走 S09 + entitlement，不是隱藏 |

---

## W-04 — S04 Tool Explorer

```text
┌─ Tools ────────────────────────────────┬─ Tool metadata ─────────────────────┐
│ (1) [Search..........]  [Risk: all v] │ Buffer                    analysis    │
│ > Data Management                      │ risk_level: medium                   │
│ > Analysis                            │ destructive: no                       │
│   (*) Buffer           analysis 1.0   │ requires_confirmation: yes            │
│   ( ) Clip             analysis 1.0   │ idempotency: keyed                    │
│   ( ) ...                             │ compatible runtime: ArcMap, Pro       │
│ > Conversion                          │ entitlement: licensed                 │
│                                       │ (2) [Open parameter form]             │
│                                       │ NOTE: this screen never executes.     │
└───────────────────────────────────────┴──────────────────────────────────────┘
```

| 項目 | 內容 |
|---|---|
| 旅程步驟 | M4 |
| Query | `ToolCatalogView` |
| 硬規則 | 本畫面不得執行任何工具；只呈現 definitions / schema / version / risk / compatibility metadata； entitlement 不足顯示「為什麼」，不得隱藏工具 |

---

## W-05 — S05 Tool Parameter Form（Badge: «Draft»）

```text
┌─ Buffer - parameters                                      badge: «Draft» ─────┐
│ i This is a draft. No changes have been made to your map or data.             │
│ Input features                                                                │
│   (1) [D:\data\schools.shp        ] [Browse..]                                │
│   profile: 1,204 features - 0.4 MB - CRS WKID 4326 (sampled 100)              │
│ Output feature class                                                          │
│   (2) [D:\out\schools_buffer500m.shp      ]                                   │
│   i output path does not exist yet                                            │
│ Distance                                                                      │
│   (3) [500   ]  (4) [meter v]          canonical unit, MAP_DATA_CONTRACT      │
│ Dissolve type                                                                 │
│   (5) [ ] NONE   [ ] LIST   [ ] ALL                                           │
│ ───────────────────────────────────────────────────────────────────────────   │
│ validation: OK - all fields pass                                              │
│                                          [Cancel]        (6) [Preview]        │
└──────────────────────────────────────────────────────────────────────────────┘
```

| 項目 | 內容 |
|---|---|
| 旅程步驟 | M5、M6 |
| Query | `ToolCatalogView`、`DataProfile`（budgeted，選輸入後觸發） |
| 硬規則 | 送出只呼叫 preview，不直接執行；欄位驗證失敗停在 preview 前（`VALIDATION_FAILED` → S09）；輸出路徑已存在必須在 preview 階段停止，不得無提示覆寫；單位必須 canonical（`{"value":500,"unit":"meter"}`） |

---

## W-06 — S06 Preview / Approval（Draft → Approved 兩段）

```text
6a - preview shown, still Draft
┌─ Preview: what will happen                               badge: «Draft» ─────┐
│ Tool: Buffer (analysis 1.0)   runtime: ArcMap Desktop 10.4.1 (32-bit)        │
│ Arguments:                                                                   │
│   in_features  = D:\data\schools.shp                                         │
│   out_features = D:\out\schools_buffer500m.shp                               │
│   distance     = {"value": 500, "unit": "meter"}                             │
│   dissolve     = NONE                                                        │
│ plan digest: 9f2c4a..71b   diff: +1 output layer, input unchanged            │
│ Risk: creates a new output; does not modify the input dataset.               │
│ ! Not yet executed. No durable run exists until approval.                    │
│ Approver identity (1) [................]                                     │
│                                         [Cancel]     (2) [Approve & Run]     │
└─────────────────────────────────────────────────────────────────────────────┘
```

```text
6b - approved, parameters locked
┌─ Preview: what will happen                     badge: [Approved: analist01] ┐
│ Approved by analist01 at 2026-10-13T19:20:11Z   digest 9f2c4a..71b          │
│ Parameters are now read-only.                                               │
│ ExecuteToolCommand dispatched - monitoring moves to S07.                    │
│                                              (state advances to >Executing) │
└─────────────────────────────────────────────────────────────────────────────┘
```

| 項目 | 內容 |
|---|---|
| 旅程步驟 | M7、M8 |
| Command | `ExecuteToolCommand(mode=preview)` → `ApproveToolCommand` → `ExecuteToolCommand`（帶 `approved_by` + immutable `preview_digest`） |
| 硬規則 | preview 與 approval 不可由 AI 代為接管；digest/token/approved_by 任一不符一律拒絕，且拒絕訊息不得暴露內部堆疊；核准前 Run Store 無 run 記錄；「尚未執行」必須常駐可見 |

---

## W-07 — S07 Execution Monitor（Badge: >Executing）

```text
┌─ Run run-7f3a - Buffer                              badge: >Executing ──────┐
│ Progress (STEP_BASED)   [######----] 2/5 steps     elapsed 00:42             │
│   1 OK  validate inputs                              (0.3s)                  │
│   2 OK  acquire write lock                           (0.1s)                  │
│   3 >>  buffer features                          1,204/1,204                 │
│   4 ..  write output                                                         │
│   5 ..  emit result event                                                    │
│ Recent events (ordered, from Run Store):                                     │
│   seq 0041 RunStarted   {runtime: arcmap1041}                                │
│   seq 0042 Progress     {kind: STEP_BASED, completed: 2, total: 5}           │
│   seq 0043 Progress     {kind: ITEM_BASED, done: 1204, total: 1204}          │
│ i Progress is derived from ordered Run Store events only - never from        │
│   worker stdout or log text (hard rule 11).                                  │
│                                      (1) [Cancel]  [details]  [export diag]  │
└─────────────────────────────────────────────────────────────────────────────┘
```

| 項目 | 內容 |
|---|---|
| 旅程步驟 | M9、M10 |
| Query | `RunState`（唯一來源 = Run Store） |
| Command | `CancelRunCommand`、`RetryRunCommand`、`ResumeRunCommand` |
| 硬規則 | 進度種類必須如實呈現（DETERMINATE / INDETERMINATE / STEP_BASED / ITEM_BASED），禁止偽造百分比；取消後保留 partial output 狀態供使用者決定，不得假裝成功；worker 不得每 feature 發事件；事件型別以 `APPLICATION_EVENT_SCHEMA.md` 為準（KF-014） |

---

## W-08 — S08 Result / Minimal Map Viewer（Badge: +Result）

```text
┌─ Result - Buffer                          badge: +Result(succeeded) ────────┐
│ Outputs                                                                      │
│   D:\out\schools_buffer500m.shp   1,204 features - 0.6 MB   [Reveal]         │
│ Diagnostic ID: diag-20261013-7f3a                                            │
│ +-- Map (Phase A minimal viewer) -----------------------------------------+  │
│ | layers (1)[input v] overlay (2)[x] result   (3)[fit to result]          |  │
│ |   .... schools points (input, grey)                                      | │
│ |   ==== buffer 500 m   (result, orange hatch)                            |  │
│ |   CRS display: EPSG:4326   scale 1:20,000                                | │
│ |   (4)[zoom in] (5)[zoom out] (6)[pan] (7)[identify]                      | │
│ | budget: 1,204 features / 0.6 MB - within direct-GeoJSON limit            | │
│ +-------------------------------------------------------------------------+  │
│ (8) [Open in Run History]        (9) [Run another tool]                      │
└─────────────────────────────────────────────────────────────────────────────┘
```

| 項目 | 內容 |
|---|---|
| 旅程步驟 | M11 |
| Query | `RunState`、`MapViewState` |
| 硬規則 | Renderer 不得直接讀 `.shp` / FileGDB / ArcPy layer；Analysis CRS 永不為顯示改寫；預算超限（>10k features 或 >10 MB）走 simplify → sample → tile → warn → fallback，不得讓 GUI freeze |

---

## W-09 — S09 Structured Error 對話框

```text
┌─ ! Buffer failed ───────────────────────────────────────────────────────────┐
│ What happened                                                                │
│   The Buffer run failed after 00:12. No output was written.                  │
│ Probable cause                                                               │
│   OUTPUT_EXISTS - the output path already exists.                            │
│ Recommended action                                                           │
│   Choose a new output path, or request an overwrite-policy approval.         │
│   One-click overwrite is intentionally not offered.                          │
│ Retry availability                                                           │
│   Safe retry: yes, after changing the output path.                           │
│ Diagnostic ID: diag-20261013-7f3a                       (1) [Export diag]    │
│ > Technical details (collapsed by default)                                   │
│     normalized_error: OUTPUT_EXISTS                                          │
│     raw_error: arcpy.ExecuteError 000426 ...                                 │
│                                             [Close]          (2) [Retry]     │
└─────────────────────────────────────────────────────────────────────────────┘
```

| 項目 | 內容 |
|---|---|
| 旅程步驟 | 全旅程錯誤分支（M3/M6/M7/M9、W7、A5） |
| Query | diagnostic query（normalized error + cause evidence + safe retry + Diagnostic ID） |
| 硬規則 | 七項欄位固定（§53）；technical details 預設折疊；raw ArcPy error 不得單獨作為第一眼內容；匯出診斷套用資料分類 redaction（SAFE/SENSITIVE/SECRET/DO_NOT_EXPORT），不帶出 secret |

---

## W-10 — S10 Run History

```text
┌─ Runs ──────────────────────────────────────────────────────────────────────┐
│ (1) [status: all v] [tool: all v] [from.... to....] [Refresh]               │
│ status   tool      runtime        started              dur    diagnostic    │
│ + ok     Buffer    ArcMap 10.4    2026-10-13 19:31     00:42  diag-..7f3a   │
│ ! fail   Buffer    ArcMap 10.4    2026-10-13 18:58     00:12  diag-..91ac   │
│ x cancel Workflow  ArcMap 10.4    2026-10-13 17:02     01:05  diag-..4410   │
│ ── selected run detail ──────────────────────────────────────────────────── │
│ ordered event stream (replayable):                                          │
│   0001 RunAccepted - 0002 RunStarted - 0043 Result - 0044 RunFinished       │
│ artifacts: [schools_buffer500m.shp] [diagnostics-7f3a.zip]                  │
│ replay rules: duplicate event -> ignore - stale sequence -> reject -        │
│               missing sequence -> recover/replay from Run Store             │
└─────────────────────────────────────────────────────────────────────────────┘
```

| 項目 | 內容 |
|---|---|
| 旅程步驟 | M12 |
| Query | `RunState`（Run Store 讀取） |
| 硬規則 | 事件重播規則duplicate→ignore、stale sequence→reject、missing→recover/replay；Run Store corruption 只能 read-only recovery，不得假裝 resume 成功；歷史必須能重現參數、輸出、錯誤與 Diagnostic ID |

---

## W-11 — S11 Settings / License（簡版）

```text
┌─ Settings / License ────────────────────────────────────────────────────────┐
│ License: perpetual   feature entitlement: full   key_id 0x91F3               │
│   rotation: next due 2027-04-01   status: valid (signature OK)               │
│ i Perpetual license != compatible with every future environment.             │
│   Currently supported on this machine: ArcMap Desktop 10.4.1.                │
│ Data handling                                                                │
│   classification: SAFE   diagnostic export policy:                           │
│   (1) [x] redact absolute paths   (2) [ ] include raw error details          │
│ (3) [Verify signature]                        (4) [Export diagnostic]        │
└─────────────────────────────────────────────────────────────────────────────┘
```

| 項目 | 內容 |
|---|---|
| Query | `LicenseState` |
| 硬規則 | 永久授權 ≠ 永久相容所有未來環境，必須標示目前支援範圍；簽章失敗/key 撤銷顯示明確 `LICENSE_BLOCKED` 與處理方式，不得靜默降級 |

---

## W-12 — S12 / S13 / S14 的 stub 處理（不畫完整 UI，hard rule 30）

```text
┌─ Workflow Builder (S12) ────────────────────────────────────┐
│ badge: [UPGRADE_REQUIRED]                                    │
│ Scheduled for Phase C. The v1 workflow_editor.html is a      │
│ legacy artifact and is not the target UI.                    │
│ Reason: needs compiler->ExecutionPlan contract and resume    │
│ integrity first.                                             │
└──────────────────────────────────────────────────────────────┘

┌─ Diagnostic panel (S13) ────────────────────────────────────┐
│ Entry point only: (1) [Export diagnostic package]            │
│ Full observability is Phase C.                               │
└──────────────────────────────────────────────────────────────┘

┌─ AI Assistant (S14) ────────────────────────────────────────┐
│ badge: [UPGRADE_REQUIRED]                                    │
│ Phase B. Requires Provider Capability Profile and untrusted  │
│ context guardrail before any UI is designed.                 │
│ When shipped: suggestions carry a "Suggestion" badge and     │
│ never an execute button.                                     │
└──────────────────────────────────────────────────────────────┘
```

| 畫面 | 為什麼現在不畫 |
|---|---|
| S12 Workflow Builder | Phase C；缺 compiler→ExecutionPlan、resume integrity 契約 |
| S13 Diagnostic / Log | 只做「匯出診斷包」入口；完整可觀測性 Phase C |
| S14 AI Assistant | Phase B；必須先有 Provider Capability Profile 與 Untrusted Context 防護 |

---

## 全域禁止事項（每張線框都適用）

1. 任何畫面不得直接 `import arcpy` 或持有 ArcPy object。
2. 任何畫面不得解析 stdout / log 文字當狀態（停用 `gui_widgets.py:21-40 _StructuredLog`）。
3. 任何畫面不得直接讀 `jobs_store` / `WorkflowStore` / SQLite / Run Store 檔案。
4. 任何畫面不得讓 AI 建議與已核准/已執行的操作視覺上無法區分（Suggestion 徽章 + 無執行按鈕）。
5. 任何畫面不得只以「灰掉」表達不可用（entitlement 必須帶原因與可行動作）。
6. 任何畫面不得在核准前建立 durable run 記錄。

## 追溯表

| Wireframe | 畫面 | 旅程步驟 | 主要 Query / Command | 狀態 |
|---|---|---|---|---|
| W-01 | S01 Application Shell | M1–M12 容器 | `EnvironmentStatus` / `LicenseState` / `ChangeRuntimeCommand` | 切片要實作 |
| W-02 | S02 Project 開啟/新建 | M2 | `OpenProjectCommand` / `ProjectState` | 切片要實作 |
| W-03 | S03 Environment / Runtime | M3 | `EnvironmentStatus` / `ChangeRuntimeCommand` | 切片要實作 |
| W-04 | S04 Tool Explorer | M4 | `ToolCatalogView` | 切片要實作（Buffer only） |
| W-05 | S05 Parameter Form | M5、M6 | `DataProfile` → `ExecuteToolCommand(mode=preview)` | 切片要實作 |
| W-06 | S06 Preview / Approval | M7、M8 | `ApproveToolCommand` / `ExecuteToolCommand` | 切片要實作 |
| W-07 | S07 Execution Monitor | M9、M10 | `RunState` / `CancelRunCommand` | 切片要實作 |
| W-08 | S08 Result / Minimal Map | M11 | `RunState` / `MapViewState` | 切片要實作 |
| W-09 | S09 Structured Error | 錯誤分支 | diagnostic query | 切片要實作 |
| W-10 | S10 Run History | M12 | `RunState` | 切片要實作 |
| W-11 | S11 Settings / License | — | `LicenseState` | 簡版 |
| W-12 | S12 / S13 / S14 | — | — | stub / 入口 only |
