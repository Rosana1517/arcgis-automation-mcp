# GeoAIChat 九大能力 vs 本專案現狀 — 調查與差距分析報告

- **日期**：2026-10-18
- **調查人**：gstack-investigator（只讀調查，未修改任何應用代碼）
- **方法**：逐個閱讀原始檔與資料庫內容，所有判定附 `文件:行號` 證據；runs.db 以 sqlite 直接查證。未啟動橋接服務、未執行真機。
- **對照對象**：GeoAIChat（https://www.geoaichat.cn/features）九大能力
- **本專案工作區**：`C:/Users/Tong/Desktop/Project 2/ArcGIS自動化操控`（ArcMap 10.4.1 真機聯動）

---

## 0. 專案現狀盤點（先講有什麼）

### 0.1 arcmap_mcp_server（MCP server，FastMCP，`server.py`）

`@mcp.tool()` 共 9 個（`server.py:109-280`）：

| Tool | 行號 | 參數 | 返回結構 |
|---|---|---|---|
| `ping` | 110 | 無 | `{status:"ok", server}` |
| `health_check` | 115 | 無 | arcpy ProductInfo/GetInstallInfo（`scripts.py:51-63`） |
| `doctor` | 124 | 無 | `run_doctor()` 完整健檢（`server_doctor.py:60`） |
| `detect_arcmap_environment` | 129 | 無 | `{candidates:[{python_exe,exists,probe_result}], count}` |
| `read_state` | 152 | `project_path` | `{layers:[名稱...], data_frames:[名稱...]}`（`scripts.py:79-94`） |
| `list_layers_detailed` | 166 | `project_path, include_fields=False` | 見 §2(a)（`script_templates.py:13-51`） |
| `propose_change` | 184 | `project_path, change_spec, preview_path?` | `{success, diff_summary, preview_path?}`；action ∈ add_layer/add_xy_table/set_symbology/set_label/export_layout + GP 六種（buffer/clip/intersection/set_north_arrow/set_scale_bar/set_legend，`scripts.py:101`） |
| `confirm_commit` | 222 | `project_path, change_spec, dry_run=False` | 實際寫入 .mxd（備份 .bak）；dry_run=True 回 `{status:"dry_run", preview, commit_required_operations}` |
| `run_workflow` | 270 | `project_path, workflow` | `{status, job_id, success, success_count, failure_count, steps, agent_audits}`（`workflow_tool.py:14-29`） |

### 0.2 src/arcgis_automation（v2.5 受控執行管線）

- `composition_root.py:76-110` `build_buffer_orchestrator`：組裝 ToolRegistry → ToolExecutionService → ExecutionRuntime → RunStore。偵測到的 ArcMap Python 2.7 直譯器即 worker 子行程。
- `tool_registry.py:54-92` `default_tool_definitions`：**只有 5 個工具**（add_layer/buffer/clip/intersection/export_layout）。`execution_service.py:49-50`：第一版垂直切片只接受 `buffer`。
- `execution_service.py:60-97`：`accept()`（核准閘＋建 durable run）、`preview()`、`command_digest()`。
- `execution_runtime.py:47-108`：事件灌入 RunStore；取消階梯（合作→graceful→forced kill，四種語義）。
- `execution_supervisor.py`：worker wire event → application event 映射；`ensure_terminal` 防殭屍 run。
- `run_store.py:15-30`：SQLite 三表 runs / run_events / run_steps（見 §2(c)）。
- `workflow/`：DAG 工作流，`node_types.py` 29 種節點（20 GIS 操作 + 5 agent 審查 + plan_operations/read_state/batch_loop）。
- `workflow/executor.py:183-225`：逐步執行、計 success/failure、agent blocker 可阻止後續非 agent 節點；**步驟失敗僅計數不中止、無回退**（`aborted` 欄位從未設 True）。
- `llm_clients/`：openai_compatible + gis_analyst 兩個 LLM client；`requirement_intake.py:51-59` `plan_operations` 自然語言→操作計畫（未接進 GUI 真機鏈，`DESIGN_NOTES.md:257-259`）。

### 0.3 gui-redesign（執行頁面 + 本地橋接）

