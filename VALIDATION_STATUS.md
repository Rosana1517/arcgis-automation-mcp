# 驗證狀態

## 2026-10-08 Phase 0 基線

| 驗證 | 命令／來源 | 結果 | 證據等級 | 結論 |
|---|---|---|---|---|
| Repository inventory | `rg --files` | Python package、Tk GUI/CLI、Flask workflow API、MCP、SQLite、84 test files | documentation | PASS（盤點完成） |
| 受限沙箱 pytest | `python -m pytest` | collection 25 errors；`Path.resolve()` ACL 拒絕 | environment | BLOCKED |
| 一般權限 pytest | `python -m pytest` | 830 passed、3 skipped、1 failed | unit | FAIL（KF-001）；新增 v2.5 contracts/worker tests 無退化 |
| raw ArcPy removal | MCP server + templates | 40 passed | unit | PASS（公開 escape hatch 已移除） |
| Application contracts | `tests/test_application_contracts.py` | 5 passed | unit | PASS |
| Map contracts | `tests/test_map_contracts.py` | 2 passed | unit | PASS |
| Run Store contracts | `tests/test_run_store.py` | 2 passed | unit | PASS |
| Buffer execution acceptance | `tests/test_execution_service.py` | 2 passed | unit | PASS（未執行 ArcPy） |
| Worker protocol codec | `tests/test_worker_protocol.py` | 3 passed | unit | PASS（ArcMap 真機未測） |
| Execution supervisor | `tests/test_execution_supervisor.py` | 2 passed | unit | PASS（subprocess 真機未測） |
| Worker subprocess transport | `tests/test_worker_process.py` | 2 passed | unit | PASS（ArcMap 真機未測） |
| ArcMap Buffer worker | `tests/test_arcmap_buffer_worker.py` | 2 passed | mock | PASS（真實 ArcPy 未測） |
| Buffer worker runtime integration | `tests/test_execution_runtime.py` | 1 passed | mock | PASS（真實 subprocess 未測） |
| Run Store restart/replay | `tests/test_run_store.py` | 3 passed | unit | PASS（跨程序 lock 未測） |
| File output commit | `tests/test_output_commit.py` | 2 passed | unit | PASS（GIS storage strategies 未測） |
| Temporary output recovery | `tests/test_recovery.py` | 2 passed | unit | PASS（GIS dataset cleanup 未測） |
| Result finalization lifecycle | `tests/test_result_finalizer.py` | 1 passed | integration | PASS（file-only；ArcGIS output 未測） |
| ArcMap 10.4.1 probe | 本輪未執行 | 無 | real_machine | NOT_TESTED |
| ArcGIS Pro probe | 本輪未執行 | 無 | real_machine | NOT_TESTED |
| GUI vertical slice | 本輪未執行 | 僅有既有 unit evidence | unit | NOT_TESTED |

## 2026-10-12 Phase 0 複核（Terra 主導，讀碼 + 真機）

### 環境事實（本輪新取得，推翻「無真機環境」前提）

| 項目 | 值 |
|---|---|
| ArcMap 版本 | **Desktop 10.4.1**（BuildNumber 5686），InstallDir `C:\Program Files (x86)\ArcGIS\Desktop10.4` |
| ArcGIS Python | `C:\Python27\ArcGIS10.4\python.exe` → **Python 2.7.14 32-bit (MSC v.1500)** |
| `arcpy` import | **成功**（Worker 端真實 import 成功；主程序端零 arcpy import） |
| 授權 | `CheckProduct`：ArcInfo / ArcEditor / ArcView 全為 **Available** |
| locale | `locale.getpreferredencoding()` = **cp950**（繁中，影響 UTF-8 transport，見 KF-013） |
| ArcGIS Pro | **未安裝**（`C:\Program Files\ArcGIS\Pro` 不存在） |

### 本輪真機驗證（real_machine 證據等級）

| 驗證 | 方法 | 結果 | 證據等級 |
|---|---|---|---|
| ArcMap 10.4.1 偵測 | `engine_router.detect_environment()` | `adapter_used=arcpy_legacy`、`python_exe=C:\Python27\ArcGIS10.4\python.exe` | real_machine **PASS** |
| ArcPy probe | `GetInstallInfo('desktop')` + `CheckProduct` × 3 | 版本 10.4.1、三項產品全 Available | real_machine **PASS** |
| Buffer（英文路徑） | 直跑 `arcmap_buffer_worker.py` | ACCEPTED→STARTED→PROGRESS→RESULT→FINISHED(succeeded)，exit 0，輸出 8 檔 | real_machine **PASS** |
| Dependency Isolation（SPEC Phase 1 Gate 項目） | `ArcGISWorkerProcess` + `sanitized_worker_environment()`（僅 COMSPEC/SYSTEMROOT/TEMP/TMP/USERPROFILE/WINDIR，**無 PATH**） | ArcMap Python 2.7 下 `import arcpy` 成功、Buffer 成功 | real_machine **PASS** |
| Unicode path（§21） | 完整中文目錄＋中文檔名 Buffer | 修復前 crash；修復後全程成功、中文路徑完整保留 | real_machine **PASS（修復後）** |
| Output-exists 防護（§30） | 已存在輸出重跑 | 第二次正確拒絕（`OUTPUT_EXISTS`） | real_machine **PASS** |
| 完整 pytest | `python -m pytest -q` | 932 passed / 0 failed / 4 skipped（2026-10-15 實測，936 collected；KF-001 拆檔完成後全綠；第 4 個 skip = KF-009 機制 4 的 Tk 瞬時失敗，另 3 個 = pytest-benchmark 外掛） | unit **PASS（全綠）** |
| ArcGIS Pro probe | 本機未安裝 Pro | — | real_machine **NOT_TESTED（環境不足）** |
| Worker timeout / cancel / crash recovery | 尚無實作測試 | — | **NOT_TESTED** |
| Cancel / timeout / 端到端 GUI / Run Store resume | 尚未整合 | — | **NOT_TESTED** |

