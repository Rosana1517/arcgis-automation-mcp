# Existing GUI Audit — Portable AI GIS Automation Tool

> SPEC v2.5 §7 的第一步：`Existing GUI Audit → User Journey → IA → Screen Inventory →
> Wireframe → State Matrix → UI/Backend Contracts → Vertical Slice POC → Review →
> Incremental Implementation`。本文件是第一步，後續 8 份 Phase 0.5 文件以此為基礎。
>
> 稽核日期：2026-10-12　｜　方法：**唯讀程式碼**（grep + 逐檔閱讀），未執行任何程式
> 範圍：專案根目錄 Tk GUI、Flask web UI、CLI；未修改任何 `.py` / `.html`
> 依據：SPEC v2.5 PART I（§5–§14、§53–§56）、PART II hard rules 11 / 30

---

## 0. 摘要：7 個問題的答案

| # | 問題 | 結論（一行） |
|---|---|---|
| 1 | 實際入口 | `啟動 ArcGIS 自動化操控.bat` → `dist\*.exe`，否則 `python -m real_flow_gui` → Tk `SmokeTestGUI` |
| 2 | 幾套 UI | **3 套並存**：Tk（唯一產品入口）、Flask（開發用工作流編輯器）、CLI（有 `--approve`，GUI 沒有） |
| 3 | 畫面結構 | 單一 Tk 視窗 + 3 個手繪 tab + 底部 action bar；**無 Workspace/Docked Panel、無地圖面板、無 Run History** |
| 4 | 直接讀 ArcPy / worker internals / 解析 log | **沒有 import arcpy（好消息）**；但 **GUI 進度完全靠解析 log 文字**，且 GUI 直接呼叫 `detect_environment()` / `jobs_store` / `WorkflowStore` |
| 5 | Threading / freeze | 有 worker thread + queue/poll（Tk 安全）；**無 Cancel、無 timeout**；診斷包壓 ZIP 在主執行緒 |
| 6 | 錯誤處理 | 有結構化 error 物件但 **GUI 只把它 join 成純文字塞進 messagebox**；**無 §53 七項中的 6 項** |
| 7 | 大資料卡死風險 | **沒有任何 Map Data Service 消費端**；`read_state` 全量 dict 直接倒進 Tk Text，無截斷無上限 |

**整體判定：現有 GUI 是「一次性冒煙測試介面」，不是商業產品 GUI。**
它與 SPEC v2.5 §8/§9/§53/§54/§55 的落差是**結構性**的，不是樣式問題。
但現有程式碼已有兩個可復用的正確資產：`ApplicationService.preview_tool/commit_tool`
（preview token + digest 的批准邊界）與 `errors.py` 的 SEV1–SEV4 + `user_hint`。
重構應該**接上**這兩個資產，而不是重寫。

---

## 1. Entry point — 使用者啟動時到底跑什麼

### 1.1 啟動鏈（讀碼證據）

```text
啟動 ArcGIS 自動化操控.bat:4-11    建立 %LOCALAPPDATA%\ArcGISAutomation\xy-staging
                                   並 export ARCGIS_XY_STAGING_DIR
啟動 ArcGIS 自動化操控.bat:12-13    PY = C:\Program Files\Python39\python.exe（不存在則 python）
啟動 ArcGIS 自動化操控.bat:15-19    if dist\arcgis_automation_smoke_test_gui.exe 存在
                                     → start "" <exe>
                                   else
                                     → "%PY%" -m real_flow_gui
real_flow_gui.py:21                 sys.path.insert(0, <root>/src)
real_flow_gui.py:28-31              root = tk.Tk(); SmokeTestGUI(root); root.mainloop()
real_flow_gui.py:11                 打包：build_exe.ps1 --windowed（雙擊不出 console）
```

`快速開始.md:9` 對使用者的說法一致：「雙擊 **啟動 ArcGIS 自動化操控.bat**」。

### 1.2 發現

- **A1（Minor）** `.bat:18` 用 `python -m real_flow_gui`：`-m` 會以模組方式執行，若 `real_flow_gui.py`
  未來被拆成 package 會壞；且 fallback 路徑完全沒有錯誤回報（視窗沒出現時使用者只看到黑窗閃一下）。
  `快速開始.md:15-16` 已補一行 troubleshooting，但 bat 本身無 pause/錯誤碼。