- `final/arcgis-console.html`（1465 行，Alpine.js 單檔）：demo 模式（`?state=` 六場景模擬數據）與真機橋接模式（`?bridge=1` 或 port 8765，`arcgis-console.html:805`）。信息架構詳見 §3。
- `bridge/run_bridge.py`（36 行入口）+ `service.py`（250 行業務層）+ `http_api.py`（148 行路由）：端口 8765，REST `/api/*`。GUI 只用 REST，不碰 sqlite/arcpy（守 `GUI_BACKEND_CONTRACTS.md` §3 紅線）。
- `bridge/runs.db`：實測 36 runs（24 succeeded / 11 cancelled / 1 failed）、189 events、run_steps 0 筆。25 筆 run 有重複 RunAccepted（S8 修復前的歷史數據）。
- `bridge/labels.json`：11 筆 run 的語意標籤（P2 驗證／取消鏈檢查等）。
- `QA_REPORT_2026-10-17.md`：9 場景真機 QA，S1–S8 缺陷已全部修復並復驗（§6）。

---

## 1. 九大能力逐項對比表

| # | GeoAIChat 能力 | 本專案現狀（判定 + 證據） | 差距描述 | 對應本專案的可行切入點 |
|---|---|---|---|---|
| 1 | 工具齊全：15 內建 GIS 工具 + arcpy_help + run_arcpy | **部分**。MCP server 9 tool（server.py:109-280）；propose_change 支援 11 種 action（5 製圖 + 6 GP，server.py:191-196、scripts.py:101）；workflow 29 節點（node_types.py）；但 v2.5 受控鏈 registry 只註冊 5 工具且實際只跑 buffer（tool_registry.py:54-92、execution_service.py:49-50）。**無 arcpy_help**（無查 GP 工具文檔的工具）；**無 run_arcpy**（AGENTS.md:7 明令預設禁止任意 ArcPy，屬政策性缺席） | GIS 動作覆蓋率中上（軸製/GP/編輯/匯出都有節點），但「受控鏈」與「舊棧」兩套工具目錄不同步；AI 面向的「查工具用法」完全缺失，模型只能靠 prompt 硬記 GP 參數 | ①補一個**唯讀** `arcpy_help`（靜態文檔/內建 GP 工具說明，不執行 arcpy，不違反 AGENTS.md） ②把 tool_registry 的 5 工具與 workflow 29 節點對齊，作為「受控工具目錄」單一事源 |
| 2 | 地圖感知：AI 自動讀圖層/字段/要素數/座標系、識別重複數據源、對話與地圖狀態同步 | **部分（後端有雛形、GUI 全無）**。read_state 只回圖層名與 data frame 名（scripts.py:79-94，無字段/數量/CRS）；list_layers_detailed 回 name/long_name/visible/is_broken/is_feature_layer/is_group_layer/data_source/definition_query + include_fields 時 fields(name/type/length)（script_templates.py:13-51）——**無 feature_count、無 spatial_reference、無重複數據源識別**；arcgis-console.html 全文沒有任何圖層/字段面板（§3 面板盤點） | list_layers_detailed 已完成 GeoAIChat 地圖感知的約六成（資料源+字段），但缺要素數量與座標系兩項關鍵上下文；GUI 側零呈現，AI 對話上下文無從同步 | ①script_templates.py 的 layer_info 補 `feature_count`（GetCount）與 `spatial_reference`（wkid/wkt），風險低、Py2.7 可跑 ②console 新增只讀「地圖感知」面板：/api 契約走 Bridge（GUI_BACKEND_CONTRACTS §3 紅線禁止 GUI 直連），先呈現 data_source/字段/數量/CRS ③重複數據源 = data_source 分組比對，純前端可做 |
| 3 | 一鍵做 Skill：操作完成→總結成參數化腳本+規範文檔，可復用熱更新 | **無**。WorkflowStore 有 JSON 持久化（workflow/store.py:39-56 save/load/list）但那是人工編輯的工作流；GUI「新增工作流」範本只存記憶體陣列（arcgis-console.html:1432-1439 saveTemplate；:1421 saveWorkflow 只彈 toast，QA §3 已核實 reload 後消失）；**沒有任何「從一次成功 run 提煉 Skill」的流程**；requirement_intake.plan_operations（requirement_intake.py:51-59）是 NL→計畫，方向相但未接 GUI | 復用資產斷在「執行記錄→可編輯實體」這一跳；現有 run 事件其實含輸出路徑與工具（Result payload），提煉所需的資訊八成已在庫裡 | ①把 Result/RunFinished 事件 + labels.json 的標籤 + buffer 參數組合成草稿工作流，落 workflow/store.py 既有 JSON 格式 ②GUI「收尾」卡片加「另存為範本」，templates 從記憶體搬進 WorkflowStore（前端改走 /api/workflows* 新端點） |
| 4 | 操作錄製：錄製每個 GP 調用的完整 arcpy（輸入輸出路徑/參數/時間戳） | **無**。全庫無 recorder 概念；GUI「手動工作流」編輯器是靜態 5 步範例（arcgis-console.html:786-799），真機模式禁用（:472 disabled，QA S2）；唯一接近的是 run_workflow 的 agent_audit（workflow_tool.py:26）——那是審計留痕不是錄製 | GeoAIChat 的錄製=「真人操作轉腳本」；本專案連真人操作的捕獲入口都沒有 | 中期項目：在橋接層對每次 /api/dispatch 與 /api/execute 記錄結構化 invocation（工具+參數+時間戳+輸出），累積即「準錄製带」；短期不建議單獨做錄製器 |
| 5 | 多步自動執行：NL→規劃→自動填參→依次執行→每步實時反饋→出錯自動回退 | **部分**。DAG 工作流+29 節點+執行器存在（workflow/executor.py:95-238），run_workflow MCP tool 可跑（server.py:270）；**但**：GUI 真機路徑只下發單一 buffer（service.py:183-188 dispatch→預設 Buffer，QA S2 已核實「執行此工作流」名不符實）；步驟失敗**不中止不回退**（executor.py:190-191 僅計數）；每步實時反饋在舊棧走 progress_callback 但 GUI 未訂閱；已知 clip/intersection 參數名別名問題 2026-10-16 修正（node_actions.py:22-32 註釋） | 「規劃→執行→回退」三環節只補到一半；受控鏈（execution_service）第一版只到 buffer，多步計劃沒有對應的受控多步編排 | ①受控鏈擴展：把 workflow DAG 編譯成 ExecutionPlan 序列（buffer_orchestrator 已有 plan 概念）②executor 失敗語義分級：可續跑/需重跑（GUI_BACKEND_CONTRACTS.md:118 W 旅程已要求）③回退=補償操作（confirm_commit 已有 .bak 備份機制可借鏡） |
| 6 | 上傳文件自動建庫：Excel/Word 字段規範→解析→批量建標準圖層 | **部分**。add_xy_table：Excel/CSV 經緯度→點位圖層（server.py:194、script_templates 相關 helper；.xlsx 預處理在 xy_table_prep.py:135-178，Py3 端轉 CSV+schema.ini）；create_feature_class/add_field/calculate_field 節點存在（node_types.py）；**無 Word 解析、無「字段規範→批量標準圖層」的自動化** | 「坐標表→點位」這一垂直切片完整且真機驗證過；「規範文檔→批量建庫」整體缺失 | ①短期：把 add_xy_table 的成功案例做成 GUI 表單（選 x/y 字段而非手打）②中期：字段規範（Excel/Word）→ create_feature_class + add_field 腳本草稿，仍需人工確認（符合三閘門） |
| 7 | 三層安全：敏感操作彈窗確認、AI 風險等級（警告/危險）+受影響圖層展示、全程審計留痕 | **部分（確認與審計有、風險等級無）**。彈窗確認：核准門 UI（arcgis-console.html:401-422 核准/退回）；preview→execute digest 閘（execution_service.py:51-52、73-74）；覆寫保護 OUTPUT_EXISTS（application_service.py:72-74）。審計：MCP propose/commit 兩端記 logs/arcmap_audit.log（audit_logger.py、server.py:205/217/241/265）+ RunStore 有序事件 + agent_audit。**風險等級：ToolDefinition 無 risk_level/destructive/requires_confirmation 欄位（contracts.py:37-51 只有 side_effect_class，tool_registry 從未差異化設置）；GUI_BACKEND_CONTRACTS.md:40 Q3 契約承諾了 risk_level 但實作未兌現；digest 無受影響圖層字段（execution_service.py:85-97）；另：bridge dispatch 捷徑不走 audit_logger（service.py:183-188 只寫 RunStore+labels.json）** | 確認閘與審計留痕是本專案強項；缺的是「執行前展示風險與爆炸半徑」——這正是 GeoAIChat 三層安全的中間層，也是本專案契約有寫未做的一項 | ①ToolDefinition 補 risk_level/destructive/requires_confirmation（對齊已文件化的 Q3 契約，資料結構小改） ②risk 推導可先用靜態規則（action 類型→等級，如 export_layout=低、buffer/clip=中、set_symbology/editing=高）③核准門面板展示「受影響圖層」：從 change_spec 的 layer/data_path + list_layers_detailed 比對得出 ④bridge /api/dispatch 捷徑補記 audit log |
| 8 | MCP 工具協議：內置 MCP client，接入 Firecrawl/Tavily 搜索 | **半有（作為 server 有、作為 client 無）**。本專案是 MCP **server**（FastMCP，server.py:41-58），外部 AI 客戶端可連接；全庫 grep 無任何 MCP client 程式碼（無 ClientSession/streamablehttp），未接入任何外部搜索服務 | 方向相反的差距：GeoAIChat 消費外部 MCP 工具，本專案是對外提供 MCP 工具；短期內無必須補 client 的業務壓力 | 觀察項不必急做。若未來要「知識檢索」型 agent，再評估接 MCP client；與 AGENTS.md 無衝突 |
| 9 | AI 知識庫：資料 wiki 化、雙向鏈接、四級置信度標註 | **無**。llm_clients（openai_compatible_client.py、gis_analyst_client.py）只做需求分析/修訂翻譯；無 wiki、無鏈接、無置信度標註體系。最接近的是 workflow agent 節點的 has_blockers/blocker_count 結構化產出（executor.py:39-46）與 AGENTS.md:22 證據等級（real_machine>integration>unit>mock>documentation） | 缺口最大的一項；但「置信度」在本專案已有政策雛形（AGENTS.md 證據等級），可復用為標註體系的核心 | 長期項。落地起點：把 AGENTS.md 的證據等級制度化成 run/結果的必填標籤（RunFinished payload 加 evidence_level），比建 wiki 更貼現況 |

