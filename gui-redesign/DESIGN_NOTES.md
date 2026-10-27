# ArcGIS 自動化 · 測控台 — GUI 重設計交付說明

**日期**：2026-10-17
**依據**：oil-ui skill 五步工作流（方向探索 → 視覺結構 → 取證 → 獨立評審 → 減法精修）
**產物**：完整互動原型（HTML + Alpine.js）、六場景取證截圖、方向對比頁

---

## 1. 產物總覽

| 檔案 | 說明 |
|------|------|
| `final/arcgis-console.html` | 完整互動原型（自包含，引用 `final/vendor/alpine.min.js`） |
| `final/shots/{first,approval,failed,cancelled,idle,manual}/page.png` | 六種場景狀態取證截圖（1280×800） |
| `round-01/style-explorer.html` | 三方向首屏對比頁 |
| `round-01/candidates/01~03-*.html` | 三個方向的首屏稿 |
| `direction-cards.md` | 三張方向卡與最終選擇理由 |

**打開方式**：直接雙擊 `final/arcgis-console.html`（需與 `vendor/` 同目錄）。
狀態切換：URL 加 `?state=running|approval|failed|cancelled|idle|manual`。
互動可玩：核准/退回/取消（二次確認）/重試/下發新指令/agent 切換/心跳推進。

---

## 2. 方向探索與選擇

三個方向的定位差異（方向卡全文見 `direction-cards.md`）：

| 方向 | 隱喻 | 骨架 | 色彩家族 |
|------|------|------|----------|
| A · 測控台（**選定**） | 儀器面板 | 五工位流水線 + 流帶 | 深灰底 + 琥珀儀器色 |
| B · 圖幅工作台 | 地圖圖幅櫃 | 圖幅網格 | 紙灰 + 鼠尾草綠（延續舊版） |
| C · 指揮艙 | 任務指揮中心 | 中央大屏 + 側翼 | 深藍 + 青 |

**選擇 A 的理由**：
1. 產品本質是「人盯著機器幹活」的長時間作業工具，儀器隱喻最貼近「進度、ETA、已寫出位元組、GP 中斷」這些真實讀數的呈現需求；
2. 深色底對 GIS 操作人員（長時間盯屏）比紙灰底更護眼，且與舊版淺色 Neumorphism 拉開足夠差異；
3. 五工位流水線（登記→拆解→核准→執行→收尾）直接映射產品的狀態機，新用戶零學習成本；
4. 主視覺交給代碼（示波器波形 + 流帶），不依賴氣氛圖，純數據任務不硬塞素材。

---

## 3. 視覺系統

**色彩**（全部走 CSS 變數，一處改全局生效）：
- 底：`--bg #14171A` / 面板 `--panel #1B1F24` / 面板二層 `--panel-2 #21262C`
- 線：`--line #2C3238` / 強線 `--line-strong #3A4148`
- 字：`--text #E4E7EA` / 次 `--text-dim #A7AFB7` / 弱 `--text-faint #A2AAB2`（均過 4.5:1）
- 狀態語義：琥珀 `#E8A33D` = 進行中/待核准、綠 `#5EC4A8` = 成功、紅 `#E8743E` = 失敗、藍 `#6E9CC8` = 排隊、灰 = 待處理/已取消

**字體**：正文 Microsoft JhengHei（承襲舊版，中文渲染穩定）；全部讀數/ID/事件戳用 Consolas 等寬——儀器語彙與可讀數字對齊（`1,000` 不跳動）。

**骨架**（自上而下）：
1. 頂部信號帶（品牌 + 工作區切換 + 即時讀數：agent/arcpy/核准門數）
2. 五工位標頭（01 登記 → 05 收尾，當前工位高亮）
3. 流帶（run 塊 + 焦點放大面板 + 垂直接線收斂到事件時間軸）
4. 事件時間軸（登記/核准門/現在/預計收尾等事件落點，嚴格時序）
5. 右側抽屜（焦點 run 的指令、拆解步驟、kv 讀數、事件日誌尾端）
6. 底部指令列（agent 選擇 + 自然語言輸入 + 執行）

**動效**（克制、只三處）：新日誌行滑入 0.32s、待核准 LED 脈動、核准門讀數入場 0.34s。無其他裝飾動畫。

---

## 4. 六種場景狀態

