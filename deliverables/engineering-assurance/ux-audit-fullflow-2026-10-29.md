# 全流程實走體驗審計 × 可持續維護性評估

**日期**：2026-10-29
**工作流**：工作流 1（綜合代碼審查）＋ 工作流 5（技術債評估），複合 UX 實走
**參與成員**：Rex（SRE）· Docu（技術文件師）· Archi（系統架構師）· Cody（代碼審查師）
**主理人**：甄宇航（Engineering Director）

---

## 📌 TL;DR（執行摘要）

- **整體結論**：引擎層與流程層是**可交付等級**（digest 綁定、danger 分級、typed confirmation、cooperative cancel + cleanup、QGIS 全鏈經 `ogrinfo` 驗證可讀、`verify_status` 自證紀律都真的能跑）；但**入口層是壞的、信任層有裂縫**。第一次拿到產品的人走不到那條好的路。
- **嚴重度分布**：🔴 严重 6 項 / 🟠 高 8 項 / 🟡 中 15 項 / 🟢 低 5 項（共 34 項）
- **阻塞 / 非阻塞**：**阻塞 6 項**（全部集中在「入口」與「信任」兩層，無一在核心演算法）
- **最刺眼的一條**：`快速開始.md:149` 把**唯一不需要金鑰就能跑完**的「先跑範例」寫成「它走真實流程，一樣需要金鑰＋種子檔」。實測是離線示範（`adapter_used=demo_offline`、`授權驗證：測試模式，略過 license.key 檢查`）。**文件把使用者從唯一能跑的路徑推走。**
- **一句話**：這不是一個壞掉的產品，是一個**把好東西藏在錯的門後面**的產品。

---

## 🎯 核心結論卡片

| 項目 | 內容 |
|------|------|
| 整體評級 | 🔴 **不通過（對外交付）** — 引擎層可交付，入口層與信任層不可交付 |
| 阻塞項數量 | **6** |
| 關鍵行動項 | **10 條**（4 條為半天～2 天可完成） |
| 實走總分 | **28 / 45（62%）**——這是「照 `快速開始.md` 走」（＝tkinter 路徑）的得分；網頁測控台能力更高但文件零提及，抵達成本也更高 |
| 懶人方便性 | **2 / 5**（一鍵入口 1/5、免設定 2/5、免查文件 2/5） |
| 維護性判定 | **需要一次結構性整理**（不是可持續，也還沒失控） |
| 建議下一步 | 先修「入口三斷裂」「`快速開始.md:149` 反向指引」「自然語言不影響參數」三項，再談對外 demo |

---

## 🔗 主理人彙整：四份報告的交集（單看任一份看不到的）

四份獨立產出交叉後，浮出三個**跨層級**的結構問題。這是本次審計最有價值的部分：

### 交集一：三個入口、一份文件、零個能走完的組合

| 入口 | 文件有教嗎 | 實際能力 | 實際能不能走 |
|---|---|---|---|
| **tkinter GUI**（`.bat` / `dist/*.exe`） | ✅ 唯一被教導的入口 | **最弱**：無 QGIS、無 digest 預覽、無風險分級、無四字確認 | 能開窗，但**做不了產品的核心動作** |
| **網頁測控台**（`localhost:8765`） | ❌ 全文零提及（只有一行套件表提到 `run_console_gui.py`） | **最強**：QGIS + digest + 風險分級 + 四字確認 + 範本 | 能走完整流程，但**新手到不了**；唯一「一鍵」入口 `start_console.bat` 壞掉 |
| **CLI** | ✅ 提了 | 需 `license.key`（文件零提及） | 首次執行即被擋死 |
| **MCP** | ✅ 有整節 | ArcMap 側 10 tool | 無 client 可驗（NOT_RUN） |

- Docu 從文件側看到「QGIS 零記載」；Rex 從實走側看到「照文件走永遠到不了網頁」；Cody 從結構側看到「**出貨的 EXE 打包的是舊 GUI，新 GUI 沒有任何出貨腳本引用**」。
- **三者合起來才是真相**：不是文件漏寫，是**產品同時存在三個入口，而文件只寫了能力最弱的那一個，最強的那個連啟動器都是壞的**。

### 交集二：「可稽核」這個核心賣點，被三處自我抵銷

產品定位是「AI 只提議，人簽核，機器才動，事後查得出是誰簽的」（Archi 的定位語）。但實走發現：

| 抵銷點 | 證據 | 抵銷了什麼 |
|---|---|---|
| 事件日誌寫「ArcMap worker 已接手」 | 該 run 的 `runtime_id` 實為 **`qgis`**，事件 payload 是 `{}`（Rex H2） | 留痕**內容**不實 |
| 右上狀態燈「真機已連線」 | 原始碼只代表「HTTP 打得通」（Rex H2） | 留痕**前提**不實 |
| 執行期 12 秒內 0 筆事件、0 進度 | 兩個端點都 0 筆，結束瞬間全部湧出（Rex H3） | 留痕**即時性**不存在 |
| GUI 8 條紅線 0 條有測試，現行 GUI 全數違反 | `GUI_BACKEND_CONTRACTS.md §3` 寫了 16 天沒動（Cody R2） | 留痕的**契約**本身沒人守 |

