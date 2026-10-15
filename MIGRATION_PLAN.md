# 架構遷移計畫

## Phase 0：盤點與契約凍結

1. 凍結 ArcMap 10.4.1 為第一實機目標。
2. 定義 Capability Profile、Tool Request、Tool Result、Workflow Result。
3. 將既有真機驗證案例列為不可退化測試。
4. 明確標記 Pro 為未驗證，不把 unit test 當成 real_machine 證據。

5. 已完成 `S0_BASELINE.md`；指定 agency role index 路徑不存在，依 `AGENTS.md` 五個角色職責完成初步審查。

## Phase 1：GIS Foundation

1. 將 ArcMap Bridge 包裝成新 Adapter backend。
2. 建立 Tool Registry，優先收納既有且已驗證的 GIS actions。
3. 將輸入/輸出路徑、座標系統、授權與 extension 檢查移入 Tool validation。
4. 將 Workflow Engine 接到 Registry 與 Adapter，不直接呼叫 ArcPy。
5. GUI/CLI 透過 Application Service 呼叫 Tool 或 Workflow。
6. 以 ArcMap 10.4.1 真機完成至少五個工具與一條 3–5 步 workflow 的驗收。

先決修正：統一 Application Service 的人工批准、移除未確認覆寫、修正 Worker 完整輸入讀取，再建立首個 `export_layout` 端到端流程。

## Phase 2：受控 AI

1. 保留 agnes 的 OpenAI-compatible client 作為目前測試 Provider。
2. 先實作受控 Tool Selection 與結構化參數，不導入 Ollama。
3. Planner 只能讀取 Registry 提供的工具，產生的 workflow 必須經 validation 與人工批准。
4. AI 失敗、unsupported capability、schema 不符時不得繞過 Registry。
5. 以相同固定案例產生可比較的 AI evaluation report。

## 不在目前範圍

- Ollama
- 任意 LLM-generated Python/ArcPy 執行
- 未經真機驗證的 ArcGIS Pro 生產承諾
- Multi-Agent、distributed workflow、報告生成整合

## v2.5 Phase 0 / 0.5 里程碑紀錄（2026-10-08）

### Completed

- 讀取唯一有效 SPEC v2.5 Part I–III；規格 SHA-256：`5A44402BCBBFA249411426ACA1A8B53D32AE49EB28A0B35CD1CAB2D1A106DD7A`。
- 完成 repository、GUI、ArcPy boundary、runtime、workflow、logging、config、packaging、tests、LLM/OSS 靜態稽核。
- 建立 v2.5 required architecture、contract、GUI 設計、matrix 與 release 文件初稿。

### Evidence

- 一般權限完整 pytest：807 passed、3 skipped、1 failed（檔案行數限制）。
- 受限沙箱 pytest：25 collection errors，已確認為 sandbox `Path.resolve()` ACL 限制。
- ArcGIS real-machine：本輪無執行證據，全部保留 NOT_TESTED。

### Failures / Remaining Risk

- `KNOWN_FAILURES.md` KF-001 到 KF-007；P0 是 raw ArcPy escape hatch、v2.5 durable contracts 與 Map Data Service 尚未實作。
- Phase 1 Gate 不可通過，見 `PHASE1_VALIDATION_REPORT.md`。

### Next Goal

在不全面重寫下，建立 Buffer 垂直切片的 project/command/event/run contract 實作與 tests；先處理檔案大小品質 gate，並在 ArcMap 10.4.1 真機取得 capability probe 證據。

## Phase 1 起始實作（2026-10-08）

- 移除 MCP `execute_raw_arcpy` 公開工具與 user-code template export；targeted tests 40/40 PASS。
- 新增 `application_contracts.py`：Project、Command、versioned ordered Event 與 duplicate/gap reducer；tests 5/5 PASS。
- 新增 `map_contracts.py`：analysis/display CRS 分離、renderer-neutral representation 與資料量 budget；tests 2/2 PASS。
- 新增 `run_store.py`：SQLite migration、WAL、交易、事件排序/replay 與 checkpoint；tests 2/2 PASS。
- 新增 `execution_service.py`：Buffer command 只在 approval、digest 與 capability 驗證通過後建立 durable plan/run；tests 2/2 PASS。
- 新增 `execution_supervisor.py`：將 Worker JSONL event 寫入 Run Store，並提供 timeout/cancel contract；tests 2/2 PASS。
- 新增 `worker_process.py`：ArcGIS-owned Python JSONL subprocess transport，拒絕 stdout 雜訊並於 timeout kill worker；tests 2/2 PASS。
- 新增 `arcmap_buffer_worker.py`：Python 2.7 compatible 的白名單 Buffer worker，含 output-exists 防護與完整 event sequence；fake ArcPy tests 2/2 PASS。
- 新增 `execution_runtime.py`：將 approved Buffer plan 由 worker transport 經 supervisor 寫入 Run Store，序號從 acceptance 後的 2 開始；mock integration 1/1 PASS。
- 新增 `output_commit.py`：File temporary-to-persistent promotion，拒絕覆寫及跨 volume promotion；tests 2/2 PASS。Run Store restart/replay test 通過（3 tests）。
- 新增 `recovery.py`：temporary root containment、檔案 cleanup 與 directory cleanup 拒絕；tests 2/2 PASS。
- 新增 `result_finalizer.py`：success promotion 與 failed/cancelled temporary cleanup 的 file lifecycle；integration test 1/1 PASS。
- 尚未建立 durable Run Store、Worker Protocol 實作、Buffer execution service 或 real-machine evidence；Phase 1 Gate 仍不可通過。