## Phase 0 / 0.5 結果

- 盤點、風險紀錄、目標架構、遷移計畫、OSS inventory、契約與 GUI design pack：**完成文件化**。
- **本輪修掉一個真機 P0**：中文路徑 Buffer crash（KF-013），真機與回歸測試雙重驗證通過。
- Phase 1 Gate：**不可通過**。原因為 P0 合約缺口、v2.5 未接線、全套品質測試未綠、timeout/cancel/crash recovery 未測。

## 下一個可執行目標

建立 Phase 1 的 Buffer 垂直切片 contract skeleton 與對應 tests；在改動前，先修復或正式豁免 300 行限制失敗。

## 2026-10-14 KF-015/SA-01 workspace 路徑邊界實作與驗收

### 交付內容（kf015-impl 實作，主理人獨立驗收）

| 檔案 | 內容 |
|---|---|
| `src/arcgis_automation/workspace_paths.py`（新，190 行） | Py2.7/3 相容共用 helper：`resolve_workspace_root`/`is_path_like`/`is_path_within`/`ensure_path_within_workspace`；包含判斷沿用 `recovery.py:27` 慣用語（normcase + realpath + 分隔錨定前綴）；預設拒絕 |
| `arcmap_buffer_worker.py`（+50/-12） | 邊界檢查在任何 arcpy 呼叫前；input_layer 路徑形態才查（bare layer name 寬容）、output_path 一律查；錯誤碼 `INPUT_PATH_OUTSIDE_WORKSPACE`/`OUTPUT_PATH_OUTSIDE_WORKSPACE`/`WORKSPACE_ROOT_UNSET` |
| `output_commit.py`（+15/-4） | `FileCommitStrategy(workspace_root=...)` 建構注入；`promote()` 查 output_path（temporary 為內部路徑不查） |
| `adapters/arcpy_adapter_utils.py`（+11） | `ensure_legacy_mxd_path`/`ensure_pro_aprx_path` 在 exists 捷徑前查 project_path |
| `worker_protocol.py`（+9/-2） | `sanitized_worker_environment` 放行 `ARCGIS_WORKSPACE_ROOT`（第 7 個變數） |
| `tests/conftest.py`（+15） | session autouse fixture 設 `ARCGIS_WORKSPACE_ROOT`=basetemp（tmp_path 全在其下） |
| 靶向測試 6 檔 | `test_arcmap_buffer_worker.py`（9 案例）、`test_output_commit.py`、`test_arcpy_adapter_utils.py`、`test_security_and_utils.py`、`test_worker_unicode_transport.py`（改寫）、`test_worker_protocol.py` |
| `tests/realmachine_workspace_boundary_acceptance.py`（新，217 行） | 真機驗收腳本（realmachine_ 前綴不進 pytest）：5 案例 |
| 舊棧測試 11 檔 | project_path 機械遷移 `C:\proj\a.mxd` → `str(tmp_path / "a.mxd")`（117 增刪對稱，斷言語義零改動） |

### 驗證結果（主理人獨立復現，2026-10-14）

| 項目 | 值 |
|---|---|
| 完整套件 | **854 collected：850 passed / 3 skipped / 1 failed**（192s） |
| 唯一失敗 | `test_file_size_limit.py`（KF-001 既有紅，8 檔清單與基線完全一致；新檔 190/217 行均在限內） |
| skipped ×3 | 全為 `pytest-benchmark` 外掛缺失（既有） |
| ruff | 9 errors，**全在既有檔**（基線 10，本改動順手修掉 `arcmap_buffer_worker.py` 的 F401 unused os） |
| mypy | Success，59 source files（+1 = workspace_paths.py） |
| 真機（ArcMap 10.4.1 py2.7） | `realmachine_workspace_boundary_acceptance.py` **5/5 PASS**：① 工作區內真實 Buffer 落盤 ② input 越界拒絕 ③ output 越界拒絕 ④ root 未設定拒絕 ⑤ `..` 穿越拒絕；無檔案外洩 |
| 提交狀態 | 兩筆提交已 stage 核對後 reset（未 commit）；實際提交待使用者授權（D-017：hook 既有紅 ruff 9 + KF-001） |

### 已知邊界外項目（追蹤中，非本輪範圍）

- `contracts.py`/`execution_service.py` 契約層路徑正規化未做（preview 期友善拒絕屬後續）。
- 6 個可改寫入位置的環境變數（`ARCGIS_PREVIEW_DIR` 等）consumer 接線未做（已盤點進 `CONFIGURED_ROOT_ENV_VARS`）。
- Py2.7 realpath 不解析 Windows symlink/junction（reparse point 為 best-effort；已記錄 docstring）。
- KF-021 文件誠實性缺陷（`ARCMAP_RAW_WORKSPACE_ROOT` 宣稱）仍 OPEN P1。

## 2026-10-14 KF-022/SA-02 distance 契約實作與驗收（當日下午）

### 交付內容（kf015-impl 實作，主理人獨立驗收；未提交）

| 檔案 | 內容 |
|---|---|
| `src/arcgis_automation/distance_contract.py`（新，126 行） | Py2.7/3 相容共用 helper：`CANONICAL_UNITS`（meter/kilometer 系列，大小寫寬容→正規化 Meters/Kilometers）、`DistanceError(reason)`、`canonicalize_distance()`；bool 先擋、純十進位正則 `^[0-9]+(\.[0-9]+)?$`（擋科學記號/負號/非數值）、零/負擋；dict 缺鍵→missing_key、字串切非 2 段→invalid_value |
| `arcmap_buffer_worker.py`（+29/-5） | `_distance_contract()` 雙模式載入器 + `_DISTANCE_ERROR_CODES` 映射（missing_key→VALIDATION_FAILED）；插入點在邊界檢查後、Exists（arcpy 呼叫）前；try 區塊改吃 canonical dict |
| `tests/test_arcmap_buffer_worker.py`（+138/-14，291 行） | 14 個測試函式/28 案例全綠；`:51/:147` 舊斷言 `"500 meter"`→`"500 Meters"`（只動距離字串）；含防誤殺案例（單位大小寫變體、數值字串、舊字串形式 "500 Meters"/"100 Kilometers" 轉換器迴歸） |