---

## 2. 三項特別確認（主理人點名）

### (a) read_state / list_layers_detailed 返回什麼？能否支撐「地圖感知」面板？

**read_state**（`scripts.py:79-94`，MCP `server.py:152`）實際回傳：

```json
{"layers": ["圖層名1", "圖層名2"], "data_frames": ["Layers"]}
```

僅名稱陣列。無字段、無數量、無座標系、無資料源路徑。

**list_layers_detailed**（`script_templates.py:13-51`，MCP `server.py:166`，參數 `include_fields`）實際回傳：

```json
{
  "data_frames": [{"name": "Layers"}],
  "layers": [{
    "name": "...", "long_name": "...", "visible": true,
    "is_broken": false, "is_feature_layer": true, "is_group_layer": false,
    "data_source": "C:/.../xxx.shp", "definition_query": "",
    "fields": [{"name": "...", "type": "String", "length": 50}]   // 僅 include_fields=True 且為 feature layer 且有 data_source 時
  }]
}
```

判定：**可支撐六成**。要做出 GeoAIChat 式地圖感知面板還缺三塊：
1. `feature_count`（要素數量）——腳本目前完全沒呼叫 GetCount/GetCount_management；
2. `spatial_reference`（座標系 wkid/wkt）——完全沒有；
3. 重複數據源識別——需對 data_source 分組比對（純前端可從現有 data_source 算）。
GUI 側（arcgis-console.html）目前沒有任何面板消費這兩個 tool——GUI 與 MCP tool 之間也無 /api 通路（橋接端點清單見 run_bridge.py:10-24，無 map/layers 端點）。