- **A2（Major）** 視窗標題 `real_flow_gui_main.py:44` 是「ArcGIS 自動化助手」，
  但 exe 名稱叫 `arcgis_automation_smoke_test_gui.exe`，`.spec` 亦同名
  （`arcgis_automation_smoke_test_gui.spec`）。**「smoke test」字樣會出現在客戶的
  Windows 工作管理員 / 安裝目錄 / 捷徑**，與「單次買斷商業產品」定位衝突。
- **A3（Minor）** `real_flow_gui_main.py:280` 版本標籤寫死 `v1.0`（`gui_layout_detail.py:279-281`），
  無版本來源、無授權狀態顯示（§8 Top bar 要求 License）。
- **A4（Major）** `gui_layout.py:106-113` header 的「系統就緒」LED 是 **硬編碼常亮**，
  不做任何環境偵測。使用者在沒裝 ArcGIS 的機器上打開，看到的仍是「系統就緒」。
  這直接違反 §8 Top bar 的 `Environment | Runtime` 責任與 §54 的 `RUNTIME_UNAVAILABLE`。

---

## 2. 三套 UI 並存 — 關係與重複

### 2.1 清點

| UI | 入口 | 檔數 | 定位（檔案自述） | 是否在啟動鏈 |
|---|---|---|---|---|
| **Tk GUI** | `real_flow_gui.py` | 14 支 `gui*.py` + `real_flow_gui_main.py` | 產品介面（.bat 啟動） | ✅ 是 |
| **Flask web UI** | `workflow_server.py` | 1 py + `workflow_editor.html`（33KB） | 「工作流 API 伺服器…供工作流編輯器的後端」`workflow_server.py:2` | ❌ 否，需手動 `python workflow_server.py`，聽 `localhost:5555` |
| **CLI** | `real_flow_cli.py` | 1 py | 「給熟悉命令列的人用」`real_flow_cli.py:4` | ❌ 否 |

Tk GUI 檔清單（14 支）：`real_flow_gui.py`、`real_flow_gui_main.py`、`gui_layout.py`、
`gui_layout_detail.py`、`gui_widgets.py`、`gui_widgets_util.py`、`gui_handlers.py`、
`gui_theme.py`、`gui_draw.py`、`gui_workflow.py`、`gui_workflow_form.py`、
`gui_workflow_form_params.py`、`gui_workflow_logic.py`、`gui_workflow_models.py`、
`gui_workflow_tabs.py`（15 支含入口）。

### 2.2 重複功能（具體）

- **D1（Major）工作流建置重複兩套**
  - Tk「新增工作流」tab：`gui_workflow_form.py` / `gui_workflow_form_params.py` / `gui_workflow_logic.py`
    經 `gui_workflow.py:22-23` 掛上；持久化走 `WorkflowStore`（`gui_workflow_tabs.py:99-103, 201`）。
  - Flask editor：`workflow_editor.html` + `/api/workflow/save|load|delete|validate|run`
    （`workflow_server.py:86-118, 225-287`）；持久化**也**走 `WorkflowStore`（`workflow_server.py:45`）。
  - → 兩套 UI、一個 store。任何 schema 變動要改兩邊；且兩邊的 DAG 驗證、參數表單是各自實作的。
- **D2（Critical）人工批准只在 CLI 有，GUI 完全沒有**
  - CLI：`real_flow_cli.py:70` `--approve`；`real_flow_cli.py:85-98` `approval_callback`
    逐一顯示預覽→ 輸入 `APPROVE` → 輸入批准者 → 回傳 `HumanApproval(...)`。
  - Tk：`gui_handlers.py:95-100` 呼叫 `run_flow(...)` **未傳 `approval_callback`**。
  - `real_flow_core.py:282-288`：`approval = approval_callback(preview) if ... else None` →
    `None` → `log("[阻擋] 未取得人工批准；本步驟未提交。")` + `_record(ToolValidationError(...))`
    + `any_step_failed = True`。
  - **結論：Tk「自然語言」分頁的真實執行路徑，每一步都會被 approval gate 擋下，
    結果必定是 PARTIAL。** 這是 hard rule「AI 建議/預覽不可視為已執行」被反向實作成了
    「永遠無法執行」。離線示範（`gui_handlers.py:133-138` 把 `build_mcp_tools` 換成 Mock）
    因為 `application_service is None`（`real_flow_core.py:217`）走 else 分支才會成功——
    也解釋了 `快速開始.md:109` 那條「先跑範例按鈕失敗」的已知問題描述其實不完整。