| 狀態 | 觸發 | 關鍵呈現 |
|------|------|---------|
| running（默認） | `?state=running` | 焦點面板含 ROWS/PCT/WRITTEN/ETA 四讀數 + 示波器進度條 + 取消（二次確認） |
| approval | `?state=approval` | 核准門工位高亮，焦點面板主操作「核准執行/退回」，抽屜僅留指引文字 |
| failed | `?state=failed` | 錯誤橫幅（GP000817，統一邊框無側邊線）+ 重試/關閉 + 時間軸錯誤事件紅刻度 |
| cancelled | `?state=cancelled` | 取消事件用琥珀刻度（非紅），取消卡灰色 LED，時間軸含取消→核准門→現在全序 |
| idle | `?state=idle` | 佇列空說明卡 + 三個終態 run 保留在時間軸上 |
| manual | `?state=manual` | 步驟編輯器（5 步可增刪選）+ 右側工具參數面板；底部指令列禁用並提示切回自然語言 |

**互動流程**：下發指令 → 登記（1.6s 模擬拆解）→ 拆解完成（1.8s 後）→ 停在核准門 → 核准（有人執行中則排隊）→ 執行（心跳推進 PCT/ETA/寫入量）→ 收尾。全程事件寫入抽屜日誌。

---

## 5. 修訂紀錄（取證 → 評審 → 精修）

**lint 自動檢查修復**（skill 的 shoot 工具每態檢查）：
1. 對比度不足：`--text-dim`/`--text-faint`/`--red` 三色提亮，全部正文 ≥ 4.5:1；
2. 取消卡的 `opacity:.8` 壓暗導致文字不達標 → 改為邊框弱化 + 灰 LED；
3. 錯誤橫幅的 3px 單側色邊 → 統一 1px 邊框；
4. 時間軸線原用 `background` 繪製 1px 線，導致 lint 把線色誤判為標籤底色 → 改用 `border-top`（渲染完全一致，工具不再誤報）。

**獨立評審修復**（設計師 gstack-designer 逐態審圖）：
- C1（阻塞）：取消態時間軸事件順序與狀態機矛盾（核准門 16:46:31 畫在取消 16:44:20 左側）→ 重排為嚴格時序：登記 → 取消·操作者 → 核准門·71d2 → 現在；
- C2（阻塞）：手動工作流下底部指令列仍可輸入送出，且下發後不切回自然語言視圖 → 非 nl 工作區禁用輸入與執行鈕並給引導文案，`dispatch()` 切回 nl；
- C3（阻塞）：焦點面板落線長度寫死 168px，面板高度因狀態而異導致穿軸/懸空 → 改 ResizeObserver 動態測量，落線與 run 塊接線統一收斂到時間軸 y=496（流帶相對坐標）；
- M2：核准/退回在流帶面板與抽屜重複 → 抽屜改為指引文字，操作單一入口；
- M3：取消事件誤用紅色（err）刻度 → 新增琥珀 `cancel` 刻度類，紅=錯誤語義不再混淆；
- M4：取消卡 LED 紅色但狀態文字灰色 → LED 改默認灰；
- 減法：移除指令列裝飾性閃爍光標（與原生 caret 衝突）。

---

## 6. 已知決策與誤報說明

1. **英文大寫標籤**（REGISTERED/DECOMPOSE/APPROVAL/EXECUTE/FINISH、EVENT LOG · TAIL、GP 起點等）：lint 每態提示 englishLabel——**刻意保留**。等寬大寫是儀器語彙的一部分，與中文正文形成「操作語/狀態語」雙層；若要去掉可全域替換為中文（登記/拆解/核准/執行/收尾），但會削弱儀器台的辨識度。
2. **小於 13px 的讀數字**：等寬 11–12px 是儀表讀數的常規尺寸，配合高對比（≥6:1）與數字對齊，屬誤報範疇。
3. **M1 未修（已知取捨）**：終態流帶中部空置較多——已通過「接線收斂到時間軸」賦予其結構意義，但未加裝飾性填充；若後續要進一步，可把終態 run 塊下移至視覺中心或加「最近 24h 運行」歷史條。

---

## 7. 給 Tkinter 重構的映射建議

原型即為重構藍圖，按此對應：
- 三 tab（自然語言/手動工作流/新增工作流）→ 頂部工作區切換（tab 結構保留，樣式換深色儀器風）；
- 任務卡 → 流帶 run 塊（含 LED 狀態色）；
- agent 選擇器 → 底部指令列左側；
- 結構化日誌 → 右側抽屜 EVENT LOG · TAIL；
- 核准門 → 焦點面板主操作 + 工位 03 高亮（唯一操作入口原則）；
- 進度條 → 示波器式進度條（PCT 填充 + 波形裝飾線）。