### (b) 現有 preview→execute digest 鏈離「風險等級確認」差什麼？

digest 實際字段（`execution_service.py:85-97` `command_digest`）：對 ApplicationCommand 序列化後 sha256，**排除** `preview_digest` 與 `approved_by`，其餘全部參與指紋——即：

```
command_id, command_type, issued_at, actor, project_id,
payload{tool_id, arguments, runtime_id}, schema_version
```

對照「風險等級確認」所需，差四樣：
1. **risk_level / destructive 標記**——ToolDefinition 無此欄位（contracts.py:37-51；只有 side_effect_class 且無人差異化設置）；
2. **受影響圖層清單**——digest 裡只有 arguments，沒有「這次動作會動到哪些圖層」的推導結果；
3. **預估影響規模**（輸出要素數/大小/是否覆寫）——OUTPUT_EXISTS 檢查只在舊棧 application_service.py:72-74，v2.5 鏈的 preview 只回 `{digest, errors}`（buffer_orchestrator.py:58-73），無影響預估；
4. **風險提示的人讀文案**——GUI 核准門（arcgis-console.html:401-422）只有「拆解步驟 + 核准執行/退回」，沒有任何風險分級展示。

另註：核准者身份目前橋接層寫死 `approved_by="operator"`（service.py:188），並未采集真實操作者。