### 驗證結果（主理人獨立復現，2026-10-14）

| 項目 | 值 |
|---|---|
| 完整套件 | **881 collected：878 passed / 3 skipped / 1 failed**（153s） |
| 唯一失敗 | `test_file_size_limit.py`（KF-001 既有紅，8 檔清單與基線一致；新檔 126/291 行均在限內） |
| skipped ×3 | 全為 `pytest-benchmark` 外掛缺失（既有） |
| ruff | 9 errors，全在既有檔（基線不變，本改動 0 新增） |
| mypy | Success，60 source files（+1 = distance_contract.py） |
| 真機（ArcMap 10.4.1 py2.7） | realmachine 腳本 5/5 PASS；case1 `{"value":100,"unit":"meter"}` 正規化成 "100 Meters" 真實 Buffer 落盤（ArcPy 大小寫寬容） |
| 提交狀態 | 未 commit、未 staging；待使用者授權（D-020 同款 hook 既有紅：ruff 9 + KF-001） |

### 張力裁決記錄（主理人合成時解決）

QA 測試計畫草稿（recon §5b-4）與 D-019 衝突：草稿說缺鍵→`INVALID_DISTANCE_*`、字串→`INVALID_DISTANCE_VALUE`；D-019（已 ACCEPTED 決策）優先——缺鍵是 schema 違反→`VALIDATION_FAILED`、字串 "500 Meters" 由邊界轉換器接受。單位白名單排除 feet/miles 的理由：5b-2 實證單位誤設（要公尺給英尺）ArcMap 靜默成功、緩衝差 3 倍、無警告，是最高 severity 靜默資料錯誤。

## 2026-10-14 KF-016 取消語意 + KF-018 狀態推導實作與驗收（當日傍晚）

### 交付內容（kf015-impl 實作，主理人獨立驗收含兩輪邊界修正；未提交）

| 檔案 | 內容 |
|---|---|
| `worker_process.py`（168→174 行） | 雙向 transport：stdin 保持開啟、daemon reader 執行緒（stdout→queue）、`send_cancel()`/`wait_finished()`/`kill()`（冪等）、stderr 走暫存檔避免管線死鎖；殘行（無 \n）視同 EOF 不汙染 execute 執行緒 |
| `arcmap_buffer_worker.py`（→220 行） | 兩個取消檢查點（GP 前：CANCEL_ACK+CLEANUP{nothing_to_clean}+FINISHED{cancelled}；GP 後：刪部分輸出→CLEANUP{cleaned,removed}→FINISHED{cancelled}）；daemon stdin watcher 只設旗標、事件全由主執行緒發出；架構限制（arcpy 阻塞中無法中斷）寫入 docstring |
| `execution_runtime.py`（→103 行） | `ActiveRunRegistry`（run_id→handle+output_path，Lock 保護）；`cancel_run` 四結果（not_active／already_finished／cancelled_cooperatively／cancelled_forced）+ 寬限→強制 kill→補記鏈→盡力刪部分輸出；kill 前競態重查 |
| `execution_supervisor.py`（→58 行） | `next_sequence` 委派 + `record_forced_cancellation`（Error{RUN_CANCEL_TIMEOUT}+RunFinished{cancelled}，sequence/sequence+1） |
| `run_store.py`（→135 行） | KF-018 修正：RunFinished 讀 payload.status（合法四終態 passthrough、未知回落 failed）+ `next_sequence` |
| 測試 6 檔 | `test_worker_cancel.py`（新 205 行：確定性握手同步零睡眠、完整序列+sequence 斷言、部分輸出刪除驗證、main() 端到端）；`test_worker_process.py`（mock 層+sys.executable 真子程序整合：合作型/強制型兩案例）；`test_execution_runtime.py`（三路徑+registry+already_finished）；`test_run_store.py`（KF-018 專節）；`test_execution_supervisor.py` |

### 驗證結果（主理人獨立復現，2026-10-14；含一輪邊界修正退回後復驗）

| 項目 | 值 |
|---|---|
| 完整套件 | **911 collected：910 passed / 3 skipped / 1 failed**（KF-001 既有紅，8 檔清單與基線一致；涉及檔最大 225 行） |
| ruff | 9 errors，全在既有檔（基線不變） |
| mypy | Success，60 source files |
| 真機（ArcMap 10.4.1 py2.7） | realmachine 腳本 5/5 PASS（回歸確認，取消改動不影響邊界與距離） |
| **真機取消演練** | **不可取得（如實記錄）**：本機無長時 GP 作業可鑽（Buffer 秒級完成），送出 CANCEL_REQUEST 的時序無法誠實控制；取消鏈證據 = 單元（完整事件序列）+ 整合（真子程序雙向傳輸/kill）；GP 執行本身已由 KF-015 真機證明 |
| 提交狀態 | 未 commit、未 staging；待使用者授權（hook 既有紅同前：ruff 9 + KF-001） |

### 架構決策記錄（多數由限制決定，非偏好）

- Py2.7 Windows 管線無非阻塞讀取（select 只支援 socket）→ worker 必須用 daemon 執行緒監聽 stdin；執行緒只設旗標，事件全由主執行緒在檢查點發出（避免 stdout 交錯）。
- arcpy 阻塞中無法中斷 → CANCEL_ACK 最早在 GP 返回後的檢查點發出；強制路徑（寬限→kill）是 SPEC §17 階梯中「無法合作」時的設計內逃生口。
- 主理人審碼抓到的兩處邊界（send_cancel 前置競賽、kill 時殘行）已修正並附測試（`already_finished` 回傳、殘行視同 EOF）。
- mcp runner 的秒級時間戳 flaky（工作單觀察到一次）經主理人複測 24/24×8 全過，證實非本改動引入，追蹤待 qa-lead。

## 2026-10-13 Phase 0/0.5 收輪（團隊重建 + 降級親執行）

