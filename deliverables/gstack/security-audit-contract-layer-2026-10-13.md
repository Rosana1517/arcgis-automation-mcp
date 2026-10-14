# 安全稽核：v2.5 契約層（OWASP + STRIDE 取向）

- **日期**：2026-10-13
- **場景**：安全審計（Phase 1 進場前）
- **稽核者**：主理人沽思航（Gu）——本任務原派 `gstack-security-officer`，該成員兩度回報完成但檔案從未寫入（一次空回報、一次未建立檔案），依降級策略由主理人依其任務規範親執行；安全官若補交報告，應與本文件交叉驗證而非直接覆蓋。
- **範圍**：`src/arcgis_automation/**`（29 個 .py）v2.5 契約層；舊產品層（MCPTools/JobsStore/real_flow_*）僅在與契約層互動時提及。
- **依據**：`AGENTS.md`、SPEC v2.5 Part II hard rules、`KNOWN_FAILURES.md`。
- **方法**：唯讀讀碼；無動態測試。所有結論附 file:line 證據；未實作者記「尚未實作」，不得假裝已防護。

## TL;DR

- 整體結論：🔴 **No-Go**（Phase 1 Buffer 切片進場前必須先清 SA-01 / SA-02）。
- 阻塞項：2（路徑白名單缺失、單位與距離值未驗證）。
- 商業發布前阻塞：2（授權 secret 內嵌、雲端 LLM 出境邊界）。
- 中低風險：5（stderr 外洩、payload redaction、worker 大小上限、事件完整性、雙套環境策略）。
- 已驗證的正向控制：12 項（見 §3）。

## 1. 發現表

| # | 嚴重度 | 類別 | 位置 | 問題 | 證據（讀碼） | 建議修復 | 對應規則 |
|---|---|---|---|---|---|---|---|
| SA-01 | 🔴 阻塞 | 路徑穿越 / 任意執行面前置 | `contracts.py:84-103`、`execution_service.py:40-62`、`arcmap_buffer_worker.py:17-45` | **workplace 白名單完全不存在**。契約層只檢查 schema_version / tool / backend / required keys，沒有任何「輸入輸出路徑必須在 workspace 內」的實作；worker 接受任意 `input_layer` / `output_path`，可直接讀寫 workspace 外（含 `..` 穿越、UNC、其他磁碟） | `validate_tool_request()` 回傳的 errors 只來自 required/backend 檢查；worker 僅 `arcpy.Exists(output_path)` 檢查存在性，不管位置 | 在 ToolRegistry/ExecutionService 加 workspace 白名單 + 路徑 canonicalization（resolve 後判斷前綴）+ 拒絕 traversal/symlink/UNC；worker 端二次檢查（defense in depth） | AGENTS.md「所有輸入與輸出路徑必須限制在工作區」；SPEC hard rule（執行入口唯一性與路徑約束） |
| SA-02 | 🔴 阻塞 | 注入面（參數） | `arcmap_buffer_worker.py:37-39` | 距離單位與數值未驗證：`value = "%s %s" % (distance["value"], distance["unit"])` 任意字串進 `Buffer_analysis`；`value` 亦無數值型別檢查 | 程式碼直接字串化 JSON 值，無單位白名單、無型別判斷 | 單位白名單（meter/kilometer/…，對齊 `MAP_DATA_CONTRACT.md` canonical units）+ value 限 int/float；契約層同步檢查 | SPEC（canonical unit 契約）；OWASP Injection |
| SA-03 | 🟠 高 | 機密管理 | `licensing.py:68`、`:119` | 授權 secret 以常數內嵌於原始碼：`_DEFAULT_SECRET_HEX = "a1b2…"`。正式模式雖拋 `SecretUnavailableError`，但金鑰在公開原始碼中，取得產品/原始碼即可偽造 license key（HMAC-SHA256，無伺服端驗證） | 讀碼：測試模式回退常數；金鑰即授權演算法本身 | 移除常數；出貨 key 經安全管道交付並輪轉；評估加入伺服端/非對稱簽章 | AGENTS.md 安全原則；商業單次買斷的授權詐欺風險 |
| SA-04 | 🟠 高 | 資料外洩（LLM 出境） | `composition_root.py:100-116`、`llm_clients/openai_compatible_client.py:160-227`、`llm_clients/gis_analyst_client.py:109-175` | 雲端 LLM 路徑已存在（OpenAI-compatible，`LLM_API_KEY` from env）：需求文字與 GIS context（路徑、圖層、資料概要）可出境；**無資料分類、最小化或 Local Only 閘門**。目前只在舊 stack（requirement_intake），尚未接進 v2.5 執行路徑 | grep + 讀碼：`Authorization: Bearer` 直接送到 `LLM_BASE_URL` | Phase B 前：資料分類（SAFE/SENSITIVE/SECRET/DO_NOT_EXPORT）落地、Local Only 模式、context 最小化、使用者明示同意；出網前的 policy gate | SPEC（資料外洩防護、§39）；GDPR/客戶機密 |
| SA-05 | 🟡 中 | 資訊外洩 | `worker_process.py:38` | worker stderr 全文進入 `WorkerProcessError` 訊息（`"worker exited with %d: %s" % stderr`）。若此訊息流入 log/GUI/diagnostic，可能帶出絕對路徑、內部堆疊、環境細節 | 讀碼：例外訊息直接內嵌 stderr.decode() | 例外只帶 normalized error；stderr 只進 redact 後的 diagnostic package | GUI_ERROR_UX §1 欄位 6 |
| SA-06 | 🟡 中 | 資料暴露 | `run_store.py:83-87` | Run Store payload 為任意 JSON（`raw_error`、`outputs[].path` 絕對路徑）。GUI_ERROR_UX 的 redaction 政策未在 store 層落地；GUI 若直接顯示 payload 即洩漏 | payload_json = json.dumps(event.payload) 無分類/redact | 寫入前套用資料分類；讀取（diagnostic/history）時 redact path/identifier | GUI_ERROR_UX §3 |
| SA-07 | 🟡 中 | 資源耗盡 | `arcmap_buffer_worker.py:63` | `sys.stdin.readline()` 單行讀取無長度上限；stdout 事件數量無上限 → 大型/惡意 REQUEST 可耗盡 worker 記憶體（內部或誤用情境） | 讀碼：無 size check | REQUEST 行長上限（如 1 MB）+ 事件數上限 + 既有 timeout 覆蓋 | 穩定性/DoS |
| SA-08 | 🟡 中 | 完整性 | `execution_supervisor.py:15-21`、`run_store.py:69-91` | 事件無簽章；本地 SQLite 被直接修改無法偵測（duplicate/stale sequence 只防重放，不防篡改）。單機買斷交付屬可接受風險，但需記錄 | 讀碼：append_event 只查 event_id 與 sequence | diagnostic manifest 加 store hash；商業交付文件標明威脅模型邊界 | 威脅模型文件化 |
| SA-09 | 🟢 低 | 環境隔離不一致 | `adapters/arcpy_legacy_bridge_adapter.py:234-247` vs `worker_protocol.py:45-49` | 舊 bridge 用密鑰 blocklist（列出 secret 名稱），v2.5 用 allowlist（6 個變數）。兩種策略並存；blocklist 漏列即外洩 | grep + 讀碼 | legacy bridge 收斂到 allowlist；v2.5 維持 allowlist | worker 環境最小化原則 |
| SA-10 | 🟢 低 | runtime 隔離 | `composition_root.py:61-62` | Pro 路徑假設主行程可 `import arcpy.mp`（in-process）。開發機無 Pro，未驗證；若假設不成立，與 ArcGIS Runtime Isolation 原則衝突 | 讀碼 + 該檔 7-12 行自述已知限制 | Pro 機器驗證或改 worker 化；維持 capability hard gate | ArcGIS Runtime Isolation |