### (c) run 事件存儲裡已記錄了哪些可復用信息？能否支撐「運行記錄→模板/回放」？

RunStore schema（`run_store.py:15-30`）與 runs.db 實測（36 runs / 189 events / run_steps **0 筆**）：

| 表 | 已記錄 | 可復用性判定 |
|---|---|---|
| runs | run_id, project_id, status, plan_digest, runtime_id, created_at, updated_at | status/時間可用於歷史列表；**plan_digest 只是指紋 hash，無法還原參數** |
| run_events | 有序事件 + payload_json。實測 payload：RunAccepted `{tool_id:"buffer"}`、RunStarted `{}`、Progress `{completed,total,kind}`、Result `{outputs:[{path}]}`、RunFinished `{status}`、CancelAcknowledged `{}`、Cleanup `{status,removed,retained}` | 輸出路徑、工具、狀態、耗時可復用；**輸入參數（input_layer/output_path/distance）完全沒有落地** |
| run_steps | 表存在但 0 筆（checkpoint_step 從未被呼叫） | 空轉 |

另：`bridge/labels.json` 有 run_id→語意標籤（最近 200 筆，submit 當下原子寫，service.py:93-104）——但這是橋接私有檔案，不在 RunStore 契約內。

判定：**半可支撐**。「回放/另存範本」需要的 (工具, 參數, 輸出, 標籤, 結果) 五項中，輸出與結果在庫裡、標籤在 labels.json、但**輸入參數只存在於呼叫當時的記憶體（buffer_orchestrator.py:56 `_pending`，最多 32 筆隨即丟棄）**。要支撐模板/回放，最小改動是在 accept/create_run 時把 arguments 快照寫進事件（例如 RunAccepted payload 擴充或新增 run_meta 表）。

---

## 3. arcgis-console.html 當前信息架構要點（供設計師）

### 3.1 面板清單（自上而下）

| 區塊 | 行號 | 內容 |
|---|---|---|
| 頂部信號帶 | 279-295 | 品牌「ARCGIS 自動化 · 測控台」；工作區切換三個按鈕（自然語言/手動工作流/新增工作流，282-284）；四個燈號讀數：真機連線、RUNTIME/AGENT、ARCPY 版本 · 產品、核准門待處理數（286-294） |
| 五工位標頭 | 301-309 | 01 登記 REGISTERED / 02 拆解 DECOMPOSE / 03 核准 APPROVAL / 04 執行 EXECUTE / 05 收尾 FINISH，當前工位高亮（767-776 定義） |
| 流帶（主區） | 311-461 | 佇列空佔位卡（313-318）；run 塊 chip（rid/指令摘要/狀態 LED，320-333，限流：在場≤6+終態≤5，947-956）；當前 run 放大面板（335-450）：執行中四讀數（STEP/PCT/PHASE/STATE）+示波器進度條（348-385）、排隊中（388-398）、待核准（401-422：核准執行/退回）、取消二次確認（424-446）；事件時間軸（452-460，由事件時間戳生成刻度） |
| 右側抽屜 | 539-728 | NL 模式：詳情頭（rid+狀態 tag）+ 指令/錯誤橫幅+重試/輸出 out+elapsed+查看輸出/再跑一次/取消中各狀態卡（551-663）+ EVENT LOG · TAIL 事件日誌（666-675）；手動模式：步驟參數（工具+參數 kv，680-707）；新範本模式：使用說明（710-727） |
| 持久錯誤條 | 731-736 | 下發失敗時常駐（QA S6 修復） |
| 底部指令列 | 739-758 | agent 選擇器（demo：GPT-5/Claude/本機規則；真機：顯示 ArcMap 10.4.1）、自然語言輸入框、執行按鈕（非 NL 工作區禁用） |
| 手動工作流區 | 465-490 | 步驟編輯器：5 步範例卡（786-799 定義）、增刪步驟、儲存工作流（僅 toast）/執行此工作流（真機模式禁用，472） |
| 新增工作流區 | 493-536 | 表單（名稱/觸發方式 manual|daily|watch/目標 AGENT）+ 儲存範本（僅記憶體）+ 已儲存範本列表 |
| Toast | 760-762 | 全局短提示 |

