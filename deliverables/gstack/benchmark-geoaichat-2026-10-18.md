# GeoAIChat 借鑑基準報告 · 2026-10-18

> 命題：https://www.geoaichat.cn/features 參考此項目功能，能否參考借鑑其操作方式、執行頁面、與 ArcMap 交互使用方式，改善本專案。
> 方法：軟工坊四方協作（investigator 差距分析 → product 路線圖 → security 審計護欄 → designer 交互設計）→ 我合成裁決 → 落地 → 驗證。
> 結論（一句話）：**借「地圖感知 / run→範本 / 風險呈現層」三項 P0 能力，並先補七道安全護盾；兩項否決、兩項 P2 觀察。**

---

## 1. GeoAIChat 九項能力 × 本專案裁決

| # | GeoAIChat 能力 | 本專案現狀（證據） | 裁決 | 落地形態 |
|---|---|---|---|---|
| ① | 工具齊全（15 工具 + arcpy_help + run_arcpy） | 現有 buffer 主鏈 + MCP 9 工具 | P2 觀察 | 不擴張，工具半徑由 AGENTS.md 紅線鎖死 |
| ② | 地圖感知（圖層/字段/要素數/CRS、重複數據源） | read_state 僅回名稱（scripts.py:79-94）；list_layers_detailed 有 data_source 無要素數 | **✅ P0 已落地** | `GET /api/mapstate`：真機取樣（每層 GetCount + Describe SRS）、basename 化、重複數據源分組、TTL 60s、降級不拋 |
| ③ | 一鍵做 Skill（成功 run → 可復用） | 無 | **✅ P0 已落地** | `GET/POST /api/templates`：成功 run「存為範本」→ steps 由服務端從 run_specs 側表重建（防串改）；純資料契約拒程式化字串 |
| ④ | 操作錄製 | 無 | ❌ 否決 | 錄製即落腳本，與「禁任意 ArcPy」紅線衝突；範本（③）已覆蓋復用訴求 |
| ⑤ | 多步自動執行（實時反饋 + 出錯回退） | 事件流齊（Progress/Result/Error）但彙總粒度 | P1 局部 | 現有事件流不返工；後端逐步事件就緒後前端 stepCards 自動變多卡（本次已按多步結構寫） |
| ⑥ | 上傳文件自動建庫 | 無 | P2 | 建庫是高風險寫操作，需分階段准入（C5） |
| ⑦ | 三層安全（風險警告 / 危險+受影響圖層 / 審計） | 核准閘可被單請求繞過（F-001） | **✅ P0 已落地** | 風險分級 info/warn/danger + 受影響輸入輸出 + 規則指紋；danger 兩段式 typed confirmation；審計閉環 |
| ⑧ | MCP 工具協議（client + 搜索） | 本專案自身是 MCP server | ❌ 否決 | 反向做 client 擴大攻擊面且無用戶場景（C6） |
| ⑨ | AI 知識庫 | 無 | P1 推遲 | 先例庫/FAQ 可後置（C8） |

## 2. 安全護盾（動工前置條件，全部落地）

來源：`deliverables/gstack/raw/security-audit-2026-10-18.md`（9 項發現 + 8 項候選判定）。

| 護欄 | 內容 | 驗證 |
|---|---|---|
| G-A1 | 兩段式執行：execute 必帶先前 plan/preview 的 digest，arguments 逐字相同；單請求自動核准拆除 | 無 digest→400；篡改 distance→`preview_digest does not match any pending preview` 400 |
| G-A2 | approved_by 非空 + danger 級 `approve_text=="確認執行"` | 空 approver→400；danger 無確認→400（攜帶 risk+confirm_text）；有確認→accepted→下游 OUTPUT_EXISTS failed（縱深防禦） |
| G-A3 | Host 白名單 + POST 自訂頭 `X-ArcGIS-Bridge: 1` | 壞 Host→403；缺頭→403 |
| G-A4 | /api/reveal 工作區邊界（Path.parents 判定） | 界外→403，界內→200 |
| G-A5 | 請求體 ≤1MB | 超限→413 |
| G-A6 | 靜態包含判斷 → Path.parents | 代碼審查（http_api.py `static_root in target.parents`） |
| G-A8 | 審計閉環：plan/execute 記 digest/approved_by/風險等級/規則版本/規則 sha256 | bridge_audit.log 逐條核對 |
| C1 | mxd 路徑只認環境變數/固定種子，拒 dataSource 注入 | codegen 只走 ARCGIS_MAPSTATE_MXD/SEED_MXD |
| C3 | run→範本 steps 服務端重建，客戶端 steps 丟棄 | templates run_id 分支僅取 run_specs |
| C4 | 範本落 workspace/templates/templates.json | TEMPLATES_PATH 固定 |