色彩/字體 token 已全部抽成 CSS 變數，可整段搬進 `gui_theme.py` 的對應常量。

---

## 8. 真機聯動（2026-10-17 追加）

把原型從「演示數據」升級為「與本機 ArcMap 10.4.1 實時聯動」：下發作業後，界面直接顯示真機
執行了什麼、走到哪一步，事件逐條落到右側日誌與時間軸。

### 8.1 架構（守住 GUI 紅線）

```
HTML 原型（Alpine）  ──REST 輪詢──▶  橋接服務 run_bridge.py  ──▶  BufferOrchestrator
  只讀 Query/Command                  （後端，唯一整合面）          ├─ ToolRegistry / ToolExecutionService
  不碰 sqlite / arcpy                                               ├─ ExecutionRuntime → worker 子行程
                                                                    └─ RunStore（有序事件）
```

橋接服務依專案「單檔 ≤300 行」規則拆成三層：

| 檔案 | 職責 |
|---|---|
| `run_bridge.py` | 啟動入口（只有 docstring + `main()`） |
| `service.py` | 業務層：組裝 orchestrator、執行／取消／查詢、孤兒回收 |
| `http_api.py` | HTTP 層：路由、靜態檔案、`explorer /select` |
| `tools/smoke_ui.js`、`tools/smoke_cancel.py` | 回歸冒煙：chip 排版／取消中／三個取消時間窗 |

- 前端只透過 `/api/*` 查詢與命令，**不直連 sqlite、不 import arcpy、不解析 worker stdout**，
  完全遵守 `GUI_BACKEND_CONTRACTS.md` §3 紅線。
- 橋接服務是後端：用 `composition_root.build_buffer_orchestrator()` 組裝受控執行鏈；worker 子行程
  跑在 ArcMap 自帶的 Python 2.7（本機 `C:\Python27\ArcGIS10.4\python.exe`）。
- 執行在背景執行緒（HTTP 立即返回），前端每 900ms 輪詢 `/api/runs` 取得增量事件，界面保持流暢。
- **建 run 與跑 run 分離**：`submit()` 同步建 run（狀態 `accepted`，立即可見），`run_plan()` 才進
  序列化執行緒；因此排隊中的第二筆在 UI 立刻顯示「排隊中」，不再被前一筆堵住看不見。

### 8.2 端點

| 端點 | 契約 | 說明 |
|---|---|---|
| `GET /` | — | 伺服原型頁面 |
| `GET /api/environment` | Q1 EnvironmentStatus | ArcPy 版本 / 產品 / 授權（真機探測，後端負責） |
| `GET /api/runs` | Q5 RunState（null） | 最近 run 摘要 + 每個 run 的有序 events + progress + result |
| `GET /api/runs/<rid>/events?after=` | Q5 | 增量事件 |
| `POST /api/preview` | C4 preview | `{arguments}` → `{digest}` |
| `POST /api/execute` | C4 execute | 背景執行 |
| `POST /api/dispatch` | C4（便利） | `{text}` → 用預設 Buffer 任務（trace_points3 · 100m）preview+execute |
| `POST /api/cancel` | C6 | `{run_id}` → 真機取消 |
| `POST /api/reveal` | — | `{path}` → `explorer /select,` 選取輸出檔（GUI「查看輸出」） |
| `GET /api/diagnostics` | — | 排障快照：`last_cancel` 語義、背景例外、佇列／鎖狀態、孤兒回收紀錄（GUI 不消費） |

### 8.3 運行方式

1. 雙擊 `gui-redesign/bridge/start_bridge.bat`（或 `python gui-redesign/bridge/run_bridge.py`）。
2. 瀏覽器打開 `http://localhost:8765/`（頁面自動進入真機模式：`location.port==='8765'`）。
3. 底部輸入作業標籤 → 「執行」即下發真機 Buffer；或直接觀察既有 run。
4. 離線演示仍可用：直接開 `arcgis-console.html?state=running|approval|...`（不連橋接）。

### 8.4 界面如何呈現真機狀態