## Phase 0 第二輪複核（2026-10-13）

### 本輪完成

- 真機環境確認：ArcMap Desktop 10.4.1 + ArcGIS Python 2.7.14 可用；ArcGIS Pro 未安裝（推翻 2026-10-08 的部分 UNKNOWN）。
- KF-013（中文路徑 Buffer worker `UnicodeEncodeError`：Buffer 成功、輸出落盤，但 worker exit 1，客戶端只看得到 crash）已修復並真機驗證：`arcmap_buffer_worker.py` 的 `_write_events()` 明確以 UTF-8 byte 輸出事件 + 回歸測試 `tests/test_worker_unicode_transport.py`（2 tests）。
- 真機取得 7 項 real_machine PASS 證據（含 Dependency Isolation：`sanitized_worker_environment()` 只給 6 個環境變數、無 PATH，Py2.7 仍能 `import arcpy` 並完成 Buffer）。
- Phase 0.5 GUI 文件鏈：`GUI_USER_JOURNEYS.md`、`GUI_INFORMATION_ARCHITECTURE.md`、`GUI_SCREEN_INVENTORY.md`（S01–S14）已完成；wireframe / state matrix / error UX / backend contracts 由設計顧問補做中。
- 團隊重建：investigator / security-officer / qa-lead / designer 已恢復執行（安全稽核、QA 盤點與 POC 驗證計畫、測試不確定性根因、GUI 文件鏈）。

### 新發現 P0（阻擋 Phase 1）

- KF-008：v2.5 契約層全部原始碼未被 git 追蹤。
- KF-012：v2.5 契約層與產品未接線（presentation 層零引用）。
- KF-009 / KF-010：測試套件不具確定性（根因調查中）。
- KF-011：300 行限制測試掃描範圍與 ARCH.md §11 文字不一致（D-010：不豁免，先解決範圍不一致）。

### Phase 1 Gate 判定

- D-015 維持 **No-Go**。進場前必須清（2026-10-13 交叉證實；2026-10-14 KF-015 更新）：
  1. **KF-015 / SA-01**：~~workspace 路徑白名單缺失~~ → **已實作（unit + real_machine 5/5 PASS，主理人獨立驗收）**：`workspace_paths.py` 共用 helper + 三處 enforcement（worker input/output、`FileCommitStrategy.promote`、`ensure_legacy_mxd_path`/`ensure_pro_aprx_path`），`ARCGIS_WORKSPACE_ROOT` 未設定預設拒絕。剩餘：提交待使用者授權（D-017）；6 個環境變數 consumer 接線為追蹤後續項；`contracts.py`/`execution_service.py` 契約層路徑正規化未做（preview 期友善拒絕屬後續）。
  2. **SA-02**：~~距離單位/數值未驗證~~ → **已實作（unit + real_machine 5/5 PASS，主理人獨立驗收）**：`distance_contract.py` canonical dict + 邊界轉換器接受舊字串形式；單位白名單 meter/kilometer；缺鍵→VALIDATION_FAILED。剩餘：提交待使用者授權（D-020 同款）；舊棧四個字串產出端（LLM prompt/presets/adapters/MCP）不改，由 worker 轉換器在邊界接受。
  3. **KF-016 / G-06**：~~取消語意未實作~~ → **已實作（unit + integration，主理人獨立驗收）**：worker 檢查點取消（GP 前/後）+ daemon stdin watcher；transport 雙向（send_cancel/wait_finished/kill）；runtime cancel_run 完整階梯（合作→寬限→強制 kill→RUN_CANCEL_TIMEOUT→部分輸出清理）；KF-018 狀態推導一併修正（FINISHED 讀 payload.status）。真機取消演練如實記為不可取得（無長時 GP 作業）。剩餘：提交待授權；worker 被 kill 時半行輸出殘留的 recovery scan 為追蹤後續項。
  4. **KF-008**：~~v2.5 原始碼未進 git~~ → **全清**：代碼+測試 `71af322`（2026-10-13）；第二批六筆 `927c2a6`/`9e9e79e`/`d982928`/`151e906`/`f885944`/`00791fd`（2026-10-14：gitignore 排除+治理文件+root 產品碼+舊棧狀態+測試資產+deliverables 證據鏈）；**`git status --porcelain` 完成後為空**（D-023）。
  5. **KF-012**：~~契約層未接線進產品（presentation 零引用）~~ → **已接線（`5797fb0`，2026-10-15 記 RESOLVED）**：`composition_root.build_buffer_orchestrator()` 將 preview/execute/cancel 接線進 Application Orchestrator 入口，真機端到端 4/4 PASS（D-008 完成條件達成）。