## 3. 架構實現（gui-redesign/bridge/，全部 ≤300 行）

```
service.py    286 業務層：plan/execute_async（digest 門+typed confirm）/templates_save/mapstate
http_api.py   243 HTTP 層：護欄閘 + 路由（plan/execute/mapstate/templates/reveal…）
probes.py     299 真機探針：MapStateProbe（TTL/降級/截斷）+ normalize_layers 純函式
templates.py  182 純資料契約 + 原子存儲（cap 50，reload 重校驗）
store_meta.py 101 標籤/規格側表/審計（2MB 輪轉）
risk.py        99 風險分級純函式（rules_version + rules_sha256）
jobs.py        52 stage_workspace / default_job / stringify
```

核心鏈（src/ 同步改動 171 行，全測試綠燈）：
`POST /api/plan` → orchestrator.preview 存 `_pending[digest]` → 人工確認 → `POST /api/execute{arguments, preview_digest, approved_by, approve_text?}` → submit 比對 digest+arguments → durable run（accepted）→ 執行緒 `run_plan` → 真機 ArcMap Py2.7 子行程（run_in_arcmap）。

前端 API 契約（已冒煙驗證，設計師按此實現）：
- POST 一律帶 `X-ArcGIS-Bridge: 1`
- plan → `{digest, arguments, risk{level,reasons,affected_inputs[basename],affected_outputs, rules_version, rules_sha256}, label}`
- execute → `{run_id, status:"accepted", digest, risk}`；danger 缺確認 → 400 `{error, risk, confirm_text:"確認執行"}`
- mapstate → `{status, sampled_at, mxd, data_frames[], totals{layers,features,duplicates}, srs{wkid}, layers[{name,kind,feature_count,srs_wkid,source,warning}], truncated, cache_age_s}`
- templates：`{run_id,name}`（steps 服務端重建）或 `{name,trigger,agent,steps,job}`（手動）

## 4. 驗證結果

### 4.1 真機冒煙（對活橋 :8765，ArcMap 10.4.1）16/16 通過

1. GET /api/environment → 200 arcpy 10.4.1 ArcInfo 真機就緒
2. 壞 Host → 403（G-A3）
3. POST /api/plan 缺自訂頭 → 403（G-A3）
4. POST /api/plan → 200 digest+risk(rules_sha256)+arguments
5. execute 無 digest → 400（G-A1）
6. execute 空 approved_by → 400（G-A2）
7. happy path plan→execute → accepted → **真機 succeeded**（buffer_output_094921_152.shp 全套 sidecar 落盤）
8. 篡改 distance 攜真 digest → 400 digest mismatch（G-A1）
9. danger（輸出已存在）無確認 → 400 攜 risk+confirm_text（G-A2）
10. danger 帶「確認執行」→ accepted → 下游真機閘門 `OUTPUT_EXISTS` failed（縱深防禦）
11. reveal 界外 → 403；界內 → 200（G-A4）
12. GET /api/mapstate → 真機取樣 2 圖層/4 要素/EPSG:4326，cache_age_s=0
13. POST /api/templates {run_id} → 服務端重建 steps 落盤（C3）
14. GET /api/templates → 200 結構完整
15. bridge_audit.log → plan/execute 全欄位閉環（G-A8）
16. agent 直調鏈 /api/preview→/api/execute → 真機 succeeded（DESIGN_NOTES 記載的 agent 契約恢復可用）

### 4.2 回歸 + 新增單測

- 全量回歸（Py3.9 pytest，tests/ + arcmap_mcp_server/tests）：**1038 passed, 4 skipped, 0 failed**（GUI 化與前端修復後復跑）
- 新增 `tests/test_bridge_risk.py`(121 行) / `test_bridge_templates.py`(133) / `test_bridge_probes.py`(122)：**44 passed**（風險分級/純資料契約拒 12 類程式化字串/快照正規化 basename 不外洩）
- tools 更新到兩段式 API：probe_cancel_chain.py 實跑通過（兩段啟動、取消事件鏈 RunAccepted→CancelAcknowledged→Cleanup→RunFinished 完整收斂）

### 4.3 前端改造（designer 實現，1465→1971 行）與 QA

