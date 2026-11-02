# SPEC v2.5 Canonical 達成進度驗證 — 2026-11-02

- **取證時間**：2026-11-02
- **規格來源**：`D:\新增資料夾\Portable_AI_GIS_SPEC_v2.5_Canonical_Execution_Edition.md`（12923 行；權威範圍＝PART I–III，§1–68；PART IV 為 v2.4 ARCHIVE，不執行）
- **方法**：規格文字 → 實作 → 測試 traceability；證據等級依 AGENTS.md R1–R8
- **總判定**：**Phase 0/0.5 完成；Phase 1 No-Go（且 ArcGIS 真機證據已 STALE）；Phase 2 部分；Commercial 未起步**

---

## 0. 一句話

> 文件層（33 份 PART III 交付）齊了，契約與單元層扎實。**卡在真機**：SPEC 是 ArcGIS 中心，但本機 ArcGIS GP 引擎已壞（轉 QGIS 雙棲，§18/§46 有授權），所以 §66 Phase 1 Gate 曾經拿到的 22/22 真機證據**現在過期**，而 QGIS 新路徑還沒有「產品入口×引擎」的全鏈真機證據。AI 層只有 §39 真正做完。

---

## 1. PART III 必要交付：**33/33 存在** ✅

全部 33 份文件都在 repo（`CURRENT_ARCHITECTURE` … `PRIVACY_NOTICE`）。這是**存在性** PASS；內容新鮮度另計（`VALIDATION_STATUS.md` 最後實質更新到 2026-10-16，QGIS 雙棲與本輪 §24/§39 進度**尚未回寫**，屬 R4 文件過期）。

---

## 2. 本輪三條規格的精確對照（§24 / §39 / §41）

### §39 Cloud AI Data Minimization — **MET**（unit 證據）

SPEC 要求 `CloudContextPolicy` 七個維度，逐條對上 `cloud_context_policy.py`：

| SPEC §39 維度 | 實作欄位 | 命中 |
|---|---|---|
| metadata allowed | `allow_metadata` | ✅ |
| path redaction | `redact_paths` | ✅ |
| field name handling | `keep_filenames` | ✅ |
| attribute sampling allowed? | `allow_attribute_sampling` | ✅ |
| geometry allowed? | `allow_geometry` | ✅ |
| customer identifier redaction | `redact_customer_identifiers` | ✅ |
| project name redaction | `redact_project_names` | ✅ |

**七維精確吻合。** Cloud 預設＝minimum necessary context ✅；Local Only 不同政策（`LOCAL_ONLY`，迴環位址偵測）✅。雙 provider 都接線（`openai_compatible_client` + `gis_analyst_client`）。18 條單元測試。
- 關於前次我標的「`allow_metadata` 等三旗標是宣告非開關」：**SPEC §39 只要求 policy 記錄這些維度 + 預設最小脈絡，並未要求它們是可執行開關**。故實作的誠實立場（管線本就不送屬性/幾何）**符合規格文字**。前次的 UNVERIFIED 於此解除 → **MET**。
- §67 Phase 2 Gate 的「Cloud minimization policy」✅、「Local Only zero outbound」結構面 ✅（迴環不外送）。

### §24 Execution Queue — **PARTIAL（1/4）＋ 一個需真機背書的偏離**

SPEC §24 要求加入四件：`WorkspaceLock` / `RuntimeLane` / `QueuePriority` / `Cancellation`，且**預設＝per-runtime serialized lane；只有經實機證據才允許並行**。

| SPEC 要件 | 狀態 | 證據 |
|---|---|---|
| WorkspaceLock | ✅ 做了 | `workspace_lock.py`（O_EXCL＋pid 回收，實測探針），本輪 commit `b75b764` |
| RuntimeLane（可見/背景分流 serialized lane） | ❌ 未做 | commit message 自承 |
| QueuePriority | ❌ 未做 | commit message 自承 |
| Cancellation | 🟡 散落既有（worker cancel／visible cancel），非 §24 統一佇列層 | — |

⚠️ **規格偏離（需裁決）**：SPEC §24 預設是 **per-runtime** 序列化，**並行要先有實機證據**。實作選 **per-project-file** 粒度（handoff 探針證明不同專案不互擋）——這等於**允許了同引擎跨專案並行**，而 SPEC 把並行明確閂在「實機證據」後面。目前**沒有** QGIS/ArcGIS 同引擎雙專案並行安全的真機證據。
→ 判定：§24 **PARTIAL**；per-project 偏離屬合理工程論證（docstring 有），但**規格合規上需要一份真機並行安全證據或一筆 ACCEPTED 決策背書**，否則是「比規格預設更寬鬆」。

### §41 Portable Agent Feature Baseline — **NOT MET**（Phase 2 待辦）

SPEC §41 核心能力：`basic chat` / **`tool/function calling`** / **`JSON-schema arguments`** / `sequential tools` / `typed workflow draft` / `error interpretation`。