- **D3（Minor）** Flask server 有 token 保護（`workflow_server.py:52-61`）但預設關閉，
  且 `workflow_server.py:36-42` 記錄了 2026-09-20 一次 `static_folder="."` 造成 `.env` /
  `licensing.py` 可被 GET 的資安事故。屬 security 範圍，已轉 `gstack-security-officer`。
- **D4（Minor）文件與實作漂移**：`快速開始.md:24,34` 稱「告訴 AI」/「工作流」分頁，
  實際 tab 是 `real_flow_gui_main.py:152` 的 `自然語言 / 手冊工作流 / 新增工作流`。

---

## 3. Tk GUI 實際畫面結構（元件樹）

```text
Tk()  "ArcGIS 自動化助手"  1020x820  minsize 900x700      real_flow_gui_main.py:44-47
│
├─ Header  (pack fill=x, height=62)                       gui_layout.py:94-116
│   ├─ 左：標題「ArcGIS 自動化助手」(16 bold) + 副標(9)
│   └─ 右：Canvas LED(綠, 硬編碼) + Label「系統就緒」      ← A4
├─ Rule (1px 分隔線)                                       gui_layout.py:115-116
│
├─ Tab bar (Canvas 手繪 Neumorphism 圓角, height=36)      real_flow_gui_main.py:142-189
│   └─ 3 tab：自然語言(task) / 手冊工作流(handbook) / 新增工作流(custom)
│       命中測試 = Canvas 矩形座標比對 <Button-1>          ← 無鍵盤 focus (§55)
│
├─ Scroll Canvas (+ vScrollbar + hScrollbar)               gui_layout.py:53-91
│   └─ container Frame
│        ├── [tab=task]
│        │    ├─ 01 選擇工作模式                           gui_layout_detail.py:58-84
│        │    │    ├─ mode_banner（離線示範/正式執行提示）
│        │    │    └─ _TaskCard × 17（3 欄 grid）           gui_presets.py:9-203
│        │    │         └─ Canvas 手繪卡：LED/標題/說明/「選擇 →」按鈕
│        │    ├─ 02 選擇 AI 人格（2 radio）                gui_layout_detail.py:32-55
│        │    ├─ 03 輸入區（_rebuild_input_area 會整塊 destroy 重建）
│        │    │    ├─ 專案地圖檔案 [Entry + 瀏覽…] + hint  gui_layout_detail.py:105-110
│        │    │    ├─ 參考圖面影像（條件顯示）             gui_layout_detail.py:112-126
│        │    │    ├─ 資料來源檔案（＋新增 / －移除 / 清除）gui_widgets.py:202-237
│        │    │    ├─ 輸出資料夾                           gui_layout_detail.py:134-139
│        │    │    └─ 「03 告訴 AI 你想完成什麼」ScrolledText(h=5)  gui_layout_detail.py:144-158
│        │    └─ 04 執行狀態 ScrolledText(h=10, state=disabled)  gui_layout_detail.py:237-263
│        │
│        ├── [tab=handbook]                                gui_workflow_tabs.py:19-91
│        │    ├─ 說明橫幅
│        │    ├─ 執行模式 radio：真實 ArcGIS / 離線示範     gui_workflow_tabs.py:39-44
│        │    ├─ ArcGIS 專案 [Entry + 瀏覽…]
│        │    ├─ 類別篩選 radio ×8（AI 規劃/資料匯入/地理處理/編輯/
│        │    │                     圖層顯示/版面輸出/工具節點/專家驗證）
│        │    └─ WorkflowCard grid（3 欄）
│        │    （共用同一個 04 執行狀態 log frame）
│        │
│        └── [tab=custom]  自訂工作流表單                   gui_workflow_form.py
│
├─ Status bar（深色, height=32, pack bottom）              gui_layout_detail.py:266-281
│    └─ LED + StringVar 狀態文字 + 右側 "v1.0"（寫死）
└─ Action bar（pack bottom）                               gui_layout.py:119-124
     ├─ 進度列：step_label + Canvas 進度條(300x16) + step_counter  gui_layout_detail.py:182-198
     └─ 按鈕列：▸ 開始執行 / ⚓ 先跑範例 / 診斷包 / 清除     gui_layout_detail.py:201-234
```

### 3.1 與 SPEC §8 Workspace Model 的落差