**實現方式**：只改 `gui-redesign/final/arcgis-console.html`——`consoleCore()`（原名 consoleApp，0 邏輯改動）+ 新增 `consoleExtras()`（~205 行）+ `Object.assign` 組裝；CSS ~115 行（全部沿用現有變量零新色相）、HTML ~185 行（map-strip 常駐條+430px 圖層面板掛 header 後、compose 上方風險盤、awaiting 卡風險三行、editor-head 範本下拉、抽屣範本表單、awaiting 步驟表→步驟卡）。核心 8 處最小補丁：connectBridge 末尾掛 loadTemplates+startMapPolling；compose dispatch→dispatchChecked（兩段式）；runManual 解除 bridgeMode 禁用改走 Manual→Buffer 適配器；openOutput/dispatch/cancel 補 X-ArcGIS-Bridge:1；saveTemplate 共用範本 store；useTemplate 真載入。

**designer 真機實測（playwright，全流程 0 JS console 錯誤）**：
1. 地圖感知：常駐條 blank_seed.mxd·圖層2·要素4·CRS 4326·快取 Ns；面板列出 TRACE_~1/audit_points_ascii 真實圖層行；手動刷新正常。
2. info 級全鏈：dispatchChecked→plan（帶頭）→風險盤→單擊核准→execute→**真機 succeeded**（buffer_output_102014_042.shp，15.2s）。
3. run→範本：抽屣「存為範本」POST {run_id,name}→服務端重建 steps→手動工作流下拉載入編輯器，參數正確還原。
4. danger 兩級確認：送 output=既有 trace_points3.shp→plan 回 danger→首擊僅武裝（核准者+確認文字輸入）→錯誤確認文字被攔截、關閉不執行。
5. demo 六態回歸正常；地圖條/風險盤 demo 自動隱藏。截圖 6 張於 `gui-redesign/final/shots/live-v2/`。

**已知偏離（如實記錄）**：
- 新增 ~506 行超設計文檔 ≤300 預算（單檔風格下圖層行/風險盤/表單偏長）——壓縮列 optional 下一步。
- danger 最終 execute 未點擊（避免覆寫測試夾具），只驗到武裝態+攔截；服務端 400 契約由 curl 冒煙第 9/10 項覆蓋。
- editor-head「存為範本」為即存（自動命名）；抽屣入口有完整表單。
- 設計師自記兩個 Alpine 坑（已修並回歸）：Object.assign 會把 getter 凍成靜態快照→extras 派生值必須寫方法；x-show 不阻止內部求值→隱藏容器 null 訪問要方法防護。

**復核發現並修正的缺陷**：
1. `dispatchReal`（line 1617）仍打 preview-only 的 `/api/dispatch`，bridge 模式 retry/rerun/dispatch 三分支會假稱「已受理」但不建 run（toast 撒謊）。designer 已將三分支改走 `dispatchChecked`（兩段式）、dispatchReal 降級為委託；designer 回復時撞 500 基礎設施故障但編輯已落盤，**由我親自復驗**（`tools/verify_v2_fix.js`）：再跑一次→彈風險盤→核准→新 planDigest 不同→run B 新建並 succeeded，全鏈 ALL PASS、0 JS 錯誤。
2. **頁面裁切**：line 16 原寫死 `html,body{width:1280px;height:800px}` + overflow:hidden，視窗小於 1280 即被切。改響應式 `100%/100vh + min 1080×680`，三視口（1280×720/1366×768/1920×1080）實測 0 JS 錯誤、compose 輸入框完整可見、無橫向滾動。

**桌面 GUI 化（用戶要求「GUI 呈現而非 localhost」）**：
- 新增 `gui-redesign/bridge/run_console_gui.py`（119 行）：偵測埠 8765 已有橋接則復用、否則以子行程拉起；等 `/api/environment` 就緒（≤90s 真機冷探測）；**pywebview + Edge WebView2 原生視窗**（1560×980，標題「ArcGIS 自動化 · 真機聯動測控台」，無瀏覽器器chrome、無需輸入 localhost）；關窗即停橋接；pywebview 不可用時降級預設瀏覽器。
- 新增 `gui-redesign/bridge/start_console.bat`：雙擊一鍵啟動（venv python -u）。
- 已實彈驗證：msedgewebview2 進程駐留、原生窗口正常拉起。

**QA 獨立復驗**：修正復驗（上述 verify_v2_fix.js）+ 全量回歸（見 4.2，GUI 化後復跑中）。

## 5. 交付物清單