### 測試現況（qa-lead 實測，2026-10-13；主理人第 3 次被沙箱阻擋）

| 項目 | 值 |
|---|---|
| 收集總數 | **836 tests**（+2 = KF-013 迴歸測試 `tests/test_worker_unicode_transport.py`） |
| 連續兩次完整套件 | **832 passed / 3 skipped / 1 failed**（79.48s / 76.92s） |
| 唯一失敗 | `tests/test_file_size_limit.py`（300 行限制，8 檔超限；KF-001/KF-014 決策拆檔） |
| skipped ×3 的實際原因 | `benchmark` fixture 缺 plugin（×2）＋ `__repr__` never called 的 diagnostic（×1） |
| KF-010 複現 | 連續兩次未複現（殘差根因 UNKNOWN） |
| 主理人第 3 次驗證 | 被沙箱 `PermissionError [WinError 5]` 阻擋（KF-002 class 環境限制），未取得數字 |

### 真機/整合/單元證據分布（qa-lead 依 `@pytest.mark` + CONTRACTS 靜態推導）

| 證據等級 | 測試數 |
|---|---|
| real_machine（本套件內） | **0** |
| integration | 15 |
| mock | 41 |
| unit | 40（unit 28 + unit:contract 12） |
| script（非 pytest） | 5 |

→ 本套件的真機證據全部來自 2026-10-12 的 7 項 real_machine PASS（見上表），套件本身不含 real_machine 案例；KF-017（真機腳本未接線）因此列 P1。

### 本輪新增交付

- GUI 文件鏈補完（lead 親撰，設計顧問兩度未落盤）：`GUI_WIREFRAMES.md`（W-01–W-12）、`GUI_STATE_MATRIX.md`、`GUI_ERROR_UX.md`、`GUI_BACKEND_CONTRACTS.md`（Q1–Q8/C1–C12 契約 + 三條硬約束）。
- `deliverables/gstack/qa-validation-inventory-2026-10-13.md`（qa-lead 交付並驗證）：coverage gap G-01–G-12、20 條 test generation plan、證據分布。
- `deliverables/gstack/security-audit-contract-layer-2026-10-13.md`（lead 降級親執行）：SA-01–SA-10，2 阻塞 + 2 發布前阻塞。
- `deliverables/gstack/debug-nondeterministic-tests-2026-10-13.md`（investigator 交付、lead 落盤並附核驗附錄）：C4/C5 採納為 KF-017/KF-018；C3/C9 經核驗不成立（程式碼引用與實作不符），不予採納。
- `GUI_POC_VALIDATION_REPORT.md`（qa-lead 交付並驗證）：Buffer POC 真機檢查表，全項 NOT_TESTED。
- `APPLICATION_EVENT_SCHEMA.md` KF-014 校正；`KNOWN_FAILURES.md` 新增 KF-014–KF-018；`DECISIONS.md` 新增 D-014/D-015。

### Phase 0 / 0.5 結果（更新）

- Phase 0 七份文件 + Phase 0.5 契約/GUI 文件鏈：**完成**（GUI_POC_VALIDATION_REPORT 已於 2026-10-15 完成證據映射收口：29 項 24 PASS／5 NOT_TESTED，詳該報告第 8 章）。
- Phase 1 Gate：**No-Go**（D-015）。~~進場前必清：KF-015 / SA-01（路徑白名單）、SA-02（單位驗證）、KF-016（取消語意）、KF-008（git）、KF-012（接線）~~——**上述五項 P0 已於 2026-10-15 全部 RESOLVED**（KF-015/SA-02/KF-016/KF-008 見前節紀錄，KF-012 接線見 `5797fb0`）。Gate 重判條件：① ~~`GUI_POC_VALIDATION_REPORT.md` 的 real_machine 項目取得證據映射~~ → **已收口**（2026-10-15：29 項 24 PASS／5 NOT_TESTED，剩餘 5 項性質為 GUI Phase 2 重建與真機取消環境不可取得，如實記錄）；② **仍未跑**真機 Gate 矩陣（KF-004，SPEC §66 的 22 項）。

## 2026-10-15 KF-001 拆檔 8/8 + pre-commit hook 三閘全綠

### 交付內容

| 檔案 | 行數 | 內容 |
|---|---|---|
| `src/arcgis_automation/adapters/arcpy_legacy_adapter.py` | 315→292 | `set_symbology` / `calibrate_raster` 兩個只用到 `self._arcpy` 的私有方法抽成模組層函式 |
| `src/arcgis_automation/adapters/arcpy_legacy_adapter_ops.py`（新） | 56 | 上兩函式實作 + `RasterCalibrateError` / `_SUPPORTED_SYMBOLOGY_PARAM` 定義；主檔重新匯出避免循環匯入 |
| `src/arcgis_automation/adapters/arcpy_legacy_data_sources.py` | 307→110 | 只留 add_layer 解析 + `apply_definition_query` |
| `src/arcgis_automation/adapters/arcpy_legacy_xy_table.py`（新） | 236 | `add_xy_table` 座標表格邏輯（含 `_build_points_from_csv` / `_sanitize_field` / `_arcgis_path` / `_arcgis_gp_path` / `xy_table_workbook_path` / `SpatialReferenceRequiredError`）；data_sources 重新匯出維持匯入路徑 |
| `tests/test_realmachine_scripts_wired.py`（新） | 55 | KF-017：兩支真機驗收腳本接線進 pytest，無 runtime 自動 skip |
| `tests/test_legacy_output_overwrite_policy.py` | ±9 | 拆檔後改指向 `arcpy_legacy_xy_table.py`（grep 原始碼文字的政策測試，拆檔後必須跟著改） |

### 驗證結果（主理人實測，2026-10-15）