## 2. 已排除的疑慮（讀碼確認安全，非猜測）

1. **無任意程式碼執行面**：全層無 `exec` / `eval` / `compile` / `shell=True`；worker 以 list args 啟動（`worker_process.py:24-28`）。舊 MCP raw arcpy 已移除（KF-005，RESOLVED unit）。
2. **SQL 注入**：`run_store.py` 全參數化查詢，無字串拼接 SQL。
3. **未確認覆寫**：四層防護——preview 存在性檢查（`application_service.py:72-74`）、worker `arcpy.Exists`（worker:31-33）、commit 策略拒覆寫（`output_commit.py:27-28`）、preview 模式輸出隔離到 preview dir（`mcp_tools.py:91-97`）。
4. **協定偽造**：`decode_message` 驗 protocol_version / event_type 白名單 / payload 型別 / sequence ≥ 1。
5. **核准繞過**：`execution_service.py:46-47`（approved_by + digest 必填）、`:56-57`（digest 比對）、`application_service.py:100-105`（三重比對）、`JobScopedMCPTools.confirm_commit` 封鎖 workflow 直提（`mcp_tools.py:217-221`）。
6. **事件重放攻擊**：duplicate → ignore、sequence 必須嚴格等於 MAX+1（`run_store.py:75-82`）。

## 3. 已驗證的正向控制（12 項）

參數化 SQL + IMMEDIATE 交易（run_store.py:39-50）；WAL + migration v1（:52-58）；preview→approval→commit 三重比對（application_service.py:100-105）；output-exists 四層防護；同 volume 原子 replace 且拒覆寫（output_commit.py:29-36）；協定版本/型別驗證（worker_protocol.py:30-42）；worker 環境 allowlist 6 變數、無 PATH（:45-49，真機驗證可 import arcpy，見 VALIDATION_STATUS）；Popen list args 無 shell（worker_process.py:24-28）；timeout kill（:33-36）；preview TTL 15 分鐘（mcp_tools.py:19,160-166）；核准前不建 durable run（execution_service 只在 accept 建 run）；工具白名單（tool_id != "buffer" → UNSUPPORTED_TOOL，worker:23-25）。

## 4. Go / No-Go

**No-Go（Phase 1 Buffer 垂直切片）**，進場前必須清：

1. SA-01 workspace 路徑白名單（P0）——含單元測試 + 真機穿越嘗試測試。
2. SA-02 距離單位/數值驗證（P0）——含單元測試。

商業發布前必須清：SA-03（授權 secret）、SA-04（LLM 出境邊界）。
Phase B 開始前必須清：SA-04。
其餘 SA-05~SA-10 排入 Phase 1/2 修補並補回归測試；未修不得在交付文件宣稱對應防護已到位。

> 本報告未執行任何動態測試；所有「安全」結論僅為靜態讀碼層級。真機安全驗證（權限、鎖定、並發）屬 QA 驗證計畫範圍，未完成前不得升級證據等級。