| §8 要求 | 現況 |
|---|---|
| Top: Project \| Environment \| Runtime \| License | ❌ 只有硬編碼「系統就緒」，無 Project / License |
| Left: Tool / Workflow Navigator | ⚠️ 有，但是「17 張任務卡」不是工具目錄；無 Tool Catalog 來源（`ToolCatalogView` 不存在） |
| Center: Map / Result | ❌ 完全沒有。結果只用 `messagebox.showinfo` |
| Right: AI / Context / Diagnosis | ❌ 沒有 |
| Bottom: Execution Monitor \| Validation \| Logs \| Results | ⚠️ 只有 Logs（ScrolledText）。無 Validation 面板、無 Result 面板 |

### 3.2 對話框分層

全部是 Tk 原生 modal，無自訂 Error Surface：
- `messagebox.showwarning("請先完成設定", error)` — `real_flow_gui_main.py:194`（輸入驗證）
- `messagebox.showwarning("請先選工作流", ...)` — `gui_workflow_tabs.py:154`
- `messagebox.showwarning("專案路徑格式不對"/"找不到專案檔")` — `gui_workflow_tabs.py:163, 167`
- `messagebox.showerror("找不到工作流", ...)` — `gui_workflow_tabs.py:178`
- `messagebox.showinfo(msg["title"], body)` — `gui_handlers.py:228`（demo）/`:241`（一般結果）
- `messagebox.showinfo("診斷包已產生", path)` — `real_flow_gui_main.py:257`

---

## 4. hard rule 11 違規點（GUI 狀態必須 derived，不得讀 ArcPy / worker internals / 解析 log）

### 4.1 ✅ 未違反的部分

- grep `import arcpy|from arcpy|arcpy\.` 在 `gui*.py` / `real_flow_gui*.py` / `workflow_server.py`
  **零匹配**。hard rule 1「GUI never imports ArcPy」目前成立。
- ArcPy 只出現在 `arcmap_mcp_server/*` 與 `src/arcgis_automation/legacy_bridge_worker.py` 等
  worker 側，隔離方向正確。

### 4.2 ❌ 違規 — GUI 解析 log 文字作為狀態（§6 明確禁止「解析 stdout/log 作為狀態」）

| 位置 | 違規內容 |
|---|---|
| **`gui_widgets.py:21-40`** | `class _StructuredLog`：docstring 直寫「把 run_flow 的純文字 log **解析**成結構化事件」。`__call__` 逐行對 `STEP_MARKERS` 做 substring 比對 → 發 `step_change`；`stripped.startswith("[失敗]")` → 發 `error_line`；否則 `line`。**整個進度條與步驟標籤的狀態來源就是這個解析器。** |
| **`src/arcgis_automation/gui_presets.py:257-272`** | `STEP_MARKERS = ["授權驗證","環境偵測","LLM 分析需求","建立 job","read_state","plan_operations","-- 步驟 "]`。註解：「⚠️ 這裡不能放 run_flow **不會輸出**的 marker…那一格永遠不會亮，進度會從 plan_operations 直接跳到執行步驟」—— GUI 狀態機與後端 log 文案雙向鎖死。 |
| **`real_flow_core.py:187-189`** | **後端反過來遷就解析器**：「開頭要有 "授權驗證" 這四個字，GUI 才認得出這是第 0 步（見 gui_presets.STEP_MARKERS）」。後端 log 文案成為隱性 API。 |
| **`real_flow_core.py:299,304,309,314,319,324`** | 錯誤以純文字 `[步驟 N 失敗，跳過（…）]：{exc}` 進 log；GUI 只能靠 `"[失敗]"` 前綴染成 error tag（`gui_widgets.py:35-36`）。中文斷句/前綴一改就全部失效。 |
| `real_flow_gui_main.py:74-80` | `StructuredLogger(_StructuredLog(...))` 注入 `run_flow(log=...)`；`poll_log_queue` 消費解析後的事件。 |

### 4.3 ❌ 違規 — GUI 直接呼叫 worker / 服務 internals（非經 Command Bus / Query Service）