- 實作現況：LLM 走 **prompt 內嵌 JSON**（`_PLAN_SYSTEM_PROMPT` 要模型只回 JSON），**無原生 function/tool calling**（`grep tool_calls/function_call/tool_choice/response_format` 在 src 零命中），**無 typed WorkflowDraft 經 function calling**。
- handoff §5.3 建議「不切換 tool calling、先建 `tool_schemas.py`」——方向我無反對，但**就 §41 規格字面，function calling + JSON-schema arguments 是核心、目前未達**。
→ 判定：**NOT MET**，屬 Phase 2。

### §40 Provider / Model Capability Profile — **NOT MET**（只有文件）

- SPEC §40 要記錄 provider / model / **model digest** / tool calling / structured output / streaming / parallel tool calls / context limit / **verified_at** / **eval dataset version**。
- 實作裡的 `contracts.py::CapabilityProfile` 是**引擎**能力（ArcGIS/QGIS 支援哪些 action），**不是** §40 的 provider/model profile。`PROVIDER_MODEL_CAPABILITY_MATRIX.md` 文件存在但無對應 runtime 實作。
→ 判定：**NOT MET**。

---

## 3. 三道閘門（§66 / §67 / §68）

### §66 Phase 1 Gate — **No-Go；且既有真機證據 STALE（R4）**

- 歷史高點（`PHASE1_VALIDATION_REPORT.md` / `VALIDATION_STATUS.md` 2026-10-15~16）：ArcGIS 10.4.1 路徑 **22 項矩陣真機全 PASS**（偵測/arcpy probe/依賴隔離/Unicode/cancel 10k點500m/S3 四步鏈/output commit/lock…）。
- **但 Gate 當時即判 No-Go**：第 21 項跨產品矩陣（需 ArcGIS Pro）、第 22 項平台矩陣（需其他平台）本機不可測，NOT_TESTED 不當 PASS。
- **現在更差**：記憶與近況顯示本機 **ArcGIS GP 引擎已壞**（realmachine worker 大量 timeout＝GP 引擎層故障，非程式回歸）。依 R1/R4，>24h 且引擎已不運行的真機證據一律 **STALE**，不能再引用為 PASS。
- QGIS 新路徑：`QgisAdapter` 直呼 buffer/reproject/dissolve 有真機證據（EPSG:3826 外擴 300m），**但不是產品入口**；經 `run_workflow`/MCP/GUI 的全鏈真機證據缺。
→ **Phase 1 Gate：NOT PASS。** 需在可用引擎（QGIS）上重取「產品入口 × 引擎」全鏈真機證據。

### §67 Phase 2 Gate — **NOT PASS（多項缺）**

| 要件 | 狀態 |
|---|---|
| OpenAI provider | 🟡 prompt-JSON client 在，但非 §41 function calling |
| Ollama provider | ❌ 無實作（src 僅註解提及） |
| Provider Capability Profile（§40） | ❌ 無實作 |
| Portable Agent Baseline（§41） | ❌ function calling 未做 |
| Untrusted context defense | 🟡 §39 路徑 token 化部分覆蓋，未見完整 prompt-injection 防線 |
| Cloud minimization policy（§39） | ✅ |
| Local Only zero outbound | ✅（結構面） |

### §68 Commercial Release Gate — **NOT PASS（未起步）**

授權（perpetual/offline/device transfer/key rotation）、簽章更新、SBOM/CVE、EULA/Privacy/Support/Upgrade policy、Windows code signing、diagnostic repro manifest——**文件層多半在**（`THIRD_PARTY_LICENSES`/`SUPPORTED_ENVIRONMENTS`/`UPGRADE_POLICY`/`PRIVACY_NOTICE`…），**實作層大致未起步**。

---

## 4. 一張總表

| 範圍 | SPEC | 判定 | 最硬的缺口 |
|---|---|---|---|
| 文件交付 | PART III | ✅ 33/33 存在 | 新鮮度：狀態文件未回寫 QGIS/本輪進度（R4） |
| Phase 0/0.5 | §65 | ✅ 完成 | — |
| 執行佇列 | §24 | 🟡 1/4 | RuntimeLane/QueuePriority 未做；per-project 並行需真機背書 |
| ArcGIS 鎖 | §25 | 🟡 | 5 種鎖分類/診斷/安全重試大多未見；本機引擎壞無法真機驗 |
| 雲端最小化 | §39 | ✅ MET | 殘留 `keep_filenames`（客戶名檔名仍外送，已記錄待背書） |
| Provider Profile | §40 | ❌ | 無 runtime 實作 |
| Portable Baseline | §41 | ❌ | 無原生 function calling |
| Phase 1 Gate | §66 | ❌ No-Go | ArcGIS 真機 STALE；QGIS 全鏈真機缺 |
| Phase 2 Gate | §67 | ❌ | Ollama/§40/§41 缺 |
| Commercial Gate | §68 | ❌ | 授權/簽章/SBOM 實作未起步 |
| 可見模式（QGIS） | §14/§18 衍生 | ⛔ 未驗收 | Task #11 六缺陷（4.3/4.4 P1 資料遺失/孤兒）仍 OPEN；真機 NOT RUN |

---

## 5. 下一步（依規格優先序，給可執行目標）