| 文件 | 內容 |
|---|---|
| `deliverables/gstack/raw/investigator-gapanalysis-2026-10-18.md` | 九項能力 vs 現狀差距（file:line 證據） |
| `deliverables/gstack/raw/product-roadmap-2026-10-18.md` | 借鑑裁決與 P0 排序 |
| `deliverables/gstack/raw/designer-console-upgrade-2026-10-18.md` | 四項交互改善設計（map-strip/risk-tray/範本三入口/stepCards） |
| `deliverables/gstack/prototype/console-upgrade-map-risk-templates-steps.html` | 交互原型 |
| `deliverables/gstack/raw/security-audit-2026-10-18.md` | 安全審計：9 發現 + 8 候選判定 + 護欄規範 |
| `gui-redesign/bridge/{service,http_api,probes,templates,store_meta,jobs,risk}.py` | 護盾 + 三能力實現（合計 ≤300 行/檔） |
| `tests/test_bridge_{risk,templates,probes}.py` | 新增單測（44 例） |
| `gui-redesign/final/arcgis-console.html` | 前端改造 v2（1971→1952 行：map-strip/risk-tray/範本/stepCards/兩段式）+ 響應式修復 |
| `gui-redesign/bridge/run_console_gui.py` + `start_console.bat` | **桌面 GUI 啟動器**（WebView2 原生窗口，雙擊即用） |
| `tests/test_bridge_{risk,templates,probes}.py` | 新增單測（44 例） |
| `gui-redesign/bridge/tools/verify_v2_fix.js`、`verify_responsive.js` | 修復復驗與響應式驗證腳本 |

## 6. 使用方式（2026-10-18 重設計後）

**桌面 GUI（推薦，無需瀏覽器）**：雙擊 `gui-redesign\bridge\start_console.bat` → 原生窗口「ArcGIS 自動化 · 真機聯動測控台」（WebView2 渲染）→ 關窗即停橋接。埠 8765 已有橋接在跑時直接復用。

**瀏覽器模式（除錯/培訓）**：先跑 `start_bridge.bat`，再開 http://localhost:8765/?bridge=1（真機聯動）；六態演示另開 `?state=running|approval|failed|cancelled|idle|manual`（`?state=` 永遠優先，不被埠偵測覆蓋）。

**操作流程（自然語言工作區）**：
1. 佇列空時中央出現 hero 卡「開始一次作業」——點範例指令膠囊（如 `trace_points3 100m 緩衝，輸出到 projects.gdb`）即填入底部輸入框；或直接鍵入作業描述，Enter 送出。
2. 彈出風險確認模態卡：等級徽章（信息/警告/危險）、受影響輸入與要素數、輸出路徑（已存在會標紅）、判定原因、規範 hash。info/warn 按「核准執行」；danger 先按「檢視風險並確認」→ 填核准者 + 輸入「確認執行」→ 再按「確認執行」；「退回修改」關閉不改任何資料（plan 零副作用）。
3. 真機執行：流帶 01 登記→05 收尾即時推進，焦點面板顯示步驟/進度/階段，右側抽屜隨選中 run 顯示指令、步驟卡、事件日誌。
4. 收尾後抽屜可「查看輸出」（在檔案總管定位）、「再跑一次」（重走兩段式鏈，不假受理）、「存為範本」（步驟由服務端從 run 規格重建）。
5. 頂欄 MAP 段隨時看地圖感知（mxd/圖層/要素/CRS/重複數據源），點擊展開圖層清單；核准門待處理數常駐頂欄。

**手動工作流**：步驟編輯器維護 Buffer 參數（in_features/out_feature_class/buffer_distance）→「執行此工作流」同樣走 plan→風險盤→核准後下發真機。

**agent 直調**：`POST /api/plan` → `POST /api/execute{arguments, preview_digest, approved_by, danger 加 approve_text:"確認執行"}`（文檔見 run_bridge.py 頂部）。

## 7. 後續路線圖

- **P1**：逐步事件接入真機 GP（多步 stepCards 自動生效）；AI 知識庫/先例庫（C8）。
- **P2**：上傳建庫分階段准入（C5）；工具半徑評估（①）。
- **已否決**：操作錄製（④）、MCP client（⑥⑧ 部分）——與紅線衝突或無場景。

---

## 8. UI 重設計與性能修復（2026-10-18 晚輪，用戶反饋「UI效果不理想，再重新設計」）