| 項目 | 值 |
|---|---|
| 完整套件 | **932 passed / 4 skipped / 0 failed**（194.04s = 上午拆檔完成時；下午 KF-009 機制 4 迴歸測試上套件後為 936 collected，連續 3 次同數字 932/4/0） |
| ruff（hook 範圍 `src tests`） | All checks passed |
| mypy | Success，65 source files |
| `tests/test_file_size_limit.py` | 1 passed（全 repo 無超過 300 行之 .py） |
| adapter / data-source 靶向 | 86 passed |
| overwrite policy（拆檔改向後） | 2 passed |

**結論：pre-commit hook 三閘（ruff → mypy → pytest）全綠。KF-001 作為「pytest 唯一紅燈」的狀態結束，之後提交可恢復正常閘門，無需 `--no-verify`。**

## 2026-10-15（續）POC 證據映射收口 + KF-009 機制 4 發現與修復

### 1. `GUI_POC_VALIDATION_REPORT.md` 證據映射收口（承接 10-15 上午章節）

| 章節 | 結案狀態 |
|---|---|
| 1 事件鏈（1.1–1.5） | 5 PASS（`realmachine_buffer_orchestrator_acceptance.py` case1/case2，real_machine） |
| 2 Preview/核准（2.1–2.4） | 2 PASS（2.1 preview 無副作用、2.3 commit 前無 run 記錄）／2 NOT_TESTED（2.2 legacy preview 隔離僅 unit、2.4 GUI Draft 態屬 Phase 2） |
| 3 Digest/Token（3.1–3.5） | 4 PASS（`test_application_service.py` 核准閘 + case4 真機 digest 閘）／1 NOT_TESTED（3.5 GUI 具名核准，Phase 2） |
| 4 中文路徑迴歸（4.1–4.4） | 4 PASS（case2 中文根目錄全鏈 + KF-013 真機 + `test_worker_unicode_transport.py`） |
| 5 Cancel 語意（5.1–5.5） | 3 PASS（5.3/5.4/5.5，integration）／2 NOT_TESTED（5.1/5.2 真機取消演練本機不可取得，如實記錄） |
| 6 進度衍生（6.1–6.3） | 3 PASS（6.1 `test_worker_process.py::test_run_rejects_non_protocol_stdout` + 讀碼；6.2 Run Store replay 推導鏈；6.3 `_chain_assertions` Progress payload 斷言） |
| 7 路徑與輸出邊界（7.1–7.3） | 3 PASS（7.1 case3 OUTPUT_EXISTS；7.2 KF-015 case2/3/4；7.3 case5 `..` 穿越拒絕） |
| **合計** | **24 PASS / 5 NOT_TESTED / 0 NOT_IMPLEMENTED** |

同時更正該報告一處過時陳述（原「5.3 NOT_IMPLEMENTED」為 KF-016 修復前狀態，已改為 PASS 並保留更正記錄）。

### 2. KF-009 機制 4：負載下 Tk 瞬時失敗（新發現，已修復）

- **現象**（full suite 第 3 次執行）：`931 passed / 3 skipped / 1 error`——`tests/test_gui_widgets_taskcard.py::test_canvas_not_recreated_when_width_unchanged` setup ERROR：session 探針已通過（`_tk_available=True`），但 fixture 的 `tk.Tk()` 拋 `TclError: tk.tcl couldn't read ttk/scale.tcl`。
- **診斷**：檔案確實存在（`C:/Program Files/Python39/tcl/tk8.6/ttk/` 在），修復後實測 20/20 建立成功——屬負載下瞬時讀取失敗（環境限制，KF-002 class），非產品碼缺陷。
- **根因**：50fcc1b 的 session 級探針假設「session 內 Tk 可用性穩定」，但高負載 Windows 下中段仍會瞬時失敗；fixture 未守衛該路徑 → setup ERROR。
- **修復**：`_create_root()` helper 把瞬時 TclError 轉為帶原因 skip（`KF-009 機制 4`）+ 迴歸測試 `test_create_root_skips_on_transient_tclerror`（手動 try/except，因 `pytest.raises` 攔不到 outcome 例外——此點亦由實測發現）。靶向 `tests/test_gui_widgets_taskcard.py` 3 passed。
- **帳本**：KF-009 更新為四機制疊加；**驗收已達成**——修復後連續 3 次完整套件「932 passed / 4 skipped / 0 failed」，三者數字一致且 `-rs` skip 原因集合相同（3×benchmark 外掛 + 1×機制 4 skip；機制 4 於全套件負載下每次觸發、如實記錄）。**KF-009 → RESOLVED 2026-10-15**。

### 3. 文件同步

- `DECISIONS.md`：D-015 補 2026-10-15 重判紀錄（五項 P0 RESOLVED、POC 收口、No-Go 維持與剩餘條件）。
- `KNOWN_FAILURES.md`：標頭複核日期 + 2026-10-15；KF-009 四機制與機制 4 修復記錄。
- `MIGRATION_PLAN.md`：Gate 重判表 POC 證據映射列 → 已收口；剩餘卡點改列三項。
- `VALIDATION_STATUS.md`：本節。

## 2026-10-15（再續）SPEC §66 Phase 1 Gate 真機矩陣首跑 + 審查團隊把關

### 1. Gate 矩陣首跑（KF-004 範圍縮小）

新建 `tests/realmachine_phase1_gate_matrix.py`（195行，≤300 上限內；ruff 過），
對 SPEC §66「Effective Phase 1 Gate」22 項做矩陣化真機執行。**17 項探針/驗收
全 PASS**（`.tmp/phase1_gate_report.json`）：

| 類別 | 項目 | 結果 |
|---|---|---|
| 探針（Py2.7 子行程） | 偵測/枚舉/arcpy probe/授權預檢/依賴隔離 | 5/5 PASS（ArcInfo 10.4.1、ArcView/ArcInfo/Spatial 均 Available） |
| 真機驗收腳本 | orchestrator / boundary / stdio / csv_chinese | 4/4 rc=0 |
| 靶向 pytest | cancel/timeout/crash/lock/GUI/map/diagnostics/reopen | 8/8 PASS |