### 3.2 交互清單

- **真機橋接**：`connectBridge`/`pollState` 900ms 輪詢 `/api/runs`（1169-1180）；`dispatchReal` POST /api/dispatch 文字當作業標籤→預設 Buffer（service.py:183-188 實證僅固定 trace_points3·100m 任務）；`cancelReal` POST /api/cancel；`openOutput` POST /api/reveal 用 explorer 選取輸出檔（1119-1126）。
- **核准門**：approve（有人執行中則排隊）/ reject（→cancelled）；核准/退回只存在流帶放大面板單一入口（抽屜僅指引文字，M2 修復）。
- **取消**：兩步確認（askCancel→doCancel），確認後本地 `cancelling` 態直到事件到來（QA S5）。
- **狀態映射**：`mapStatus` accepted/running→running、partial→failed（1243-1246）；`mapStation` 終態→05 收尾、其餘→04 執行（1247-1250）。
- **demo 模式**：心跳推進 PCT/ETA/WRITTEN（1134-1158）、拆解/核准模擬時序（1050-1063）——與真機事件渲染同一套組件（mapRealRun 1209-1241）。
- **軸刻度**：`buildAxis` 依事件序列均分定位並去重相鄰同型事件（1342-1362）。

### 3.3 與 GeoAIChat 執行頁面對照的要點（設計師參考）

- 現有頁面是**單 run 管道視圖**（五工位），沒有「地圖/圖層」維度——GeoAIChat 的地圖感知面板是全新區塊，可加在抽屜新 tab 或流帶左側。
- 核准門已有「步驟清單」展示位（618-623），風險等級+受影響圖層可掛進同一區塊，不必新開面板。
- 事件日誌與時間軸已經是「審計留痕」的可視形態，風險等級可以用同一套色彩語彙（amber=待處理/警告、red=危險）延伸。

---

## 4. 最值得做的 3 個差距（按投入產出比排序）

1. **地圖感知面板（能力②）**：script_templates.py 補 feature_count/spatial_reference（Py2.7 可行、低風險）→ 橋接加只讀 /api 端點 → console 加圖層面板。這是 GeoAIChat 的核心體驗差異點，且本專案 list_layers_detailed 已有六成雛形。
2. **風險等級確認（能力⑦）**：ToolDefinition 補 risk_level/destructive/requires_confirmation（GUI_BACKEND_CONTRACTS.md:40 早有契約未實作）+ 核准門展示受影響圖層。把「契約有寫、代码沒做」的既有承諾兌現，方向風險最低。
3. **run 記錄→範本/回放（能力③）**：accept 時把 arguments 快照進 RunStore（最小改動：RunAccepted payload 擴充）→ 「收尾」卡加「另存為範本」→ 落 workflow/store.py 既有 JSON。這是把現有 36 筆真機 run 資產變可復用的關鍵一跳。

（④錄製、⑧ MCP client、⑨ 知識庫列為中長期；⑤多步執行的受控鏈擴展依賴以上三項的資料基礎。）

---

## 5. 未能驗證的點（不猜，明示）

1. **未啟動橋接與 ArcMap**：本調查全程只讀；runs.db 的統計來自檔案內容，未重跑真機驗證現行代碼行為。
2. **read_state/list_layers_detailed 的真機返回**：依據脚本模板源碼推斷返回結構；ArcMap 10.4.1 上 GetCount/spatial_reference 若新增，需真機回歸（.shp vs .gdb 行為可能不同）。
3. **workflow executor 的失敗不回退**：依据 executor.py:183-225 源碼路；`aborted` 欄位與 batch_loop 的交互未逐行驗證（batch_loop.py 未展開讀）。
4. **GUI_BACKEND_CONTRACTS Q8 ProviderState / Phase B 項目**（ProviderState 響應、ApproveAIPlanCommand 等）只讀了契約文檔，未核對實作是否存在——本次不展開。
5. **labels.json 的 11 筆標籤**來自 QA/P2 冒煙測試；無法確認是否還有其他橋接工作階段產生過額外標籤。
6. **`SSOT` 類文檔**（PRD.md、SPEC 系列、GUI_INFORMATION_ARCHITECTURE.md 等 40+ 份頂層文檔）本次未逐一讀；若與代碼實測衝突，以代碼為準並建議後續校準文檔。

---

*報告完。所有行號對應 2026-10-18 讀取時的工作區檔案版本。*