1. **回寫狀態文件**（R4 必要）：把 QGIS 雙棲與本輪 §24/§39 進度補進 `VALIDATION_STATUS.md`，標證據等級；否則審查看到的是過期全綠。
2. **§66 重取真機**：在 QGIS（可用引擎）上，對至少一個產品入口（`run_workflow`）跑「read_state → propose（不寫正式輸出）→ 確認 → confirm」全鏈，留 24h 內證據。
3. **§24 補 RuntimeLane** 或**為 per-project 並行補一筆 ACCEPTED 決策**（二擇一），消掉「比規格預設寬鬆」的合規缺口。
4. 可見模式要能宣稱可用，**先做 Task #11 的 4.3＋4.4**（P1 資料遺失/孤兒），這兩項有實測 0/20 佐證。

---

## 6. 本輪更新（2026-11-02 續）：§24 / §40 / §41 已實作

使用者指示執行 §24、§40、§41、§66、§67、§68。可寫碼的三項已完成並各自過閘門
（ruff → mypy → 全集 pytest）；§66/§67/§68 是**環境/法務證據卡住的閘門**，本輪
只能推進它們的 codeable 前置，無法在本機蓋 PASS（理由見下）。

| SPEC | 先前 | 現在 | 證據 |
|---|---|---|---|
| §24 Execution Queue | 🟡 1/4（只 WorkspaceLock） | ✅ **4/4** | WorkspaceLock + RuntimeLane + QueuePriority + Cancellation；commit `807413a`；全集 1588 passed |
| §40 Provider Profile | ❌ 只有文件 | ✅ **已實作** | `provider_profile.py`（§40 列舉全覆蓋、三態能力、三件套 verified、digest 綁版）；commit `445b5ac` |
| §41 Portable Baseline | ❌ | 🟡 **單一真相已建**（function calling 依決策暫不切） | `tool_schemas.py`（22 action 目錄 + json_schema arguments）；commit `02df6f4`；契約測試機械化 6-vs-29 |

### §24 達成細節（unit 等級）
- `file_mutex.py` 抽出跨行程鎖原語（單一真相），`workspace_lock` 瘦身為薄包裝，
  跨行程互斥驗收題不變。
- `runtime_lane.py`：per-runtime 序列化車道（SPEC 預設），同引擎不同專案**排隊**
  而非報忙；QueuePriority 行程內優先序（可見模式最高）；CancelToken 排隊可取消。
- 前次標的「per-project 並行比規格寬鬆」**已消除**：預設序列化，並行需明確開
  `ARCGIS_RUNTIME_ALLOW_PARALLEL`（SPEC「並行須實機證據」的落地）。
- ⚠️ 證據等級＝**unit**（執行緒＋子行程驗收），非 real_machine——車道正確性可復現，
  但「序列化真的保護了 ArcGIS/QGIS 併發寫」仍待真機（R1 分開報告）。

### §41 達成範圍與**刻意未做**
- 已做：單一真相目錄 + `json_schema()` 輸出（§41「JSON-schema arguments」落地）、
  別名單源化、prompt↔目錄一致性由測試釘死。
- **未做（依使用者選定路線）**：原生 tool/function calling 的切換、typed
  WorkflowDraft 的完整型別鏈、`error interpretation` 迴圈。§41 baseline 的
  「function calling」字面能力**尚未達**，只是備好了可餵的 schema。故 §41 仍標 🟡。

### §66 / §67 / §68 為何不能在本機蓋 PASS（如實記錄，非規避）
- **§66 Phase 1 Gate**：要真機證據。ArcGIS GP 引擎本機已壞、Pro 未裝、無其他平台
  → 第 21/22 項結構性 `NOT_TESTED`。SPEC 明寫「No NOT_TESTED as PASS」。可在 QGIS
  重取**單引擎**全鏈證據（那是獨立的真機工作），但整個 Gate 不可能在此機過。
- **§67 Phase 2 Gate**：§40 已備、§41 單一真相已備，但仍缺 **Ollama provider 實作**、
  **真實 LLM eval**（hallucination target／tool selection target／argument target，
  需 §50 Golden Dataset 跑分）、以及 §41 的 function calling 決策落地。這些要真跑
  模型，不是純寫碼可宣稱。
- **§68 Commercial Gate**：永久授權、Windows 程式碼簽章憑證、SBOM/CVE、EULA/隱私
  法務——大半非單一 coding session 能產出，且需外部憑證與法務審閱。

### 下一步（可執行、依序）
1. §67 往前：實作 Ollama OpenAI-compatible client（接 `cloud_context_policy`
   的 Local Only），並用 `ProviderProfileStore.record_verification` 記一次真跑結果。
2. §50 Golden Dataset 跑分管線，才能談 §67 的 eval targets。
3. §66：在 QGIS 上重取一個產品入口（`run_workflow`）的全鏈真機證據（24h 內）。
4. 回寫 `VALIDATION_STATUS.md`（本輪 §24/§40/§41 + QGIS 進度），解除 R4 文件過期。

---

*本報告只對支持得了的主張評分；production 驗收責任在專案 owner。ArcGIS GP 引擎可用性屬機器層（R1），與程式碼正確性嚴格分開。*