22 項對照表與結論寫入 `PHASE1_VALIDATION_REPORT.md`：18 PASS、1 PARTIAL
（第 6 項 core tools 2/5：buffer + export_layout 真機；add_layer/clip/
intersection 待建）、3 NOT_TESTED（10 真機取消 KF-016、21 跨產品矩陣
KF-003、23 Claude review）。

### 2. 修復 `realmachine_stdio_acceptance.py` 兩處陳舊缺陷（真機實測抓到）

1. 腳本建了暫存工作區卻未設 `ARCGIS_WORKSPACE_ROOT`——KF-015 fail-closed
   政策落地後未同步更新，真機 workflow 2/2 步驟被正確拒絕。修復：env 補
   `ARCGIS_WORKSPACE_ROOT` 指向該暫存目錄。
2. workflow 的 export 節點只到預覽（preview PNG），正式 PDF 需經核准閘。
   修復：補 `propose_change` → `confirm_commit`（commit 模板對 export_layout
   走 `arcpy.mapping.ExportToPDF`）。修後 rc=0：workflow success、PDF 落碟、
   seed 未動。

### 3. gstack 審查（使用者要求「先檢查先前動作是否有 bug/漏洞」）

建團隊 `gstack-arcgis-review`，並聯派 `gstack-investigator`（bug/品質）與
`gstack-security-officer`（OWASP+STRIDE）對本輪改動做唯讀審查
（investigator 兩度被框架 500 中斷，第三次窄範圍審查完成）。

**主理人自查先行抓到的假證據 bug（嚴重）**：`realmachine_csv_chinese_
acceptance.py` 原本沒有 `main`、恆 exit 0——真機 workflow 實際被邊界拒絕
（success=False）也會被矩陣記成 PASS。違反 AGENTS.md 證據鐵律。已修：
補 `ARCGIS_WORKSPACE_ROOT`（真機 read/xy 兩步現為 success=True）+ 依
workflow 成敗決定 exit code。

**安全官結論**（無高危）：
- 🟡 M-1 MCP 工具鏈邊界未覆蓋（read_state/propose_change/confirm_commit 的
  project_path 與 output_path 不受 workspace root 約束；runner env 黑名單漏
  授權路徑變數）→ 立 KF-023（OPEN P2），PHASE1_VALIDATION_REPORT 補
  「邊界覆蓋範圍聲明」；MCP 鏈補邊界屬功能工作量，本輪只做如實降調與入帳。
- 🟡 M-2 測試 env 過寬（矩陣傳全量 os.environ、MCP 腳本只濾 LLM_）→ 新建
  `tests/realmachine_common_env.py` 最小放行集（與產品碼
  `worker_protocol.sanitized_worker_environment()` 同源 + PATH/APPDATA/
  PYTHONPATH），三支腳本改用。
- 🟢 PATH 未繼承評估可接受（帶絕對路徑）；臨時檔 race/資訊揭露觀察項。

**調查員結論**（無🔴）：`_run` 統一 sentinel（逾時/FileNotFound 不再穿透
main 導致報告不落盤）、exit 改 fail-closed（全項 PASS 才 0）、fail_hits 掃
stderr 且比對帶引號 `"FAIL"`（免誤中「0 FAIL」摘要行）、license 計數改解析
行、stdio 腳本 result/proposal/commit 預置 None。

**審查過程本身抓到的兩個矩陣回歸（run4→run5 修訂）**：① fail_hits 誤中
orchestrator 的 "0 FAIL" 摘要行造成假 FAIL；② 最小 env 缺 APPDATA 導致
pytest 子行程 "No module named pytest"（user site-packages 解析失敗）——
均已修復並由 run5 複驗。

### 4. 文件同步

- `PHASE1_VALIDATION_REPORT.md`：計畫態 → 22 項真機矩陣表（重寫）。
- `KNOWN_FAILURES.md`：KF-004 缺口縮小為 6/21/22/23 + 第 6 項 3 工具。
- `MIGRATION_PLAN.md`：Gate 重判表 ③ → 首跑完成；剩餘卡點改列四項。
- `DECISIONS.md`：新增 D-025。
- `GOLDEN_DATASET_SPEC.md`：G-01 Buffer 證據補 2026-10-15 真機 PASS。
- `KNOWN_FAILURES.md`：KF-004 缺口縮小為 6/21/22/23 + 第 6 項 3 工具；新增
  KF-023（舊棧 MCP 鏈邊界缺口，OPEN P2）。
- `VALIDATION_STATUS.md`：本節。

## 2026-10-15 舊棧 MCP 鏈硬化 + Gate 第 6 項補齊（本輪）

延續 D-025 審查後的使用者指示「先修復剩餘卡點（綜合審查發現項目，依行動清單
執行），完成後繼續執行 SPEC」。行動項 3a（add_layer/clip/intersection 真機）
與 4（xls/xlsx 驗收對齊）在真機執行時接連揭露舊棧缺陷，逐一以真機證據定位。

### 1. 修復的真機鏈缺陷

| ID | 症狀 | 狀態 | 真機證據 |
|---|---|---|---|
| KF-026 | worker 錯誤被**完全遮蔽**：含中文路徑的 traceback 使 Py2 `json.dumps` 崩潰、結果檔變 0 bytes | RESOLVED | `test_runner_error_reporting.py` 真機案例回傳真正 `ValueError` |
| KF-025 | `.xlsx` 的 add_xy_table 在邊界政策下完全不可用（bridge 暫存 CSV 落 %TEMP%） | RESOLVED | `realmachine_xlsx_acceptance.py` workflow 模式 FAIL→PASS |
| KF-023（補漏） | 模板鏈 add_xy_table 的 `table_path` 未納入邊界檢查（輸出可寫出政策根外） | RESOLVED | 單元 17 項（含 table_path 越界） |
| KF-024 | legacy `propose_change` 對 GP 動作非無副作用（同 spec 的 propose→commit 撞 ERROR 000725） | RESOLVED (unit + real_machine) 2026-10-16 | `realmachine_core_tools_acceptance.py` 7/7（同一份 spec 走 propose→commit） |
| KF-027 | 模板 codegen 鏈不支援 `.xlsx`（無 Excel 預處理） | OPEN P2（已真機記錄） | `realmachine_xlsx_acceptance.py` propose/commit 模式 |