| 位置 | 直接碰到的後端內部 |
|---|---|
| **`gui_handlers.py:20-27`** | `from arcgis_automation import composition_root` → `composition_root.engine_router.detect_environment()`，為了決定 demo 專案副檔名 `.mxd`/`.aprx`。GUI 直接呼叫環境偵測器。 |
| **`gui_workflow.py:124-134`** | `run_workflow_real_bg`：`detect_environment()` → `jobs_store.open_or_restore()` → `build_mcp_tools()` → `store.create_job()` → `execute_workflow(...)` → `store.record_agent_audit(job_id, audit)`。**整條執行編排在 GUI 背景執行緒裡手做**，等於 GUI 兼任 Orchestrator。 |
| **`gui_workflow.py:179,187-193`** | `node_result.get("result", {}).get("preview_only")`、`.get("preview", {}).get("change_token")` — GUI 直接讀 executor 回傳的內部 dict 判定狀態與取 token。 |
| **`gui_workflow_tabs.py:99-103, 201`** | `WorkflowStore().list_all()` / `WorkflowStore().load()` / `WorkflowStore().delete()` — GUI 直接讀寫持久層，無 Query/Command 邊界。 |
| `gui_workflow.py:80-93` | 背景執行緒 `from unittest import mock` 建 Mock MCP/LLM 塞進 `execute_workflow` — 測試 scaffolding 出現在產品程式碼執行路徑。 |
| `workflow_server.py:138-162, 239-263` | 同理：`_build_application_service` 在 Flask request 內 `detect_environment()` + `create_job()`。 |

### 4.4 無版本化事件（§5.3）

`gui_widgets.py:31-40` 產生的事件只有 `(event_type, value)` 二元組，
**沒有** `event_id / aggregate_id / run_id / sequence / schema_version / timestamp`。
因此 §5.3 的「duplicate event → ignore / stale sequence → reject / missing sequence →
recover-replay」三條規則**全部無法實作**。目前也沒有 Run Store 消費端
（GUI reopen run history = 不存在）。

---

## 5. Threading / freeze / 進度回報

### 5.1 ✅ 做對的部分

- worker thread：`real_flow_gui_main.py:228-232` `threading.Thread(target=background_fn, ..., daemon=True)`；
  `gui_workflow.py:163-164` 同理。
- Tk 安全：主執行緒 queue + poll。
  - `gui_handlers.py:146-169` `poll_log_queue`，`root.after(100, ...)` 自我排程。
  - `gui_workflow.py:168-228` `_poll_wf_queue`，`after(80, ...)`。
  - `gui_workflow.py:76-79` 註解明確寫「絕不從此執行緒直接碰 Tk 元件（tkinter 非執行緒安全）…原本直接跨執行緒改 widget 是 undefined behavior」——這是 2026-09-28 修好的正確模式。
- 執行中 disable 按鈕：`gui_handlers.py:205-215` `_set_running`（run/demo/clear 三個）。

### 5.2 ❌ 缺口

- **F1（Critical）無 Cancel。** grep `取消|cancel|Cancel` 在 `gui*.py` / `real_flow_*.py` /
  `workflow_server.py` 唯一匹配是 `real_flow_cli.py:92`（CLI 的「其他內容取消」）。
  §9 Phase A 要求 `Progress / Cancel`；§56 POC 第 10 步就是 Cancel。**完全沒有。**
  worker thread 是 daemon 且無 shared cancel flag，長時間 GP 只能等或砍 process。
- **F2（Critical）無 timeout / 無 supervisor。** `gui_handlers.py:95-100` 的 `run_flow`
  沒有任何時間上限；對比 `arcmap_mcp_server/runner.py:220-227` 在 worker 側有
  `TimeoutExpired` + `process.kill()`——**超時保護只在 worker 層，GUI 層沒有**。
- **F3（Major）「診斷包」按鈕在執行中未被 disable。**
  `_set_running` 只 disable `_btn_run/_btn_demo/_btn_clear`（`gui_handlers.py:207-211`），
  但「診斷包」按鈕（`gui_layout_detail.py:224`）保持可按；
  `real_flow_gui_main.py:255-257` `_create_diagnostics` 在**主執行緒**呼叫
  `collect_diagnostics()`（掃環境 + 壓 ZIP）→ 執行中按下會 freeze 整視窗。
- **F4（Major）主執行緒磁碟 I/O。** `gui_workflow_tabs.py:99` `_load_workflow_cards`
  每次（含每次類別篩選 radio 切換，`gui_workflow_tabs.py:82`）都 `WorkflowStore().list_all()`。