- Next Goal：① ~~依 D-018/D-019 實作路徑邊界與 distance 契約~~——**已完成**（KF-015/SA-02 RESOLVED）；② ~~依 `GUI_POC_VALIDATION_REPORT.md` 檢查表逐項取得 real_machine 證據~~——**已收口**（24/29 PASS，5 項如實 NOT_TESTED，見該報告第 8 章結論）；③ 重跑 SPEC §66 的 22 項 Gate。
- 品質任務（D-014/D-016）：`ARCH.md` §11 改為全 repo 掃描敘述，8 個超限檔排拆檔（不收窄測試）；`.gitignore` 補 `.tmp/` 已完成。

## Phase 1 品質收口（2026-10-15）

### 本輪完成

- **KF-001 拆檔 8/8 全數完成**：D-014/D-016 排除的 8 個超限檔全部依邊界拆分，以「純代碼搬遷 + 主檔重新匯出」維持公開 API 與匯入路徑。最後兩檔見下表。
- **KF-017 真機腳本接線**：`tests/test_realmachine_scripts_wired.py`（55 行）以 subprocess 把 `realmachine_workspace_boundary_acceptance.py` / `realmachine_buffer_orchestrator_acceptance.py` 納入 pytest，無 ArcGIS runtime 時自動 skip。
- **pre-commit hook 三閘全綠**：ruff（`src tests`）All checks passed、mypy 65 source files Success、pytest **932 passed / 3 skipped / 0 failed**。

### 最後兩檔拆法（可複用模式）

| 檔案 | 行數變化 | 手法 |
|---|---|---|
| `src/arcgis_automation/adapters/arcpy_legacy_adapter.py` | 315→292 | `set_symbology` / `calibrate_raster` 兩個只用到 `self._arcpy` 的私有方法抽成模組層函式 |
| `src/arcgis_automation/adapters/arcpy_legacy_adapter_ops.py`（新） | 56 | 上兩函式實作 + `RasterCalibrateError` / `_SUPPORTED_SYMBOLOGY_PARAM` 定義；主檔重新匯出避免循環匯入 |
| `src/arcgis_automation/adapters/arcpy_legacy_data_sources.py` | 307→110 | 只留 add_layer 解析 + `apply_definition_query` |
| `src/arcgis_automation/adapters/arcpy_legacy_xy_table.py`（新） | 236 | `add_xy_table` 座標表格邏輯（含 `_build_points_from_csv` / `_sanitize_field` / `_arcgis_path` / `_arcgis_gp_path` / `xy_table_workbook_path` / `SpatialReferenceRequiredError`）；自給自足不回頭匯入 |

### Phase 1 Gate 重判條件現況

| 條件 | 狀態 |
|---|---|
| KF-015 / SA-01（路徑白名單） | RESOLVED |
| SA-02（距離契約） | RESOLVED |
| KF-016 / G-06（取消語意） | RESOLVED（真機取消演練如實記為不可取得） |
| KF-008（版本控制） | RESOLVED |
| KF-012（契約層接線） | RESOLVED |
| KF-001（300 行品質閘） | RESOLVED |
| KF-017（真機腳本接線） | RESOLVED |
| `GUI_POC_VALIDATION_REPORT.md` real_machine 證據映射 | **已收口（2026-10-15）**：29 項中 24 PASS（附證據）、5 NOT_TESTED（2.2 legacy preview real_machine 等級、2.4/3.5 GUI 態屬 Phase 2 重建、5.1/5.2 真機取消演練本機不可取得——均已如實判定性質，無假造） |
| SPEC §66 的 22 項 Gate 真機矩陣 | **首跑完成（2026-10-15，KF-004 範圍縮小）**：`tests/realmachine_phase1_gate_matrix.py` 17 項探針/驗收全 PASS；22 項中 18 PASS、1 PARTIAL（第 6 項 core tools 2/5）、3 項 NOT_TESTED（10 真機取消 KF-016、21 跨產品矩陣 KF-003、23 Claude review）。詳見 `PHASE1_VALIDATION_REPORT.md` |

→ D-015 的五項進場 P0 已全部清空，POC 證據映射已收口，Gate 矩陣首跑完成；Phase 1 Gate **重判仍為 No-Go**，剩餘卡點：① 第 6 項 add_layer/clip/intersection 真機驗收（3 工具）；② POC 5.1/5.2 真機取消演練需長時 GP 作業環境；③ 第 21/22 項跨產品/跨平台矩陣需 Pro runtime（KF-003）；④ Claude review 未執行。