**重設計**（設計師執行 A–J，lead 規格 + 獨立復核）：`gui-redesign/final/arcgis-console.html`（1952→2058 行，舊版存 `arcgis-console.v2-backup.html`）。
- 設計系統：三級面板（--panel/2/3）、柔邊框（--border-soft）、語義色（green #4CC38A / red #E85C5C / blue #5E9BD6 + *-soft）、10/8/6px 圓角、三級陰影；琥珀品牌主色不變。
- 結構：signal-band + map-strip 合併為 50px 單列頂欄（MAP 段內嵌可點，runtime/arcpy meter 僅演示模式顯示）；idle 態升級 520px hero 卡（2 個範例指令膠囊，點擊填入並聚焦輸入框）；風險盤 → 居中模態卡（580px，等級 3px 頂邊框、受影響輸入/輸出路徑/原因/核准者/digest 層級清晰）；compose 加高 + focus-within 琥珀環 +「⏎ 送出」提示；event log 170px 可滾；抽屜空態；手動表頭 run-on 長句改徽章。
- Bug 修復：`?state=` 演示參數永遠優先於埠偵測（舊：8765 埠上演示狀態被忽略）；「正在連接」toast 經實測為 2.9s 正常自動消失（此前的「卡死」為截圖時窗誤判）。
- 幾何與綁定零破壞：chip 144px / focus-run 300px / axis top:496px / .band relative / x-ref focusPanel / 全部 x-show/x-if/@click 綁定與審計腳本依賴的 class 保留；JS 僅兩處允許改動。

**性能修復**：`/api/runs` 4.3–6.3s → **0.14–0.17s**（~35×）。根因：bridge `list_runs` 對 50 個 run 逐個 `replay_events()`，Windows 上每次 SQLite 連接 ≈35ms → 每請求 51 次連接。修法：`run_store.py` 新增 `replay_events_many()`（一條 IN 查詢一次連接），`service.py list_runs` 改批量。測試：run_store 15 + bridge 44 全過。遺留：/api/mapstate 冷探測 ~11.5s（真機 Python2.7 子行程，TTL 60s 緩存兜底）。

**驗證**：獨立腳本 `tools/verify_redesign.js` 23/23 ALL PASS（幾何複核/模態開關/hero 範例/demo 修復/空態/0 pageerror）；官方回歸 `verify_v2_fix.js` ALL PASS（真機 run A 79127d72、run B 92ab32b8 succeeded，再跑一次彈風險盤復驗）；`verify_responsive.js` 三視窗 0 錯誤。對比截圖：`gui-redesign/final/shots/audit-20261018/`（重設計前 7 張）vs `shots/audit-redesign-20261018/`（重設計後 7 張）。

---

## 9. 淺色主題切換（2026-10-18，用戶「頁面以淺色為主」）

純 CSS 改造（`gui-redesign/final/arcgis-console.html`，`<script>` 零改動，幾何/綁定/鉤子全保留）；深色版備份 `final/arcgis-console.v3-dark-backup.html`。
- 令牌：畫布 --bg:#F4F6F9，面板白/--panel-2:#EEF1F5/--panel-3:#E4E9F0，邊框 --line:#E3E8EE/--line-strong:#CBD3DC，正文 --text:#1B2432；層級改「白面板+灰畫布+1px 邊+柔和灰陰影」（--sh-1/2/3 = rgba(16,24,40,.06/.10/.16)）。
- 語義色雙階：fill/LED 鮮明階（green #33A06B / red #D6544E / blue #4A90D9），文字/邊框深階（*-ink：#1E7A4F / #B3261E / #2B6CB0 / 琥珀 #8A5E00）；品牌主色 --amber #E8A33D 不變（僅填充/LED/進度條）。
- 硬編深色清零：SVG 進度條（底軌 #E3E8EE、刻度 #CBD3DC、wave #FFFFFF）、toast 白底深字、hero 白卡、chip.ok/fail/queue 淺色邊框、axis/evmark 標籤深色化、滾動條 thumb #CBD3DC、模態遮罩 rgba(23,32,45,.40)；殘留 #14171A/#121518 均為品牌按鈕深色墨（合法）。
- 驗收（team lead 獨立複核）：`tools/verify_light.js` 24/24 ALL PASS——WCAG 對比度正文 14.4:1（AAA）、次要 7.0:1（AA），頂欄/抽屣/compose/chip/logs/地圖面板/風險卡 computed 全白，chip 144px / axis 496px 幾何複核，demo/hero/模態 0 pageerror；官方迴歸 verify_v2_fix.js ALL PASS（真機 run e59acccc + f8dbddc8 succeeded）、verify_responsive.js 三視窗 0 錯誤。截圖：`gui-redesign/final/shots/audit-light-lead-20261018/`（5 張）。