- **F5（Major）進度粒度只有 0–7 的步驟 index。**
  `gui_handlers.py:185-195` `_set_step` 用 `index / _total_steps`（`_total_steps = len(STEP_MARKERS) = 7`，
  `real_flow_gui_main.py:73`）。沒有百分比、沒有要素數、沒有 byte 數、沒有預估剩餘時間。
  §29 Progress Semantics 的「真實進度」無法表達。
- **F6（Minor）`gui_handlers.py:169` / `gui_workflow.py:228` 的 `after()` 遞迴沒有停止條件**——
  視窗關閉後仍會排程；關閉視窗時沒有 cancel 掉 pending `after`。

---

## 6. 錯誤處理（§53）

### 6.1 現有資產（可復用，不要重寫）

- `src/arcgis_automation/errors.py`：每個錯誤有 `message_key`（= class name）、
  `severity`（SEV1–SEV4）、`user_hint`。例：`LicensingError._user_hint`
  （`errors.py:87-89`）「請向開發者申請授權碼並放在與 exe 同目錄…」。
- `real_flow_core.py:46-51` `_record` 收集 `{step, severity, error_type, message, hint}`。
- `real_flow_core.py:54-71` `_error_summary` 按 SEV 升冪輸出「🔴/🟠/🟡/🔵 [步驟 N] type / 說明 / 建議」。

### 6.2 呈現落差

`gui_handlers.py:218-241` `_show_result`：**把 `_error_summary(errors)` 當成字串 append 到
messagebox body**。也就是說後端有結構、GUI 有結構，但邊界上被 flatten 成純文字。

| §53 要求七項 | 現況 | 證據 |
|---|---|---|
| What happened | ⚠️ 部分（`RESULT_MESSAGES[outcome]["body"]`，`gui_presets.py:285-298`） | `gui_handlers.py:233-234` |
| Probable cause | ❌ 無專欄；只在純文字摘要裡混著 `message` | `real_flow_core.py:67` |
| Recommended action | ⚠️ 有資料（`user_hint`）但塞在同一段純文字，無獨立欄位 | `real_flow_core.py:68-69` |
| Retry availability | ❌ 完全沒有 | — |
| **Diagnostic ID** | ❌ **沒有**。`collect_diagnostics`（`arcmap_mcp_server/diagnostics.py:44-66`）只回傳 ZIP 路徑，不產生 ID；錯誤對話框也不顯示任何 ID | `real_flow_gui_main.py:255-257` |
| Technical details | ❌ 無摺疊區；`messagebox.showinfo` 內全量平鋪 | `gui_handlers.py:239-241` |
| Export diagnostic | ⚠️ 只有一個獨立「診斷包」按鈕，錯誤對話框內沒有 | `gui_layout_detail.py:224` |

### 6.3 其他錯誤路徑

- 輸入驗證錯誤：`gui_handlers.py:32-63` `validate_inputs` 回傳單行中文；
  `real_flow_gui_main.py:193-195` 用 `showwarning("請先完成設定", error)`。
  無欄位高亮、無嚴重性、無 diagnostic ID。
- 未預期例外：`gui_handlers.py:101-102` `log_queue.put(("error_line", f"[未預期的錯誤] {exc!r}"))`
  → 只進 log，無 traceback 收斂、無 ID、無 Export。
- 工作流錯誤：`gui_workflow.py:218-220` `[ERROR] {str(exc)}` 進 log，無結構。
- **good**：三種 outcome 的文案已人類可讀（`gui_presets.py:285-298`），
  且 demo 有專屬訊息避免誤導（`gui_handlers.py:226-232`，2026-09-28 走查修的）。

---

## 7. 大型資料載入 / Map Performance Budget（§13）

### 7.1 §13 的 budget 有常數、無執行點

`src/arcgis_automation/map_contracts.py` 已定義：

```text
map_contracts.py:8    DIRECT_GEOJSON_MAX_FEATURES = 10_000
map_contracts.py:9    DIRECT_GEOJSON_MAX_BYTES    = 10 * 1024 * 1024
map_contracts.py:46-54 select_representation_strategy()
                        → direct_geojson / simplify_or_sample / tile_or_summary
map_contracts.py:24-43 DisplayRepresentation（kind/uri/feature_count/byte_size/
                        analysis_sr/display_sr/transform）
```

grep `maplibre|MapLibre|geojson|Map Data Service` 只匹配到 `map_contracts.py`、
`tests/test_map_contracts.py` 與幾份 md。**沒有任何 GUI、renderer 或 service 消費它。**
§11 的 `GIS Resource → Map Data Service → Display Transform → Display Representation →
Map Visualization Adapter → Renderer` 鏈路目前只有頭尾兩個常數檔。