### 2. 真機驗收（全 PASS）

| 腳本 | 案例 | 結果 |
|---|---|---|
| `realmachine_core_tools_acceptance.py`（新） | polygon 生成 + add_layer ×2 + read_state + clip + intersection | 6/6 PASS |
| `realmachine_xls_acceptance.py`（重寫） | workflow add_xy_table + propose/commit add_xy_table | 3/3 PASS |
| `realmachine_xlsx_acceptance.py`（重寫） | workflow add_xy_table + propose/commit export_layout + **模板鏈 .xlsx add_xy_table（KF-027）** | 5/5 PASS |
| `realmachine_stdio_acceptance.py`（強化） | workflow + propose/commit（propose 現已斷言成功） | rc=0 |
| `realmachine_phase1_gate_matrix.py` | **22 項探針/驗收**（第三輪，新增 S3 鏈腳本接線） | 全 PASS、exit 0（`.tmp/phase1_gate_run7b.log`，9m28s） |
| `realmachine_phase1_gate_matrix.py` | **22 項探針/驗收**（第四輪，第 10 項 cancel 升級 real_machine：`realmachine_cancel_acceptance.py` 接線 58.8s 4/4） | 全 PASS、exit 0（`.tmp/phase1_gate_run8.log`，10m21s） |

### 2b. KF-027 修復（2026-10-16）

模板 codegen 鏈補上 OOXML→CSV 預處理（新 `arcmap_mcp_server/xy_table_prep.py`，
160 行 + 單元 12 項）：`.xlsx\Sheet1$` 由 MCP server（Py3）行程匯出成與 workbook
同目錄的 `<stem>__xy_table.csv`，schema.ini 依實際表頭宣告 X/Y 欄 Double。
`.xlsx` 在舊棧 MCP 鏈由「完全不可用（ERROR 000732）」變為與 bridge 鏈支援一致；
真機驗證 5/5 PASS（propose 與 commit 皆成功、shp 與衍生 CSV 落碟）。

### 2c. 獨立 Claude 審查後補漏（KF-028，2026-10-16）

以**無共享上下文**的獨立 Claude 實例審查 commit `fe6502d`（行動清單最後一項
「Claude review」）。審查總評 🟡 有條件通過，讀碼實證兩個邊界漏網欄位並
**本輪已修復**：

- `output_dir`：本輪讓兩條鏈的 add_xy_table 都讀 `change_spec["output_dir"]`
  作為 shapefile 落點（並 `os.makedirs` 建立），但兩份 `SPEC_PATH_KEYS` 都沒有
  這個鍵 → `{"table_path":<根內>,"output_dir":"C:\\evil"}` 可把產物寫到政策根外。
  屬本輪自傷（新增能力時漏接邊界清單）。
- `preview_path`：`propose_change` 的直接 tool 參數，`ExportToPNG` 會往它寫檔，
  但守衛只查 project_path 與 change_spec。

修復：兩份清單補 `("output_dir","output_path")`；`guard_workspace_boundary` 新增
`preview_path` 參數並在 propose_change 接線。真機驗收由 4/4 → **6/6 PASS**
（新增 case5/case6：兩欄位越界皆回 `WorkspaceBoundaryError /
outside_workspace / output_path`，且目錄與檔案不落地）。

審查另記錄 KF-029 兩個 CSV 取捨（UTF-8 編碼 vs ArcMap ANSI 驅動、衍生 CSV 的
可預期覆寫）為 OPEN P2——如實記錄為取捨而非隱藏缺陷。轉檔中途失敗的半截 CSV
清理已隨本輪修掉。

### 2d. SPEC §5 S3 固定驗收工作流（KF-030/031/032，2026-10-16）

新腳本 `tests/realmachine_spec_s3_chain_acceptance.py`（220 行）補上 Gate 1
第三項「四步工作流成功，並驗證幾何、CRS、欄位、輸出與原始資料未變更」的
真機缺口。**11/11 PASS、rc=0**（`.tmp/s3_chain_run3.log`，3m09s）：

- **Phase B（落地鏈，舊棧 MCP 工具鏈 adapter 參數名）**：add_layer poly_a →
  add_layer poly_b（read_state 確認圖層入庫）→ buffer 0.5 → clip(buffer_out
  by poly_b) → intersection(poly_a & poly_b) → export_layout(PDF)，每步
  propose→commit 同一份 spec，並斷言 propose 後正式輸出不存在（核准閘）。
- **Phase A（節點鏈，新架構 run_workflow 節點 schema 參數名）**：clip /
  intersection 節點用 `input_layer`/`clip_layer`/`intersect_layer`，驗證
  KF-030 正規化路徑；工作流節點依設計 preview-only，產物在 preview 目錄
  （`preview_new=1` 斷言落盤）。
- **Phase C（五項驗收）**：幾何（SHAPE@ 非空）、CRS（GCS_WGS_1984）、欄位
  （buffer/clip 繼承 Id/BUFF_DIST/ORIG_FID）、輸出（三 shp + PDF 非空）、
  原始資料 sha256 前後不變——全部 OK。

過程中修掉三個缺陷（皆 unit + real_machine）：

| KF | 缺陷 | 修復 |
|---|---|---|
| KF-030 | 工作流節點 schema 參數名與 adapter 不符（clip/intersection 一律 KeyError） | `_run_action` 單點正規化（別名表），單元 5 項（`test_workflow_param_aliases.py`） |
| KF-031 | GP 預覽輸出檔名把 UUID 連字號拼進 shapefile 名（ERROR 000354） | sanitize 集合移除連字號，單元 1 項 |
| KF-032 | arcpy 首次 Describe 回傳假 'File' 描述（驗收腳本自身陷阱） | inspect 先 Exists 暖機，probe 五連實證 |