- **信號帶**：`真機已連線` + `AGENT · ArcMap 10.4.1` + `ARCPY 10.4.1 · ArcInfo`（全部來自真機探測）。
- **工位**：accepted/running → 工位 04 執行高亮；終態 → 工位 05 收尾。
- **焦點面板**：真機為步驟式進度，讀數改為 `步驟 STEP` / `進度 PCT` / `階段 PHASE` / `狀態 STATE`；
  階段依事件推導（`ArcMap 啟動` → `GP 執行` → `寫出完成`）。
- **事件日誌**：逐條顯示 application events（`RunAccepted / RunStarted / Progress / Result / RunFinished`，
  取消時 `CancelAcknowledged / Cleanup`），帶真實時間戳。
- **時間軸**：由事件時間戳生成刻度（登記 / 執行 / GP 進度 / 寫出 / 收尾），取消/錯誤用琥珀/紅刻度。

### 8.5 事件映射（RunStore application events → 界面）

| event_type | 日誌顏色 | 時間軸 | 影響 |
|---|---|---|---|
| `RunAccepted` | 藍 | 登記 | 建立 run 塊 |
| `RunStarted` | 藍 | 執行 | 進入 GP 執行階段 |
| `Progress` | 琥珀 | GP 進度 | 更新 PCT |
| `Result` | 綠 | 寫出 | 記錄輸出路徑 |
| `RunFinished{succeeded}` | 綠 | 收尾 | 工位 05，顯示輸出與耗時 |
| `RunFinished{failed}` | 紅 | 收尾（紅） | 錯誤橫幅 + 重試 |
| `CancelAcknowledged` / `Cleanup` | 琥珀 | 取消 / 清理 | 取消鏈 |
| `Error` | 紅 | 錯誤（紅） | 正規化錯誤碼 |

### 8.6 已驗證證據（真機，2026-10-17）

- **成功鏈**（截圖 `shots/live/live-02-running.png`、`live-03-finished.png`）：
  `RunAccepted#1 → RunStarted#2 → Progress#3 → Result#4 → RunFinished#5`（S8 修復後的現行樣貌；
  修復前是 `RunAccepted#1 → RunAccepted#2 → …#6`），
  輸出落盤（`buffer_output_*.shp`），`elapsed ≈ 27.5s`（絕大部分是 ArcMap/arcpy 啟動）。
- **取消鏈**（截圖 `shots/live/live-05-cancelled.png`）：啟動階段取消 →
  `CancelAcknowledged → Cleanup → RunFinished{cancelled}`，耗時 21.5s，無錯誤。
- **失敗鏈**：重複輸出觸發 `OUTPUT_EXISTS` → `Error` + `RunFinished{failed}`（真機閘門如實回報）。
- 瀏覽器控制台：**無 JS 錯誤**（`NO ERRORS`）。

### 8.6b QA 缺陷修復後的復驗（2026-10-17 下午）

| 缺陷 | 修法 | 復驗證據 |
|---|---|---|
| S1 連續下發看不到 | `submit()` 同步建 run、`run_plan()` 才排隊 | 連送兩筆 → `/api/runs` **立刻**出現兩筆 `accepted`；兩筆都 `succeeded`，輸出檔名唯一（無 `OUTPUT_EXISTS`） |
| S3 查看輸出死按鈕 | 新增 `POST /api/reveal`（`explorer /select,`） | 點擊 → `200 {"ok":true}`，toast「已開啟輸出位置」；不存在路徑 → `404 path not found` |
| chip `[object Object]` | Alpine `:class` 改字串拼接 | 5 個 chip class 全部正常（`chip ok on` / `chip cancel`），**0** 個壞 class，選中高亮唯一 |
| S4 chip 溢出 | `chipRuns` 限流（在場 ≤6 + 終態 ≤5 + 選中者） | 19 筆 run 時只渲染 5 個 chip，`left` 全為正值，**0** 個越出信號帶 |
| S2 手動工作流名不符實 | 真機模式禁用 + 明示「工作流執行尚未接入」 | 按鈕 `disabled=true`、提示可見 |
| S5 取消無回饋 | 本地 `cancelling` 狀態 | 按下確認 → 面板「取消中 · 等待 worker 檢查點」、按鈕「取消中…」、10s 內落 `cancelled` |
| S6 錯誤只有 2.6s toast | `.err-strip` 持久錯誤列 | 可見（flex, 35px）、文案完整、可關閉 |