### 7.2 freeze 風險點

| 風險 | 位置 | 說明 |
|---|---|---|
| **R1** | `real_flow_core.py:247` | `log(str(mcp_tools.read_state(job_id)))` — 整個圖層狀態 dict 一次倒進 log → 經 `_StructuredLog` 進 Tk ScrolledText。圖層多時會在主執行緒做大量 `Text.insert`（`gui_handlers.py:198-203`）。 |
| **R2** | `real_flow_core.py:239, 258` | `log(f"spec: {spec}")`、`log(f"規劃出 {len(operations)} 個步驟：{operations}")` — 全量 LLM 輸出傾倒。 |
| **R3** | `gui_layout_detail.py:251-256` | log `ScrolledText` 無行數上限、無截斷、無 ring buffer；長時間執行會持續膨脹。 |
| **R4** | `gui_widgets.py:263-277` | `browse_data_source` 允許一次選任意多個檔案（shp/gdb/kml/xlsx/csv/\*），**無檔案大小或要素數檢查**，也無 DataProfile（§5.2、§37）。 |
| **R5** | `gui_handlers.py:49-55` | 只做 `os.path.exists` / `os.path.isdir`，不做資料量預估。 |
| **R6** | — | Tk 沒有地圖面板，所以「地圖 freeze」目前不存在；**但 §56 POC 第 12 步 Minimal Map Display 與 §10 Phase A 是 Phase 1 gate 的一環**，建的時候必須先有 budget 執行點，否則會直接踩 R1–R3。 |

---

## 8. 額外發現（超出 7 題，但影響 Phase 0.5 設計）

### 8.1 Entitlement UX（§54）：完全不存在

grep `LICENSE_BLOCKED|UPGRADE_REQUIRED|RUNTIME_UNAVAILABLE|READ_ONLY|entitlement|DISABLED|HIDDEN`
在 `*.py` **零匹配**。所有功能一律可見、一律可按。

目前唯一的「不可用」處理是 `_set_running` 的 `state="disabled"`（`gui_handlers.py:207-211`），
也就是「執行中全部灰掉」——正是 §54 說的「**不能全部只灰掉**」。

> ⚠️ 規格落差備註：SPEC §54 列的是 **6 種**狀態（HIDDEN / DISABLED / READ_ONLY /
> UPGRADE_REQUIRED / RUNTIME_UNAVAILABLE / LICENSE_BLOCKED），任務書寫「七種」。
> 本輪設計按 6 種 entitlement 狀態 + 1 種基準態 `ENABLED` 處理，共 7 列；
> 建議回饋主理人確認是否 SPEC 漏列一態（例如 `NOT_TESTED` 或 `DEGRADED`）。

### 8.2 Accessibility（§55）

- `real_flow_gui_main.py:155-189` tab 是 Canvas 上手繪矩形 + `<Button-1>` 座標命中
  （`_on_tab_click` 比對 `b["rect"]`）。**無法 Tab 鍵到達、無 focus ring、無 screen-reader label。**
- `gui_widgets.py:103-136` `_TaskCard` 同樣是 Canvas `<Button-1>`；選取態靠
  LED 實心/空心（`gui_widgets.py:75-77`）與按鈕底色變化傳達 → **純視覺、無文字狀態**（違反 non-color-only）。
- 沒有任何 `focus_set` 管理（只在 `real_flow_gui_main.py:116` 對 `_desc_box` 做一次）。
- 字型寫死：標題 16、內文 9–10（`gui_layout_detail.py`、`gui_theme.py`），**無 scalable text**。

### 8.3 AI 建議狀態（hard rule：AI 建議不得看起來像已執行）

「自然語言」分頁的流程是：選任務卡 → 填描述 → 「▶ 開始執行」→ 直接 `run_flow`。
**沒有 Suggestion / Draft / Approved 任何一個中介狀態**：

- LLM 規劃結果只在 log 裡 `log(f"規劃出 {len(operations)} 個步驟：{operations}")`
  （`real_flow_core.py:258`），使用者看不到 plan diff，也沒有核准動作。