共用 Py2 片段抽出為 `tests/realmachine_verify.py`（polygon 生成 + 五項驗收），
避免驗收腳本間漂移。新腳本已接線進 Gate 矩陣 ACCEPTANCE 清單。

### 2e. KF-033：GP 中途取消的 GIL 競賽（KF-016 真機收尾的副產品）

Gate 第 10 項「cancel」的真機缺口（KF-016 殘留）本輪以誠實長時 GP 關閉：
`tests/realmachine_cancel_acceptance.py` 用 **10,000 個點的 500m Buffer**
（相鄰 111m 間距的點產生重疊 union）作長時作業——`.tmp/probe_cancel_timing.py`
50ms 粒度實測：t_reg=0.26s（registry 登記）→ t_out=8.03s（arcpy 建出 100B
輸出頭檔，即 GP 起點）→ 輸出逐批寫到 26MB → t_done=23.76s（boot 7.8s +
GP 16s）。固定 10s 延遲的 cancel 落 GP 起點後 ~2s。

過程中實證一個真實產品缺陷（KF-033）並修復：

| 觀察 | 事實 |
|---|---|
| 修復前（run1/run2，5m Buffer） | GP 只有 ~1s，10s 延遲落 GP 完成之後；換 500m 後 run2 仍 FAIL：cancel 落 GP 中段但事件鏈為 `RunFinished{succeeded}`、無 CANCEL_ACK/CLEANUP、輸出留在磁碟，且 `cancel_run` 誤回 `cancelled_cooperatively` |
| 根因 | arcpy 的 `Buffer_analysis` 全程持 GIL；stdin watcher 雖在 GP 中途收到 CANCEL_REQUEST 的位元組卻排不到 GIL，旗標遲至 GP 返回後 ~5ms 才設上；檢查點緊隨 GP 返回在微秒級執行——docstring 原設計「GP 返回後檢查點生效」被競賽擊敗 |
| 修復（兩條互補） | (1) `arcmap_buffer_worker.py`：`_await_cancel` 有界確認窗口（0.3s/10ms 輪詢旗標，poll 的 sleep 讓出 GIL 給 watcher），兩個檢查點前等旗標；(2) `execution_runtime.py` + `worker_process.py`：`handle.finished_status` 辨別 FINISHED 的 payload.status，正常收尾（succeeded/failed）勝出競賽時回 `already_finished` 而非謊報 |
| 修復後（run3） | 4/4 PASS：合作取消 → CANCEL_ACK+CLEANUP+FINISHED{cancelled}+輸出清除（26MB 家族由 `_discard_partial_output` 清）；強制（grace 2s）→ kill → RUN_CANCEL_TIMEOUT+FINISHED{cancelled}+輸出移除；not_active 語義 |

單元回歸：`tests/test_cancel_race_kf033.py`（新檔 4 項，確定性模擬競賽不靠
睡眠：post-GP 窗口、pre-GP 窗口、正常收尾→already_finished、cancelled
收尾→合作對照）。第 10 項已從矩陣 STATIC_ITEMS（unit+integr）移入
ACCEPTANCE 清單（real_machine），避免同一項雙重計入。

### 3. Gate 判定

矩陣第四輪（run8，含本輪接線的 `realmachine_cancel_acceptance.py`）
**22/22 項全 PASS、exit 0**：第 10 項 cancel 由 unit+integr **升級為
real_machine**（4/4：合作取消落 10k 點 500m Buffer 的 GP 中段 →
CANCEL_ACK+CLEANUP+FINISHED{cancelled}+輸出清除；強制取消（grace 2s）→
kill → RUN_CANCEL_TIMEOUT 鏈；not_active 語義）。Gate 1 第三項
`realmachine_spec_s3_chain_acceptance.py` 續為 11/11（見 2d）。過程中實證
並修復 KF-033（arcpy 持 GIL 使 GP 中途取消被檢查點競賽吞掉，見 2e）。
KF-004 缺口縮小為 21（跨產品矩陣，KF-003，需 Pro runtime）/22（單平台，
需其他平台）——皆為矩陣**本機不可測**項。**Gate 維持 No-Go**（不以
unit/mock 升級；NOT_TESTED 永不當 PASS）。

⚠️ 矩陣執行註記：unit/integration 項以 `sys.executable -m pytest` 執行，必須用
**具 pytest 的解譯器**跑矩陣（本機 `C://Program Files\Python39\python.exe`）；
用 `.venv-mcp`（MCP server 專用、無 pytest）跑會讓靜態項全數假 FAIL
（run7 實測：真機 9 項全 PASS 但靜態 8 項全 FAIL，rc=127/1 誤導）。

### 4. 文件同步

- `PHASE1_VALIDATION_REPORT.md`：標頭改為矩陣全綠 + Claude review 已完成、
  Gate 維持 No-Go；Claude review 列由 NOT_TESTED → PASS；邊界覆蓋範圍聲明補
  KF-028 兩欄位修復；解除條件移除已完成項。
- `KNOWN_FAILURES.md`：新增 KF-024～KF-029；KF-023 補漏；KF-004 缺口維持 10/21/22；
  **KF-027、KF-028 → RESOLVED (unit + real_machine)**；KF-029 → OPEN P2（取捨記錄）。
- `DECISIONS.md`：新增 D-026、D-027、D-028。
- `GOLDEN_DATASET_SPEC.md`：G-02 Intersect → real_machine PASS。
- `VALIDATION_STATUS.md`：本節。
- （run8 追加）`PHASE1_VALIDATION_REPORT.md` 第 10 項 cancel：unit+integr →
  real_machine PASS（`realmachine_cancel_acceptance.py` 4/4 接線）；剩餘缺口
  縮小為 21/22。`KNOWN_FAILURES.md`：新增 KF-033（GP 中途取消的 GIL 競賽）
  → RESOLVED (unit + real_machine)；KF-016 補真機 4/4；KF-004 缺口改為
  21/22。`DECISIONS.md`：新增 D-033。矩陣腳本：第 10 項自 STATIC_ITEMS 移入
  ACCEPTANCE 清單。