**殭屍 run 根因修復**（復驗時新發現，比原 QA 清單更嚴重）：取消落在 worker「GP 後一次性 flush」
的窗口時，`RunFinished` 永遠不會落地，run 永久停在 `running`（UI 永遠「取消中」）。
修法兩道：
1. `ExecutionRuntime.execute` 在事件流結束後呼叫 `ExecutionSupervisor.ensure_terminal()`，
   若仍無終態則補寫 `RunFinished{failed|cancelled, reconciled:true}`；
2. `ExecutionSupervisor.record_forced_cancellation` 以寫入當下最新 sequence 為準、Error 與
   RunFinished 分開寫，並在 sequence 被搶佔時重取（原本 `and` 短路會連 RunFinished 一起丟掉）。
3. 橋接啟動時回收上個行程的孤兒（本行程尚未跑任何 run，仍在 `running` 者必為殘留）。

復驗：分別在 t=2s / 8s / 13s 取消三筆，全部收斂為終態（`cancelled` / `cancelled` / `succeeded`），
**無一停留在 `running`**；啟動時成功回收 1 筆歷史殭屍（`reconciled:true`）。

### 8.6c P2 修復（2026-10-17 傍晚）

| 項目 | 修法 | 復驗 |
|---|---|---|
| S8 重複 `RunAccepted` | `accept()` 只 `create_run`、不寫事件；worker 的 `ACCEPTED` 是唯一登記事件（`start_sequence` 2→1） | 真機鏈 `RunAccepted#1 → RunStarted#2 → Progress#3 → Result#4 → RunFinished#5` |
| S7 標籤 reload 遺失 | `bridge/labels.json` 持久化（submit 即原子寫、留最近 200 筆） | 重啟橋接後標籤仍在 |
| 抽屜欄位語意 | 真機模式 `rows/progress/written/eta` → `step/pct/phase/state` | 實測 keys 相符 |
| 文字黏連 | `.step-card .name/.tool/.params` 補 `display:block` | 三段分行（top 143/166/188） |
| AGENT 不一致 | header 真機模式改 `RUNTIME · ArcMap 10.4.1` | 讀數相符 |
| 內容不一致 | 手動工作流提示明示「未接入（範例步驟）」 | 提示可見、按鈕禁用 |

**連帶修正**：`elapsed` 的起點從「`accept()` 寫事件那一刻」變成「worker 真正開始跑」，
啟動耗時不再被虛增十餘秒。真機驗收腳本 `realmachine_buffer_orchestrator_acceptance.py`
4/4 通過（事件鏈改為 5 筆）。

**RunStore 寫入韌性**：復驗時抓到 `attempt to write a readonly database` 會讓整條 run 的事件
被靜默丟掉（多寫者同時寫同一 WAL 檔案時偶發）。`RunStoreRepository` 改為寫入失敗退避重試 4 次、
連線 `timeout` 提到 15s；壓測 300/300 通過，取消鏈不再缺事件。

### 8.7 已知限制（如實記錄）

1. **取消的時序窗口**：worker 在所有事件（含 `RunFinished`）於 GP 結束後一次寫出，故取消在
   「GP 已跑完、FINISHED 尚未落地」的瞬間抵達時可能落空（KF-033 已記錄的同類競態）。實務上
   在 ArcMap 啟動的 ~20–30s 內取消可穩定走完整取消鏈；GP 後的取消屬競態。
   *（已加兜底：落空時由 `ensure_terminal()` 補寫終態，不再產生殭屍 run。）*
2. **自然語言 → 參數**：聯動示例走預設 Buffer 任務（`trace_points3` · 100m），輸入文字作為
   作業標籤。真正的 NL→工具參數拆解屬 agent 層（`RequirementIntake` / LLM），未接進此 demo；
   橋接已暴露 `/api/preview` + `/api/execute` 供 agent 直接調用。
3. **進度只有 0% → 100%**：worker 在 GP 前後各發一次進度（`0/1`），arcpy `Buffer_analysis`
   沒有可用的進度回呼，故中間態無法細化。這是真機限制，不是前端 bug。
4. **worker 逾時無終態**：若 worker 在 RESULT 後異常未收尾，現在會由 `ensure_terminal()` 補寫
   `failed`（而非停在 `running`）；但「為什麼沒收尾」仍只能從 `/api/diagnostics` 與 stderr 追。
5. **下發到畫面可見有 0.9–2s 延遲**：前端以 900ms 輪詢 `/api/runs`，加上首筆事件（worker 啟動）
   本身要等 ArcMap 起來。若要更即時，需改成 SSE/WebSocket 推送。