### 交集三：能力與可稽核性分家（Archi 修正後的雙路徑）

| 路徑 | QGIS action | 簽核／審計強度 | ArcMap action |
|---|---|---|---|
| **Bridge**（`plan`→`execute`） | **1（只有 buffer）** | **強**：digest 綁定 + `approved_by` + `rules_sha256` → `bridge_audit.log` | 20（真機 40 案） |
| **MCP**（`qgis_route`→`QgisAdapter`） | **10** | **弱**：只記 `propose/confirm + status`，無 digest、無核准者、無規則指紋 | 10 tool |

**結論**：要嘛有 10 個 action 但失去可稽核性，要嘛保住可稽核性但只剩 buffer。這直接打穿「ArcGIS 授權到期就換 QGIS 避險」這個敘事——而這正是本機現在的真實處境。

> 註：此節經歷一次互相修正。主理人初判「QGIS 只有 buffer」是**錯的**（只看了 bridge 路徑）；Archi 指出 `qgis_adapter.py:36-49` 另有 10 個 action 的 MCP 路徑，經主理人驗證成立。最終結論採雙路徑框架。

---

## 🔍 審查發現（按嚴重度排序）

| # | 嚴重度 | 類別 | 位置 | 問題描述 | 建議修復 | 來源 |
|---|--------|------|------|---------|---------|------|
| 1 | 🔴严重 | 入口 | `快速開始.md:9`；`start_console.bat` | 三個入口並存，文件只教能力最弱的 tkinter；唯一「一鍵」入口 `start_console.bat` **exit 1、輸出全亂碼、橋接沒起來**（cp950 解碼原文見附錄） | ①`start_console.bat` 改純 ASCII + CRLF ②`快速開始.md` 第一步改成「網頁測控台為主、tkinter 為 ArcMap-only 備援」 | Rex B1/B3、Docu F1/F12、Cody R5 |
| 2 | 🔴严重 | 文件（反向指引） | `快速開始.md:149` | **「先跑範例」被描述成與事實相反**：文件寫「它走真實流程，一樣需要金鑰＋種子檔」，實測 `real_flow_gui_main.py` 的 `_run_demo()` 明確傳 `background_fn=run_demo_background`，原始碼註解自承「離線示範：不碰 ArcGIS、不呼叫 LLM、不消耗 API」，執行日誌有 `授權驗證：測試模式，略過 license.key 檢查`、`adapter_used=demo_offline`。**這是全產品唯一不需金鑰就能跑完的路徑，文件卻寫成需要金鑰——把新手從唯一的活路推走** | 改成「『先跑範例』是離線示範，不需金鑰、不碰 ArcGIS，可先看完整流程長什麼樣」 | Rex、主理人複核原始碼與日誌 |
| 3 | 🔴严重 | 功能 | `service.py:145` | **「自然語言」不影響任何參數**。送「建物點位 500m 緩衝與交集統計」→ 回 `distance=100`、`input_layer=trace_points3.shp`、無交集統計；`text` 只被當成 `label`。**27 ms 的回應時間本身就是證據**（沒有呼叫 LLM） | 要嘛真的接 LLM 規劃，要嘛把「自然語言」標籤改成「作業名稱」並提供參數表單。現況是主標語與行為直接衝突 | Rex H1 |
| 4 | 🔴严重 | 信任／留痕 | 前端事件日誌 | 事件日誌寫「**ArcMap worker 已接手**」，但該 run 的 `runtime_id` 是 `qgis`、事件 payload 是 `{}`。對「審計留痕」定位而言，這是**留痕內容不實**，不只是文案 | 事件日誌改由後端事件 payload 驅動，禁止前端寫死旁白；並在事件中帶 `runtime_id` | Rex H2 |
| 5 | 🔴严重 | 可觀測性 | `/api/runs/<id>/events` | **執行期 12 秒內 0 筆事件、status 一直 `accepted`**，結束瞬間湧出。UI 對應現象：`STEP 0/0`、`PCT 0.0%`、`PHASE —` 全程不動 | 事件改為串流寫入（每階段一筆），或至少提供 `GET /api/runs/<id>` 的即時 status 端點 | Rex H3 |
| 6 | 🔴严重 | 可靠性／交付文件 | `run_store.py`（全檔）；`SUPPORT_MATRIX.md:28`；`PRD.md:21/54/65/79/129` | **兩套存儲的可靠性與文件覆蓋同時不對等**。①**實作不對等（最硬的一條）**：`jobs_store.py:91-96` 有 `_backup_before_write()`（每次寫入前 `shutil.copy2` 一份 `.bak`）與 `restore_from_backup()`（驗證後還原，壞檔會拋 `JobsStoreCorruptionError`）；`run_store.py` 對 `backup`／`.bak`／`copy2` **命中 0 次**——**網頁控制台唯一的審計本體 `runs.db` 壞了沒有任何復原路徑**。②**文件只寫一半**：備份清單只列「`.mxd`、`.env`、`jobs.db` 與目前版本目錄」，**只給檔名不給路徑**（`jobs.db` 在 `%USERPROFILE%\.arcgis-automation\jobs.db`，`jobs_store.py:25`，可用 `ARCGIS_JOBS_DB` 改位置），使用者在安裝目錄裡找不到就以為備份完成或直接放棄；且**完全沒有 `runs.db`**（實測 249,856 B，`/api/runs` 的 50 筆歷史全在裡面）。③PRD 五處復原機制同樣只講 `jobs.db` → **「復原機制已驗證」打勾之後，網頁控制台看到的執行歷史仍然沒有任何復原路徑**。兩套存儲服務兩條入口（MCP/core→`jobs.db`、橋接→`runs.db`），文件 0 處說明 | ①`run_store.py` 補上與 `jobs_store` 同形的 `_backup_before_write` + `restore_from_backup`（含壞檔偵測）②備份清單改兩段：A 家目錄（`jobs.db`／`jobs.db.bak`／`workflows\`）＋ B `gui-redesign\bridge\`（`runs.db`、`bridge_audit.log`、`workspace\`、`run_specs.json`、`labels.json`——**五項全被 `.gitignore:5/88/90/93/97` 排除，快照裡沒有、救不回來**）③PRD 復原機制兩套並列，`runs.db` 那句寫成現況描述 ④rollback 後**兩處審計都要驗**，只看一處不算通過 ⑤**不要把 `runs2.db`（45,056 B，10-17 17:07，全專案 0 引用）列進清單**。好消息：路徑其實寫過（`ARCH.md:19`），搬進清單即可 | Docu F21/v6、主理人複核 |
| 7 | 🟠高 | 能力邊界 | `qgis_worker.py:40` vs `qgis_adapter.py:36-49` | 能力與可稽核性分家：bridge 的 QGIS 只有 buffer，MCP 的 QGIS 有 10 個但無簽核鏈 | 把 worker 的 action 分支接上 adapter 那張表（Archi 評估：補 8 個 case 的等級，非重寫） | Archi |
| 8 | 🟠高 | 治理 | `GUI_BACKEND_CONTRACTS.md §3` | **8 條 GUI 紅線 0 條有機械測試，現行 GUI 全數違反**（紅線 1/4/5/6 逐條實測）。文件點名的違規行號 16 天一字未改 | 寫 `tests/test_gui_redlines.py`（純 AST 掃描），**先讓它紅**。紅著比假裝綠好 | Cody R2 |
| 9 | 🟠高 | 重複實作 | `arcpy_legacy_data_sources.py:127`、`arcpy_pro_data_sources.py:44`、`script_helpers.py:12` | `add_layer` 來源解析有 **3 份**平行實作且**已經分歧**：KML 轉檔輸出目錄兩份是 `_kml_converted/`、一份是來源檔同目錄；第三份無存在性檢查、未知副檔名原樣放行。**兩支測試各自固化相反行為，都是綠的** | 加 `tests/test_add_layer_source_parity.py`（表驅動，斷言回傳值/例外型別三者一致）。不要合併（Py2.7 邊界是真的） | Cody R1 |
| 10 | 🟠高 | 測試基礎 | `verify_status.py:154` | **沒有任何一條命令能跑完「測試全集」**：`-m "not realmachine"` 只排 0.23%，但 26 支 `realmachine_*.py`（5,047 行、22% 測試行數）不在 pytest 收集範圍；`verify_status.py` 主動 `--ignore` 唯一碰真機的那支，且從不跑 124 支 MCP 測試 | 定義「測試全集」為一條命令；`--ignore` 改 `--deselect` 並在快照列出排除項 | Cody R3 |
| 11 | 🟠高 | 錯誤處理 | QGIS 執行失敗事件 | 失敗無真因：`raw_error: "QgisBackendError('qgis_process 回傳非零（1）：')"`，stderr 空白。真因（輸入圖層不存在）只出現在 plan 階段的 risk.reason，**run 的錯誤沒接上** | worker 把 `qgis_process` 的 stderr 併入 `raw_error`；或把 plan 的 risk.reason 帶進 run 事件 | Rex H4 |
| 12 | 🟠高 | 配置 | `.env`、`license_gate.py`、`real_flow_core.py:115` | `.env` 只有 `run_flow()` 會讀，**bridge 與 MCP 都不讀**（`license_gate.py` 原始註解自承「本專案沒有任何 .env 載入器」），但 `快速開始.md` 教使用者編輯 `.env`。同時 `license.key` 在 repo 根與 `gui-redesign/bridge/` 各一份，導致 **bridge 過得了授權、CLI 過不了** | ①統一配置載入器 ②`license.key` 路徑統一 ③文件改教真正生效的設定方式 | Cody R4、Rex B2 |
| 13 | 🟠高 | 文件與出貨 | `快速開始.md:28` | `blank_seed.mxd` **不存在**（`ls *.mxd` 無結果），但文件寫「（預設就在本資料夾）」，讓新手跳過建立步驟 → 出貨狀態就是失敗態 | 改寫成「本資料夾目前沒有這個檔，請自己存一份」並給完整路徑 | Docu F6/F7 |
| 14 | 🟠高 | 宣判衛生 | `real_flow_gui_main.py` 離線示範結尾 | **`=== ALL GREEN ===` 印在全 mock 的流程上**，緊接還寫「最後一步的預覽 PNG 見上方 propose 結果的 `preview_path`」——但 `preview_path: None`、`adapter_used=demo_offline`。在一個以「宣判衛生」為鐵律、`verify_status.py` 明寫「严禁手改宣称」的專案裡，這行會被驗收人員當成證據 | 離線示範結尾改印 `=== DEMO OK（離線示範，未產生真實輸出）===`，並移除 preview_path 那半句 | Rex、主理人複核執行日誌 |
| 15 | 🟡中 | 文件 | `PRD.md:22` / `:130` / `:91` | `.shp`/`.kml` 支援與否，同一份 PRD 三句話三種答案，全部打勾 | 改成逐格式結論並互相連結；`SUPPORT_MATRIX.md` 補「輸入格式支援表」 | Docu F4 |
| 16 | 🟡中 | 文件 | `快速開始.md:39` vs `SUPPORT_MATRIX.md:18` | `.aprx` 被當成可填路徑，SUPPORT_MATRIX 說未驗證。有 Pro 的客戶（最可能付費客群）會毫不猶豫填它 | 文件標「未經真機驗證，不要用於正式交付」 | Docu F9 |
| 17 | 🟡中 | 文件 | 全 8 份使用者文件 | **風險分級（info/warn/danger）與「確認執行」四字確認：功能存在且是核心賣點，使用者文件零命中**。使用者第一次撞到時毫無預期 | 新增一節白話說明三級風險與四字確認 | Docu T6/T12、R11 |
| 18 | 🟡中 | 文件 | `快速開始.md:123,150`、`SUPPORT_MATRIX.md:30,35`、`客戶試點驗收清單.md:35` | **4 處叫人「跑 doctor」，0 處給指令**。`doctor` 是 MCP 工具（`server.py:133`），**沒有 CLI 入口**，GUI 使用者完全沒有路徑 | 文件改成「在 MCP client 呼叫 `doctor` 工具」；或加 CLI 子命令 | Docu F2 |
| 19 | 🟡中 | 配置衛生 | `.env` | `ARCGIS_TEST_MODE=1` 是**已失效的殘留**（產品碼 0 個讀取點，2026-10-20 A3 已移除該捷徑）。危險性不在它會騙人，在於**它是死的、改了什麼都不會變、也不報錯** | 從 `.env`/`.env.example` 移除或標註「已停用」 | Docu F3、主理人驗證 |
| 20 | 🟡中 | 前端 | `arcgis-console.html` | 首屏 hero 卡被 5 個歷史 run chip 壓住，範例按鈕被蓋掉一半（1920×1200 亦然）；文案寫「點範例**開跑**」實際只填入輸入框 | `empty-slot` 與 chip 的 absolute 定位需處理共存；文案改成「點範例填入」 | Rex M1/M2 |
| 21 | 🟡中 | 前端 | 前端顯示的 8 碼短 id | `GET /api/runs/<shortid>/events` 回 `200` + 空陣列；同一 run 用完整 UUID 打才回 5 筆。**GUI 畫面顯示的正是短 id** → 任何人照畫面抄去打都會拿到「0 筆事件」 | 後端接受短 id 前綴匹配，或前端一律顯示完整 UUID | Rex M3 |
| 22 | 🟡中 | 錯誤 UX | `http_api.py` | 缺 `X-ArcGIS-Bridge: 1` → `403` **body 0 byte**；未知端點 → `404` body 0 byte。對第一次接 API 的人等於沒有線索 | 403/404 也回 JSON body 說明原因 | Rex M4 |
| 23 | 🟡中 | 取消語義 | `service.py:cancel` | `cancel` 18 ms 回 `{"result":"sent"}`，實際停止 **9,018 ms**（12 秒任務在 75% 處才停）。UI 無「取消中」狀態 | API 回 `accepted` 而非 `sent`；UI 加「取消中」 | Rex M5 |
| 24 | 🟡中 | 核准品質 | `arcgis-console.html` | `approved_by` 預設預填 `operator`，直接送出就能過「核准必須綁定真人」的閘。審計紀錄分不出是誰核的 | 移除預填值，改為必填空欄 | Rex M7 |
| 25 | 🟡中 | 靜態檢查 | `pyproject.toml:39` | `ruff check src/` 全綠，但 `ruff check .` **87 errors**；mypy 只掃 `src`。**靜態檢查只覆蓋 56% 產品碼**，而綠燈會誤導 | `ruff check .` 納入標準指令；`[tool.mypy] files` 加 `arcmap_mcp_server` | Cody R6 |
| 26 | 🟡中 | 結構 | 全專案 | 300 行上限已開始逼出碎片化：**31 檔（10%）擠在 281–300 行**，30+ 處註解自白「為維持 300 行而拆」，`add_layer` 一個概念拆成 11 個模組 | 改成 **400 硬紅線 / 300 警示線**。不要廢規則（它真的擋住了巨型檔案） | Cody R9 |
| 27 | 🟡中 | 前端 | tkinter「⚓ 先跑範例」按鈕 | **按下去 UI 凍結 8.317 s** 才返回（日誌原文 `invoke 返回，耗時 8.317s`）。tkinter 單執行緒，這段時間視窗不重繪、看起來像當掉；整輪示範總耗時 15.5 s | 示範流程走既有 `background_fn` 機制或加不阻斷的進度提示 | Rex、主理人複核 `tk_demo_run.log` |
| 28 | 🟡中 | 配置 | `service.py:65-66` | **`workspace_root.txt` 對橋接不成立**：`stage_workspace()` 固定回 `gui-redesign/bridge/workspace`，並**反向覆寫** `os.environ["ARCGIS_WORKSPACE_ROOT"]`。文件教使用者設的工作區根只對 MCP／CLI 生效，對網頁測控台無效 | 文件分入口寫清楚；或讓 `stage_workspace()` 尊重已設定的 `ARCGIS_WORKSPACE_ROOT` | Rex、主理人複核原始碼 |
| 29 | 🟡中 | 文件 | `快速開始.md:33-35` | **順序反了**：先叫使用者填 `.kml` 路徑，兩行後才說「需要先建一個資料夾」。照順序做會在第一步就失敗 | 把「建資料夾」提到填路徑之前 | Docu R14 |
| 30 | 🟢低 | 前端 | `<title>` | 分頁標題寫「**完整原型**」，客戶 demo 時扎眼 | 改成正式名稱 | Rex M6 |
| 31 | 🟢低 | 產品命名 | 全專案 | 產品名稱有 **4 種寫法**：`ArcGIS 自動化 · 測控台`／`ArcGIS 自動化助手`／`ARCGIS 自動化 · 測控台`／`arcgis_automation_smoke_test_gui.exe` | 統一對外名稱 | Rex L5 |
| 32 | 🟢低 | 診斷 | `/api/diagnostics` | `environment` 是空物件 `{}`；診斷 ZIP 只有 **462 B**（1 個 json），「可交給支援人員」的資訊量偏低 | 補 ARCGIS_* 環境快照與最近 run 摘要 | Rex L2/L4 |
| 33 | 🟢低 | 測試可見性 | `test_realmachine_scripts_wired.py:37` | skipif 只檢查 Python27 **存在**（本機存在），不檢查授權可用 → 授權壞掉時**不會 skip，會 fail**。分類上分不出「沒裝」與「裝了但授權壞」 | skipif 改三段式：不存在→skip；存在但 import 失敗→fail 並註明授權問題 | Cody R3 |
| 34 | 🟢低 | 文件 | `快速開始.md` 術語對照表 | **3 處與實際不符**（Docu 逐條比對原始碼） | 依原始碼更正，並納入文件↔代碼同步抽樣 | Docu |

---

## 🧭 各成員專項結論

### 一、全流程實走（Rex · SRE）

**通暢度 28/45（62%）— 這是「照 `快速開始.md` 走」的得分，也就是 tkinter 路徑。** 逐環節：讀文件 2、起橋接 4、首屏 3、兩段式 3、失敗路徑 4、取消 3、CLI 2、GUI 3、檢查工具 4。

**同一條路換成網頁測控台，分數會怎麼變**（Rex 補測，能力實測而非推論）：起橋接 4、首屏 3 不變；兩段式與失敗路徑**明顯更好**（digest 綁定、三級風險、四字確認、中文理由全在）；取消與檢查工具同級。但「讀文件」與「找到入口」**直接歸零**——全文零提及 `localhost:8765`，唯一一鍵入口 `start_console.bat` exit 1。**結論：能力更強的路，抵達成本也更高，兩條都不通到底。**

**懶人方便性 2/5**，拆三項：
- 一鍵入口 **1/5**：不能一鍵到底（唯一一鍵入口 `start_console.bat` 壞的；tkinter 的 `.bat` 能開但做不了核心動作）
- 免設定 **2/5**：要記 **3–5 個環境變數**；`ARCGIS_WORKSPACE_ROOT` 沒設直接死，且沒有任何程式會自動設定它
- 免查文件 **2/5**：**4 個隱藏規則**（POST 必帶 `X-ArcGIS-Bridge: 1`、Host 白名單、events 要完整 UUID、`license.key` 兩個不同位置）

**tkinter 路徑的兩個實測體驗缺陷**（Rex 補測）：
- 按「⚓ 先跑範例」→ **UI 凍結 8.317 s** 才返回，整輪示範 15.5 s。tkinter 單執行緒，這段時間視窗不重繪，看起來像當掉。
- 示範結尾印 `=== ALL GREEN ===`，但 `adapter_used=demo_offline`、`preview_path: None`——**全 mock 卻用了最強的通過語彙**，還叫人去看一個不存在的預覽 PNG。

**正面發現**（不客套）：`start_bridge_dev.bat` 的 banner 是全產品最清楚的引導（1.4 s 起好）；失敗路徑的風險分級 + 中文理由 + `rules_version`/`sha256` 留痕是最紮實的部分；`verify_status.py` 有時間戳、有命令、明講「严禁手改宣称」。**「先跑範例」是唯一不需金鑰就能走完的路徑，而且它真的能走完——只是文件把它寫成相反的。**

### 二、新手使用直覺性（Docu · 技術文件師）

**18 個摩擦點**（5 個 P0 級），**20 個術語中 7 個完全沒定義**，其中 3 個（danger／typed confirmation／`approved_by`）是「**有功能但沒文件**」，比純缺定義嚴重。

核心診斷：`快速開始.md` 寫得很仔細，但**寫的是另一個產品**。它的章節順序有兩個依賴倒置（第二步填路徑依賴第三步之二的工作區邊界；必修的工作區邊界排在選修的 LLM 金鑰後面），「第三步之二／之三」的命名本身就是順序失控的證據。

已提供 **12 條具體改寫建議（R1–R12）**，每條都是「原文 → 建議文字」的對照，可直接採用。

### 三、競品對比與定位（Archi · 系統架構師）

**一句話定位**：**ArcMap 10.x 的可稽核 AI 出圖代理——AI 只提議，人簽核，機器才動，事後查得出是誰簽的。**

**三個真實優勢**（皆有機制舉證）：
1. **核准綁定不可變參數指紋**（digest），不是綁定一個按鈕——事後能回答「這筆執行核准的，是不是當時預覽的那組參數」
2. **風險判定可重放**：等級 + 規則版本 + 規則 `sha256` 一起進審計，半年後可還原當時用的是哪一版規則
3. **簽核／審計鏈與引擎解耦**：加第二個引擎不必重寫治理層（但**能力覆蓋不對稱**，見交集三）

**三個真實劣勢**：
1. 綁死 ArcGIS Desktop 10.4.1（ArcMap 終版 10.8.2、Py2.7 已 EOL），且**遷移路徑本身沒有真機驗證**（Pro adapter 只有 unit test）
2. 能力半徑窄且被平台反覆打臉（`add_legend` 不支援、`.xlsx` 被 ArcMap 拒絕 ERROR 000814、`.accdb` 平台沒這格式）；**「換引擎」這條退路接不住**
3. 單機單使用者 + 商用部署未驗收 + 離線授權不能遠端撤銷

**會買**：手上就是 ArcMap 10.x 且短期不換 Pro 的地政／測繪／顧問單位；有內控稽核要求需回答「誰核准了什麼」的組織。
**不會買**：已上 Pro 3.x 的單位（Esri Assistant + GeoAIChat 免費，成本低一個量級）、純研究教學、需要雲端多人協作、圖資不能出內網（LLM 是必要依賴且明確排除 Ollama）。

### 四、可持續維護性（Cody · 代碼審查師）

**判定：需要一次結構性整理。**

不是「可持續」，因為：5 組重複實作完全無護欄（`add_layer` 三份**已經分歧**且測試把分歧固化）；GUI 8 條紅線 0 條有測試且全數違反；真機驗收層（26 檔 / 5,047 行）對 pytest 結構性不可見；沒有「測試全集」的定義；靜態檢查只覆蓋 56%。

也不是「已在失控邊緣」，因為：`src/`（11,627 行）mypy 全綠 + ruff 全綠；300 行規則真的擋住了巨型檔案；有 4 條硬規則做到了「寫下來 + 機械釘住 + 註解解釋」的完整範式；真機限制的因果鏈被完整記錄在註解裡。

**判斷依據一句話**：這個 codebase 的病不是「爛」，是**規則密度高於機械化程度**——寫下來的規則很多（AGENTS.md R1–R8、GUI 8 條紅線、ARCH §11、31 個環境變數），被機械釘住的只有 4 條。剩下全靠人記得，而 `GUI_BACKEND_CONTRACTS.md` 證明了「靠人記得」在 16 天內就會失效。

---

## ✅ 行動清單（按投報率排序）

| # | 行動 | 負責角色 | 緊急度 | 預期完成 |
|---|------|---------|--------|---------|
| 1 | 修 `快速開始.md:149`：把「先跑範例」從「走真實流程、需要金鑰」改成「離線示範，不需金鑰、不碰 ArcGIS」。**投報率最高的一條**——改一行字，就讓新手立刻有東西可以跑 | 文件 | **P0** | 10 分鐘 |
| 2 | 修 `start_console.bat`（改純 ASCII + CRLF），並在 `快速開始.md` 第一步改以網頁測控台為主入口 | 前端／文件 | **P0** | 半天 |
| 3 | 處理「自然語言不影響參數」：接上真正的規劃，或把標籤改成「作業名稱」＋提供參數表單。**不可兩者都不做** | 產品＋後端 | **P0** | 需決策 |
| 4 | 事件日誌改由後端事件 payload 驅動，禁止前端寫死「ArcMap worker 已接手」；事件帶 `runtime_id` | 前端＋後端 | **P0** | 1 天 |
| 5 | 事件改串流寫入（每階段一筆），讓執行期可觀測；或加 `GET /api/runs/<id>` 即時 status | 後端 | **P0** | 1–2 天 |
| 6 | `run_store.py` 補上與 `jobs_store.py:91-96` 同形的 `_backup_before_write` + `restore_from_backup`；重寫 `SUPPORT_MATRIX.md:28` 備份清單為 A／B 兩段並給絕對路徑 | 後端＋文件 | **P0** | 1 天 |
| 7 | 加 `tests/test_add_layer_source_parity.py`（表驅動，三份實作斷言一致） | 測試 | P1 | 半天 |
| 8 | 加 `tests/test_gui_redlines.py`（純 AST 掃描 8 條紅線），**先讓它紅** | 測試 | P1 | 1–2 天 |
| 9 | 定義「測試全集」為一條命令並讓 `verify_status.py` 用它；`--ignore` 改 `--deselect` 且列出排除項 | 測試／SRE | P1 | 1 天 |
| 10 | 統一配置載入器（`.env` / `workspace_root.txt` / OS 環境變數三軌並存）；統一 `license.key` 路徑 | 後端 | P1 | 2 天 |

**明確不要做的事**（Cody 建議，我同意）：
- 不要現在重構 `add_layer` 成單一實作（Py2.7 邊界是真的，強行合併會製造更大風險）
- 不要刪 `gui-redesign/`（投資在那裡）
- 不要廢 300 行規則（改成 400 硬 / 300 警示就好）
- **不要在 `快速開始.md` 補文件之前先改 `start_console.bat`**——兩件事要一起做，否則使用者會被導向一個還是壞的入口

---

## ⚠️ 待完善 / 已知局限

**本次審計的限制（影響結論強度）**

1. **ArcMap 真機路徑全線 NOT_RUN**：`import arcpy` → `RuntimeError: NotInitialized`（授權層，10-26 起）。所有涉及 ArcMap 的體驗（`.mxd` 讀寫、ArcMap worker、Pro adapter）**未被本次實走覆蓋**。Rex 的所有實跑都走 QGIS。
2. **首屏的「真空狀態」無法重現**：`runs.db` 已有 50 筆歷史，且禁止刪檔。目前的「首屏」是「空狀態卡 + 歷史 chip 疊在一起」，這正是 M1 視覺缺陷的成因，但無法判斷「真正乾淨的首屏」是否正常。
3. **tkinter GUI 未逐項點擊**：無 UI 自動化工具，只截到整體畫面（12 張模式卡），未逐按鈕操作。
4. **MCP 路徑未驗**：需 MCP client 與可用 ArcMap 授權，`generate_mcp_config.py` 只驗到 `--help`。
5. **競品資訊部分未查證**：GeoAIChat 的審計欄位、Esri Pro Assistant 的核准機制、QGIS Model Designer 的失敗恢復，均標「未查證」，未做推測。
6. **Docu 未讀 src/**（刻意設計，避免被實作細節污染新手直覺）；他的結論全部來自文件與 UI，因此「GUI 是否真的提供 QGIS 入口」這類問題由主理人以程式碼查證補上。
7. **審查者與被審查專案同源**：四位成員都在同一台機器、同一份 repo 上工作，缺少外部視角。
8. **`start_console.bat` 的亂碼根因標為「推測，未逐位元組證明」**：cp950 解碼原文與 exit 1 是實測，但「`title`／`rem` 的中文被 cp950 兩兩配對後吞掉引號導致行結構崩掉」這條機制**未逐位元組驗證**。
9. **tkinter「開始執行」真實模式的 modal 內容未驗**：無互動環境，會阻塞，只驗到按鈕存在與 `_run_demo` 分支。
10. **`ALL GREEN` 那句是既有行為，本次只記錄未修**：改它要動 `real_flow_gui_main.py` 的輸出文案，屬於產品決策（要不要保留「示範通過」這個語彙），不在本次審計範圍內擅自變更。

**四份報告之間已解決的衝突（記錄備查）**

| 衝突 | 誰對 | 處置 |
|---|---|---|
| 主理人初判「QGIS 只有 buffer」vs Archi「10 個 action」 | **Archi 對** | 主理人漏看 MCP 路徑；經 `qgis_adapter.py:36-49` 驗證，改採雙路徑框架 |
| 簡報說「`gui-redesign/` 未納入 git」 | **Cody 對** | 實際有 48 檔追蹤，只有 `http_io.py` 與 `start_bridge_dev.bat` 未追蹤 |
| 簡報說「realmachine 測試跑不到」 | **Cody 對** | 實際是**確定性失敗**（2 failed），被 `-m "not realmachine"` 遮住 |
| Docu 擔憂「`ARCGIS_TEST_MODE=1` 可能模擬寫入」 | **主理人修正 Docu** | 該鍵已失效（產品碼 0 讀取點），危險性在於「它是死的」 |
| 文件教「設 `workspace_root.txt` 指定工作區根」 | **Rex 對** | 對橋接不成立：`service.py:65-66` 反向覆寫 `ARCGIS_WORKSPACE_ROOT`；文件說法只對 MCP／CLI 有效 |
| Docu v5 初判 F21 為「備份清單寫錯對象」 | **主理人修正 Docu** | 經 `jobs_store.py:25` 驗證 `jobs.db` 確在家目錄，但真正問題是「只寫一套存儲＋只給檔名不給路徑」；v6 再升級為「`runs.db` 完全沒有備份實作」 |
| Docu 一度把 A10 與 F21 併為同一條 P0 | **Docu 自行更正** | 兩者性質不同：A10（PRD 錯誤復原只涵蓋一半）降 P1，F21（回滾備份清單漏存儲）維持 P0。本報告已合併為第 6 條並標明雙面性 |

---

## 📚 數據來源 & 成員產出索引

| 成員 | 角色 | 原始產出要點 |
|---|---|---|
| **Rex** | SRE 工程師 | 24 環節流程表（含耗時、原始錯誤、當下是否知道下一步）、28/45 通暢度評分、2/5 懶人分、27 項問題（4 阻塞 / 5 高 / 8 中 / 5 低 / 5 已知環境）、7 項 NOT_RUN。**補測輪**再交付 4 項：`快速開始.md:149` 反向指引、`ALL GREEN` 誤導、tkinter 凍結 8.317 s、`workspace_root.txt` 對橋接不成立。證據檔在 `.tmp/ux-audit/sre/`（截圖 01–10、`boot_probe2.log`、`cli_run.log`、`tk_demo_run.log`、`tk_widgets.txt`、`probe*.py`） |
| **Docu** | 技術文件師 | 18 摩擦點（5 P0）、9 項文件資訊架構問題、20 術語定義審查、15 錯誤訊息逐條審查、12 條改寫建議（R1–R12，原文→建議文字對照）。**v4–v6 三輪追加**：A10 回滾段全錯（F21）、`快速開始.md:33-35` 順序反了（R14）、術語表 3 處不符；並自行更正 F21 的判定理由與 A10 的嚴重度（P0→P1） |
| **Archi** | 系統架構師 | 6 欄競品對比矩陣（GeoAIChat / Esri Pro Assistant / QGIS 原生 / qgis_mcp / Pro SDK）、3 優勢 3 劣勢、目標客群會買／不會買各 5–6 條、一句話定位 |
| **Cody** | 代碼審查師 | 11 項維護性風險（依機率×代價排序）、300 行壓力表（Top 10 + 行數分佈）、8 組重複實作清單、NOT_RUN 三個誠實數字、7 條文件↔代碼同步抽樣、7 項做得好的地方 |

**主理人另行查證的實作事實**（非成員產出，用以裁決衝突）：
- `qgis_worker.py:40` `_SUPPORTED_TOOLS = frozenset({"buffer"})`
- `qgis_adapter.py:36-49` 10 個 action 表
- `tool_registry.py:53-60` registry 與 worker 一致，只標 buffer 為 qgis_capable
- `server.py:230,280` MCP 審計只記 `status=%s`
- `server.py:133` `def doctor()` 為 MCP 工具，無 CLI 入口
- `risk.py:_rules_fingerprint` danger 四條件：輸出路徑已存在／輸出在工作區外／輸入圖層不存在／專案檔不存在；`warn` 為輸入要素數 > 50,000
- `ARCGIS_TEST_MODE` 產品碼 0 個讀取點
- `real_flow_gui_main.py:_run_demo()` 傳 `background_fn=run_demo_background`，註解自承「離線示範：不碰 ArcGIS、不呼叫 LLM、不消耗 API」→ `快速開始.md:149` 描述相反
- `tk_demo_run.log` 原文：`invoke 返回，耗時 8.317s`、`adapter_used=demo_offline`、`preview_path: None`、`=== ALL GREEN ===`
- `service.py:65-66` `os.environ["ARCGIS_WORKSPACE_ROOT"] = str(self.workspace)`（`stage_workspace()` 固定回 `gui-redesign/bridge/workspace`，反向覆寫）
- `jobs_store.py:91-96` 有 `_backup_before_write` + `restore_from_backup`；`run_store.py` 對 `backup|.bak|copy2` **命中 0 次**
- `jobs_store.py:25` `_DEFAULT_DB_PATH = Path.home()/".arcgis-automation"/"jobs.db"`；實測 `~/.arcgis-automation/jobs.db` 53,248 B、`jobs.db.bak` 53,248 B
- `gui-redesign/bridge/runs.db` 249,856 B（10-29 22:01）；`runs2.db` 45,056 B（10-17 17:07）全專案 **0 引用**
- `.gitignore:5/88/90/93/97` 分別排除 `*.db`、`workspace/`、`bridge/*.log`、`run_specs.json`、`labels.json`

---

## 📎 附錄：`start_console.bat` 失敗原始輸出（cp950 解碼）

```
'��?�?�閬�?具�����?�頛詨��' 不是內部或外部命令、可執行的程式或批次檔。
系統找不到指定的路徑。
Python: can't open file 'C:\Users\Tong\Desktop\Project 2\ArcGIS自動化操控\:': [Errno 22] Invalid argument
'閬��?' 不是內部或外部命令、可執行的程式或批次檔。
系統找不到指定的路徑。
'��?箝���?隞餅??菟??���祈���???pause' 不是內部或外部命令、可執行的程式或批次檔。
```
exit code = 1。同目錄的 `start_bridge.bat`（同樣有中文 title + `chcp 65001`）**正常**。
Rex 的判斷（標為推測，未逐位元組證明）：`.bat` 為 UTF-8 但主控台是 cp950，`chcp 65001` 在第 2 行來不及救；`title` 與 `rem` 的中文被 cp950 兩兩配對後吞掉引號，導致 `cd /d "%~dp0..\..\"` 收尾引號失衡、行結構崩掉，`python` 收到殘缺參數。

---

> 本報告由工程保障團隊 AI 協作生成（四位成員獨立作業，資訊一律經主理人中轉，無成員互相直連）。
> 所有「通過」結論均綁定命令與原始輸出；未取得證據者一律標 NOT_RUN，未以推測替代。
> 關鍵決策請由人類工程負責人複核。
