# 安全審計報告：GeoAIChat 能力借鑑動工前把關

## Meta
- 審計模式：Comprehensive（發布前深度掃描覆蓋借用候選）
- 日期：2026-10-18
- 執行者：gstack-security-officer（OWASP Top 10 + STRIDE，靜態主動驗證）
- 範圍：bridge/http_api.py、bridge/service.py、arcmap_mcp_server/*、src/arcgis_automation/*（tool_registry、execution_service、buffer_orchestrator、run_store、jobs_store、workflow/executor、workspace_paths、worker_process、arcmap_buffer_worker）、workflow_server.py、gui-redesign/final/arcgis-console.html、.gitignore/.env（僅鍵名）
- 基準：AGENTS.md 執行原則 6 條 + GUI_BACKEND_CONTRACTS.md §3 紅線
- 方法：只讀審計；未啟動任何服務、未執行 ArcPy；路徑繞過邏輯以 pathlib 模擬重現；未呼叫任何外部 LLM API

## Executive Summary

現有系統的「受控執行」骨架（digest 鏈、workspace 邊界 fail-closed、worker 環境淨化、agent 審計鏈）品質良好；但橋接層把 preview→核准閘門自己做掉了——`/api/execute` 在單一 HTTP 請求內自動完成 preview+submit 且 approved_by 預設 "operator"（F-001），加上服務零認證且無 Host 白名單（F-003），意味着「人工確認」目前在橋接路徑上不存在、在本機任何進程面前也不存在。借鑑候選總判定：3 項護欄放行（C1/C2/C3+C7）、1 項無條件放行（C4）、1 項分階段（C5）、2 項否決/推遲（C6/C8）。最高優先修復：F-001/F-002 核准語義、F-003 綁定與 CSRF 防護——這兩項不修，C2（風險等級確認）只是裝飾。

---

## 一、現狀安全態勢（發現 F-001 ~ F-009）

### F-001 `/api/execute` 自動核准：人工確認環節被消除 [Critical, conf 10]
- 位置：`gui-redesign/bridge/service.py:159-181`（execute_async）、`gui-redesign/bridge/http_api.py:89-97`
- 證據：`execute_async` 在同一函式內 `orchestrator.preview(arguments)["digest"]` 緊接 `orchestrator.submit(arguments, approved_by, digest)`；`http_api.py:92`：`approved_by = body.get("approved_by") or "operator"`。
- 機制分析：`buffer_orchestrator.submit()` 確實強制 digest 必須存在 `_pending`（未預覽不可執行），`execution_service.accept()` 也核對 digest==command_digest。機械三閘門在，但 digest 由同一個請求自己產生、自己消費，人沒有被插入迴圈。
- 違反：AGENTS.md #1（read_state→預覽→人工確認才能寫入）；GUI_BACKEND_CONTRACTS §3 第 7 條（繞過 preview/approval 直接觸發執行）。
- 可利用性：任何能 POST 127.0.0.1:8765 的本機進程（含被釣魚瀏覽器，見 F-003）可無確認觸發真機 Buffer 作業，ArcMap 會被實際拉起。參數受 registry（僅 buffer 工具）與 workspace 邊界約束，故不構成任意 ArcPy，但確實未經授權佔用真機、產生寫入。
- 復現（靜態）：POST /api/execute body `{"arguments":{"input_layer":...,"output_path":...,"distance":{...}}}` → 200 `{"run_id":...,"status":"accepted"}`，全程無任何人類互動（GUI 前端本身不呼叫此端點，只呼叫 /api/dispatch——`arcgis-console.html:1380`）。

### F-002 `/api/tool/commit` 由客戶端自證核准 [High, conf 9]
- 位置：`workflow_server.py:189-227`、`src/arcgis_automation/application_service.py:94-106`
- 證據：`commit_tool` 僅校驗 `approval.approved`（客戶端 JSON 欄位）+ token/digest 一致性；核准者身份、核准時間無人為證據。`workflow_server.py:54`：token 預設空=不啟用認證；第 64 行 token 比對用 `!=` 非 constant-time。
- 可利用性：本機任意進程閉環 preview→commit（approved=true 自填）。ARCGIS_USE_REAL_MCP=1 搭配無 token 時，5555 埠等於無認證執行真 MCP。

### F-003 橋接服務零認證 + 無 Host 白名單（DNS rebinding/CSRF 面）[High, conf 9]
- 位置：`gui-redesign/bridge/http_api.py:128-146`（main 綁定 `("127.0.0.1", PORT)`，無 token/Host 檢查/CORS 策略）
- 證據/推理：127.0.0.1 只擋網絡側；不擋 (a) 本機其他進程 (b) 瀏覽器跨源——純 JSON POST 屬 simple request 不觸發預檢，無 CORS 頭也照樣執行副作用（響應讀不到但作業已下發）；(c) DNS rebinding：無 Host 白名單時攻擊者可把惡意域重綁定到 127.0.0.1 從而使 GET 響應（/api/runs 含完整事件、/api/diagnostics 含內部狀態）可被跨源讀取。
- OWASP：A01/A05/A07；STRIDE：I（經 rebinding 的資訊外洩）、T（未授權觸發）。

### F-004 `/api/reveal` 任意路徑存在性探針 [Medium, conf 9]
- 位置：`http_api.py:108-125`。僅 `os.path.exists(target)` 後 `explorer /select,` 打開任意路徑。
- 濫用：檔案存在性枚舉 oracle（配合 F-003 可遠端判定任意路徑存在與否）+ explorer 彈窗騷擾 + 打開任意資料夾洩漏目錄名。與 AGENTS.md「所有輸出路徑限制在工作區」直接衝突。
- 復現（靜態）：POST /api/reveal `{"path":"C://Windows//System32//cmd.exe"}` → 200 `{"ok":true}`（本機實測此檔存在；程式碼無任何 workspace 邊界呼叫）。

### F-005 請求體無上限 + 執行緒無界 [Medium, conf 8]
- 位置：`http_api.py:35-39`（`_read_json` 直接 `self.rfile.read(length)`，length 來自不可信 Content-Length）、`:131`（ThreadingHTTPServer 每連線一執行緒）。
- 對照：workflow_server.py:49 有 `MAX_CONTENT_LENGTH = 16MB`——橋接沒有對等控制。本機 DoS（記憶體/執行緒耗盡），ThreadingHTTPServer 無併發上限。

### F-006 靜態服務前綴比對姐妹目錄繞過 [Low, conf 9，已模擬重現]
- 位置：`http_api.py:41-45`：`str(target).startswith(str(static_root.resolve()))`。
- 重現（pathlib 模擬）：`GET /vendor/../../final-secret/leak.txt` → ALLOWED（`gui-redesign/final-secret` 為 `gui-redesign/final` 的字首同族目錄即通過）。當前 `gui-redesign/` 下無 `final*` 兄弟目錄故暫不可利用，C1 上線前必須修（屆時靜態根旁就是新資產）。
- 附註：另缺安全響應頭（CSP 等）；前端已 grep 確認無 innerHTML/x-html 使用（Alpine x-text），此點良好。

### F-007 `/api/diagnostics` 未認證暴露內部狀態 [Low, conf 8]
- 位置：`http_api.py:71-73`。回傳鎖狀態、佇列、最近例外。GUI 不消費（docstring 自述），但 DNS rebinding 下可被跨源讀取，暴露執行緒/鎖/孤兒回收細節。建議 Host 白名單或只留本機控制台用。

### F-008 橋接路徑審計缺角色與阻擋原因 [Low, conf 7]
- AGENTS.md #10 要求的「規範 hash、角色、結果與阻擋原因」在 MCP workflow 路徑完整落地（`workflow/executor.py:199-213`：role/policy_sha256/input_sha256/success/blocked，落 jobs.db）。橋接路徑只有 plan_digest+approved_by（run_store.runs），被拒的 preview/dispatch（邊界錯誤）不留任何審計記錄——事後無法回答「誰在何時被擋了什麼」。

### F-009 清理項 [Info, conf 9]
- 專案根存在 `%SystemDrive%/ProgramData/` 垃圾目錄（疑似部署腳本未展開變數），建議刪除。
- 機密衛生良好：`.env`（含 LLM_API_KEY）已被 .gitignore:1 覆蓋、git 未追蹤（`git check-ignore`/`git ls-files --error-unmatch` 雙重實證）；runner/worker 子行程環境淨化到位（`runner.py:203-249` 黑名單+樣式攔 SECRET/TOKEN/LICENSE；`worker_protocol.sanitized_worker_environment`）。未在原始碼發現硬編碼金鑰。

**現有優點（如實記錄）**：workspace_paths.py 的 normcase+realpath 包含判斷與 fail-closed 設計正確；模板 codegen 全走 `_safe_repr`（json.dumps）嵌入，無字串拼接注入面；arcmap_buffer_worker 在任何 arcpy 呼叫前做邊界檢查；文檔驅動的修復紀律（KF-*）顯示團隊有真實安全閉環文化。

---

## 二、借鑑候選逐項判定

### C1 地圖感知面板（新端點 /api/mapstate）——帶護欄放行
- 依據：資料源自既有 `read_state`/`list_layers_detailed`（`server.py:152-180`，已有 `_guard_workspace_boundary`），唯讀、不新增寫入面；但回應含圖層名、資料來源絕對路徑、欄位、CRS——等同工作區結構地圖，初次落入「無認證本機服務」語境即是新的外洩面（F-003/F-006 的放大鏡）。
- OWASP：A01/A05；STRIDE：I。
- 必須落地的護欄：
  1. 回應脫敏：絕對路徑一律轉 workspace 相對路徑；遮罩使用者目錄（`C:/Users/<name>` → `~/`）；CRS 只回 wkid/WKT 名稱不回完整 WKT；欄名/圖層名走白名單字元集（去路徑分隔符、控制字元）。
  2. 必須帶預算上限（對齊 Q4 DataProfile 的 budget/degradation 語意），圖層/欄位超限只回摘要+計數，不回全量。
  3. 與全服務共用新的 Host 白名單（見 G-A3）/api/mapstate 不得豁免；GET 也納入同源檢查。
  4. 審計：寫入 run_store 一條查詢事件（actor=console, run_id=null 語意）或至少結構化 access log，滿足 AGENTS.md #10 的事後可追。
  5. 上限：單次回應 ≤ 256KB，超過截斷並標記 truncated=true（不靜默截斷，沿用 Q4 精神）。

### C2 風險等級確認（強化 preview→execute 確認）——帶護欄放行（動工第一優先）
- 依據：正確方向——把「覆寫已存在輸出=危險」等規則搬到服務端。AGENTS.md #1、GUI_BACKEND_CONTRACTS C4（OUTPUT_EXISTS/APPROVAL_MISSING/DIGEST_MISMATCH 失敗碼已存在）本來就要求它。但若 F-001/F-002 不修，風險徽標只是 UI 裝飾：攻擊者直接打 /api/execute 即可繞過整個確認語義。
- OWASP：A04/A08；STRIDE：T（提高篡改门槛）。
- 必須落地的護欄（判定邏輯防繞過是核心）：
  1. 風險等級在服務端計算（`orchestrator.preview()` 回傳 `risk_level` + `risk_flags[]` + `affected_paths[]` + `destructive: bool`），前端只渲染；客戶端任何風險欄位一律忽略（不信任入參裡的 risk）。
  2. **核准閘門先修**（G-A1/G-A2）：/api/execute 不接受「同請求自產 digest」；必須帶先前 /api/preview 返回的 digest，且 approved_by 非空（刪除預設 "operator"）；high/destructive 風險必須附 typed confirmation（重新輸出名稱或 "CONFIRM"），服務端比對。
  3. 規則本身版本化：風險規則清單（檔案/常數）+ sha256 記入審計，改規則=改版本號，回放時可解釋當時依據。
  4. 繞過面殘留檢查：/api/dispatch（固定預設任務）屬低風險唯一定義，仍要顯示風險標；未來任何新工具進來必須過同一 preview 鏈，禁止新增「便利直執行」端點（現有 /api/dispatch、/api/execute 的自動核准寫法列為反面模式）。
  5. 審計：approved_by + digest + risk_level + risk_flags 進 run_store.runs/事件（AGENTS.md #10 的 role 欄位由 "operator"→ 帶身份的字串，空即拒）。

### C3 運行記錄→工作流模板——帶護欄放行
- 注入面分析（重點）：模板從 run 事件提取「步驟+參數」→ 若模板可攜任意 arguments 且未來 registry 放開更多工具，污染模板=越權執行任意已注冊工具（邊界政策仍限檔路徑，故不到任意 ArcPy，但破壞「受控」語義）；若有人提議把模板做成「可存 ArcPy 碼」——直接觸發 AGENTS.md #7（預設禁止任意 ArcPy 代碼），本審計否決該形態。
- OWASP：A08（完整性）/A03（若模板轉碼）；STRIDE：T。
- 必須落地的護欄：
  1. 模板格式=純資料 JSON：`{template_id, schema_version, extracted_from_run, steps:[{tool_id, arguments, risk_level_snapshot}], content_sha256}`；禁止任何可執行字串欄位（碼/表達式單獨立項評估，且默認禁）。
  2. 落盤位置固定 `workspace/templates/`（workspace 邊界內）；檔名由 template_id 衍生（不用使用者輸入）；一次寫入不可變（immutable），更新=新檔+新 id。
  3. 提取時正規化：arguments 帶的絕對路徑一律轉 workspace 相對（復原時再拼回）；剝離事件中的 stderr/stdout/raw_error 等非契約欄位。
  4. 載入時重驗證：走 `validate_tool_call`（並見 G-A7 嚴格 schema：拒絕未定義欄位/型別不符），sha256 與檔案內容比對，不符即拒；執行前仍走完整 preview→風險→人工→digest 鏈（G-A1），無捷徑端點。
  5. 審計：模板 content_sha256 + extracted_from_run + 執行者 + 結果落 jobs.db agent_audits（MCP 路徑）或 run_store（橋接路徑）。

### C4 每步實時反饋——放行（無新增面）
- 純前端消費既有 /api/runs 事件（數據已在 run_store）。不新增端點=不擴大攻擊面。
- 附帶要求：渲染只用 x-text/textContent（現狀已如此，保持）；不把事件內容拼 innerHTML；事件中的圖層名/路徑按不可信內容轉義（未來若引入富文本渲染需重審）。

### C5 上傳文件自動建庫——分階段：解析+preview 可護欄放行；「自動建庫執行」否決
- 風險類：Excel/Word 解析庫（zip bomb/超大表/畸形 OOXML/公式注入 CSV——已有 `xy_table_prep.py` 的 openpyxl 路徑，良好先例）；內容驅動 ArcPy 操作=注入面（欄位名→where 子句/計算表達式→既有 `_validate_where_clause`/`_validate_calc_expression` 是現成護欄可復用）；上傳端點本身（multipart）是全新寫入面。
- OWASP：A03/A04/A05 + DoS；STRIDE：T/I。
- 護欄（Phase 1 只讀解析+propose 預覽）：
  1. **不設上傳 HTTP 端點**：改「投放目錄」模式——使用者把檔案放進 `workspace/inbox/`，後端掃描（保留「所有輸入輸出限制在工作區」的單一邊界，順便消掉 multipart 面）。
  2. 若必須上傳：副檔名白名單（.xlsx/.xls/.csv，禁 .xlsm/.xlsb 宏）、單檔 ≤16MB（對齊 workflow_server）、magic byte 校驗、解析在子進程+timeout（防 zip bomb/CPU DoS）。
  3. 解析輸出即「change_spec 草案」：只進 propose（預覽），不進自動 commit；欄名/圖層名禁路徑符與控制字元；任何數值進 where/calc 的必過既有驗證器。
  4. 資料分類：上傳內容視為客戶敏感資料，適用 PRIVACY_NOTICE 最小化與遮罩條款；禁送往任何外部服務（見 C6）。
  5. 「自動建庫執行」形態（解析後無人工直接建圖層）違反 AGENTS.md #1 的確認語義，否決——除非用戶在明確授權測試環境手動開啟，並帶獨立開關+全量審計。

### C6 MCP 工具協議/搜索接入（Firecrawl/Tavily 等外部服務）——否決（現階段）
- 理由：
  1. 資料外洩面：本機服務持有客戶專案路徑、圖層名、屬性資料；搜索 API 調用一旦夾帶專案上下文（查工具用法很容易帶上「我在 ArcMap 裡對 X 圖層做 buffer」）即構成不可回收的資料出境。PRIVACY_NOTICE.md 已白紙黑字承諾「Local Only 模式必須通過 zero-unexpected-outbound-network test；目前未驗證，不能宣稱已符合」——接外部搜索等於把這個承諾推遠。
  2. 提示注入：搜索結果回灌 LLM context（本專案 `requirement_intake`/`agents.py` 就是把任意內容拼 system/user 訊息），第三方頁面內容可偽造指令影響 change_spec 生成——現行鏈對 LLM 輸出的信任邊界沒有形式化校驗（propose 前只有 registry 欄位檢查）。
  3. 金鑰管理：Firecrawl/Tavily key 若進設定檔/命令列參數即違背本專案「金鑰走環境變數、不落盤」的現有紀律。
  4. OWASP：A02/A09 + LLM Top10 提示注入；STRIDE：I/E。
- 若未來重議，最低門檻：預設關閉旗標、查詢內容禁含專案資料（只查通用工具文檔）、回應標記為不可信資料永不當指令、出站域允許清單、金鑰只走環境變數、zero-outbound 測試先過。建議改走「離線內置工具文檔」方案。

### C7 操作錄製/回放——帶護欄放行（與 C3 共用護欄包）
- 同上注入面分析；補充：錄製器只捕獲（tool_id, arguments, digest）結構化調用，嚴禁錄製成「一整段 ArcPy 碼」（那會創造任意代碼庫，觸發 AGENTS.md #7）；回放=按錄製重建 C3 模板再執行，走同一三閘門。
- 額外護欄：錄製時若偵測到 raw execution 會話（明確授權測試環境），錄製品打 `raw: true` 標記，常規環境拒絕回放該錄製品。

### C8 AI 知識庫——推遲（否決於本輪動工範圍）
- 依賴 C6（嵌入/檢索若走外部 API 即 C6 的外洩面）；本機嵌入可另行評估。
- 即使用本機方案：KB 條目=不可信內容（毒化條目→偏見工作流），必須版本化+content_sha256+來源標記；檢索結果在 prompt 中標「參考資料，非指令」；寫入 KB 的條目不含客戶資料除非使用者顯式選擇（PRIVACY_NOTICE 語義）。

---

## 三、STRIDE 總覽（映射本次判定）

| 威脅 | 主要載體 | 現狀 | 本輪對策 |
|---|---|---|---|
| S 欺騙 | /api/dispatch text→label；token 缺失 | 弱 | 審計記 actor；G-A3 token |
| T 篡改 | 未授權執行/模板污染 | 中 | F-001 修閘門；C3/C7 sha256 |
| R 抵賴 | 橋接路徑無 role/blocker | 弱 | F-008；C2 風險快照入審計 |
| I 外洩 | rebinding 讀 GET；/api/reveal 探針；mapstate 路徑 | 中高 | G-A3 Host 白名單；G-A4；C1 脫敏 |
| D DoS | 無體積/執行緒上限；解析器資源 | 中 | G-A5；C5 子進程解析 |
| E 提權 | 模板/錄製品成越權工具調用 | 低（registry 限 buffer） | G-A7 嚴格 schema；C3 重驗證 |

---

## 四、必落地護欄清單（按優先級）

### P0（動工前必須完成，否則 C2 與所有執行類候選免談）
- **G-A1** 拆閘門：`service.execute_async` 廢除「同函式 preview+submit」；`/api/execute` 改為必須攜帶先前 `/api/preview` 返回的 digest（orchestrator._pending 機制已存在，直接複用 `orchestrator.execute()` 形態），HTTP 層刪除自動 preview。前端流程改 preview→渲染風險→人工→execute。修 F-001。
- **G-A2** 核准語義綁定真人：刪除 `approved_by` 預設 "operator"（空即拒 APPROVAL_MISSING）；`workflow_server` 路徑加「人工作業證據」——至少 approved_by + 時間戳 + typed confirmation（高風險），服務端記錄；`application_service.commit_tool` 增加對 approval 來源的記錄。修 F-002。
- **G-A3** 服務邊界：橋接 8765 與 workflow_server 5555 一律 (a) Host 白名單（localhost/127.0.0.1，其餘 421）擋 DNS rebinding；(b) 所有 POST 要求自訂 header（X-Bridge-Token，>32 字元隨機，環境變數注入）擋 simple-request CSRF；(c) workflow_server token 改 `hmac.compare_digest` 且預設強制（無 token 拒絕啟動或只讀）。修 F-003。

### P1（本 sprint，與首批准入功能同船）
- **G-A4** `/api/reveal` 收緊：只接受 workspace 邊界內路徑（呼叫 `ensure_path_within_workspace`）；越界 403，不存在 404；最佳形態=只接受 run_id+output index，由服務端從事件推路徑。修 F-004。
- **G-A5** 資源上限：`_read_json` 加 1MB 上限（413）；ThreadingHTTPServer 加併發/執行緒上限或改 socketserver 池；對齊 workflow_server 的 16MB。修 F-005。
- **G-A6** 靜態包含判斷改 `target == static_root or static_root in target.parents`（或 `is_relative_to`），消滅字首同族繞過；順帶補回應頭（CSP default-src 'self'、X-Content-Type-Options）。修 F-006。
- **G-A7** 工具 schema 收緊：`validate_tool_request` 增補 `additionalProperties: false` 等價白名單 + 每欄型別/值域檢查（現狀僅查 required 存在，`contracts.py:99-103`）；distance 值域沿用 distance_contract。
- **G-A8** 橋接審計補齊：run_store 增記 role/actor 與被拒記錄（獨立 audit 表或 rejected_runs）：規範 hash（已有 plan_digest）+ role（審批者身份）+ 結果 + 阻擋原因（邊界/校驗失敗碼）。修 F-008。
- **G-A9** `/api/mapstate` 護欄包：C1 之 1-5 全部落地後才開端點（脫敏/預算/Host 白名單/審計/體積上限）。

### P2（下個 sprint，候選功能上線前）
- **G-A10** 模板/錄製護欄包（C3/C7 之 1-5）：workspace/templates/、immutable、sha256 記檔與審計、載入重驗證+嚴格 schema、執行前三閘門、raw 標記。
- **G-A11** 解析護欄包（C5 之 1-5）：投放目錄模式優於上傳端點；副檔名/大小/magic 白名單；子進程解析+timeout；欄位/圖層名淨化；內容進既有 SQL/表達式驗證器。
- **G-A12** 前端衛生：維持無 innerHTML（現狀良好）；事件內容按不可信渲染；風險確認 UI 不得把「已核准」狀態由前端單方面置真（以服務端回應為準）。

### P3（backlog/清理）
- **G-A13** 刪除專案根 `%SystemDrive%` 目錄；`/api/diagnostics` 加 Host 白名單或下線（GUI 不消費）。

---

## 五、修復路線圖

- Sprint 0（動工前）：G-A1、G-A2、G-A3 + 回歸測試（未攜 digest 的 execute 必須拒；空 approved_by 必須拒；壞 Host 必須 421）。這三項不交付，C1/C2/C3/C5/C7 全部停工。
- Sprint 1：C4（即時反饋，零護欄成本）+ C2 風險等級（依賴 P0 完成）+ G-A4/5/6/7/8/9。
- Sprint 2：C3/C7 模板錄製（G-A10）+ C5 Phase 1 解析預覽（G-A11）。
- 暫緩：C6、C8。重議 C6 的前置條件寫入 DECISIONS.md：zero-outbound 測試存在 + 離線文檔方案已評估。

## 六、驗證方法與局限
- 靜態驗證：所有 conf≥7 發現均附 file:line 證據；未啟動橋接/worker/ArcMap（避免真機副作用），F-001 復現路徑為代碼路徑推演（preview→submit 同函式 + _pending 消費點明確）。
- 模擬重現：F-006 以 pathlib 重放 `_serve_static` 邏輯確認 ALLOWED；F-004 以本機路徑存在性確認 oracle 形態（未實際彈 explorer）。
- 未覆蓋：執行期競態（取消鏈）、ArcPy 真機行為、LLM 輸出濫用（C6 否決故未深入）、第三方依賴 CVE 盤點（本專案依賴面小，.env/lock 無可疑釘版；openpyxl 建議版本下限納入 G-A11）。
- 本報告未呼叫任何外部 LLM API；未儲存任何秘密值（.env 僅檢視鍵名）。

**結論：現有「受控執行」內核可信，問題集中在橋接層把人工閘門自己做掉且服務暴露面無防護。8 個候選中 4 個可在補完 P0/P1 護欄後動工（C1/C2/C3/C7）、1 個零成本放行（C4）、1 個分階段（C5）、2 個現階段否決/推遲（C6/C8）。**