- 但 `ApplicationService` 已經把批准邊界做出來了：
  `preview_tool` 回 `PreviewRecord{preview_token, request_digest, diff_summary, preview_path}`
  （`application_service.py:70-92`），`commit_tool` 要求 `HumanApproval{approved, approved_by,
  preview_token, request_digest}` 且三重比對（`application_service.py:100-105`）。
- **這正是 Vertical Slice 要接上的資產**：GUI 缺的不是後端能力，是呈現層。

### 8.4 既有正確資產（重構要接，不要重寫）

| 資產 | 位置 | 對齊 SPEC |
|---|---|---|
| `ApplicationService.preview_tool / commit_tool` + `PreviewRecord` / `HumanApproval` | `application_service.py:50-106` | §5.1 ExecuteToolCommand 的 preview/approve/commit 邊界；hard rule「AI draft 不得視為已執行」 |
| `errors.py` SEV1–SEV4 + `user_hint` | `errors.py:47-89` | §53 Probable cause / Recommended action 的資料來源 |
| `map_contracts.py` budget 常數 + 策略函式 | `map_contracts.py:8-54` | §13 / §11 Display Representation |
| `arcmap_mcp_server/diagnostics.py` + secret redaction | `diagnostics.py:44-66`, `tests/test_diagnostics.py` | §61 / §62 Export diagnostic |
| worker 側 timeout + kill | `arcmap_mcp_server/runner.py:220-227` | §26 Supervisor 的既有基礎 |
| Tk queue + `after` poll 模式 | `gui_handlers.py:146-169`, `gui_workflow.py:168-228` | §28 事件節流的既有基礎（需加 sequence） |

---

## 9. 稽核結論與下一步

**結論：現有 GUI 不能「增量改造」成 §8 Workspace Model。** 原因是它的狀態來源
（log parser）、執行編排位置（GUI 背景執行緒）與面板模型（單欄捲動 + 3 tab）
三件事同時與 SPEC 衝突。正確順序依 §7：

```text
✅ Existing GUI Audit（本文件）
→ User Journey          （GUI_USER_JOURNEYS.md）
→ IA                    （GUI_INFORMATION_ARCHITECTURE.md）
→ Screen Inventory      （GUI_SCREEN_INVENTORY.md）
→ Wireframe             （GUI_WIREFRAMES.md）
→ State Matrix          （GUI_STATE_MATRIX.md）
→ UI/Backend Contracts  （GUI_BACKEND_CONTRACTS.md）
→ Vertical Slice POC    （GUI_POC_VALIDATION_REPORT.md + Phase 1 Buffer slice）
→ Review
→ Incremental Implementation
```

**給 Phase 1 Buffer Vertical Slice 的三條硬約束**（見 `GUI_BACKEND_CONTRACTS.md` §6）：

1. **禁用 `_StructuredLog`。** 進度必須來自有 `event_id/sequence/schema_version` 的
   Application Event（`§5.3`），不是 log substring。
2. **GUI 不得呼叫 `detect_environment()` / `jobs_store` / `WorkflowStore`。**
   一律 Query Service 讀、Command Bus 寫（`§5.1/§5.2`）。
3. **Buffer 的 preview → approve → commit 必須用既有 `ApplicationService`，
   不得另寫。** 缺的是 UI 呈現（`Suggestion/Draft/Approved/Executing/Result` 五態），
   不是後端能力。

---

## 附錄：本輪稽核讀過的檔案

```text
啟動 ArcGIS 自動化操控.bat / 快速開始.md / run_full_flow.bat
real_flow_gui.py / real_flow_gui_main.py / real_flow_cli.py / real_flow_core.py
gui_layout.py / gui_layout_detail.py / gui_widgets.py / gui_handlers.py
gui_theme.py / gui_draw.py / gui_widgets_util.py
gui_workflow.py / gui_workflow_tabs.py / gui_workflow_form.py /
gui_workflow_form_params.py / gui_workflow_logic.py / gui_workflow_models.py
workflow_server.py / workflow_editor.html（結構 grep）
src/arcgis_automation/gui_presets.py / errors.py / application_service.py /
  map_contracts.py / contracts.py(部分) / tool_registry.py(部分)
arcmap_mcp_server/runner.py / diagnostics.py / script_actions.py / script_templates.py
GUI_*.md × 8（既有初稿）
SPEC v2.5 §5 / §6 / §7 / §8 / §9 / §10 / §11 / §13 / §14 / §53 / §54 / §55 / §56 /
  §65 Phase 0.5 / PART II hard rules / PART III
```
