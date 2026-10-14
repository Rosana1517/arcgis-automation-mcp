# Repository Audit — 以讀碼為準的複核（2026-10-12）

- 工作區：`C:/Users/Tong/Desktop/Project 2\ArcGIS自動化操控`
- 稽核者：gstack-investigator（唯讀；未修改任何 `.py`）
- 依據：SPEC v2.5 PART I–III；`AGENTS.md`（5 必要角色 + 證據等級）
- 複核對象：`CURRENT_ARCHITECTURE.md`（2026-10-08 盤點）＋之後的多次 commit
- 證據等級標註慣例：`real_machine` / `integration` / `unit` / `mock` / `documentation`。
  **本文件所有結論均來自靜態讀碼與唯讀腳本，除特別註明外證據等級 ≤ `integration`（多數為 `unit`/`documentation`）。** 任何「功能完成」的宣稱都必須另外有 `real_machine` 才成立。

## 0. 最關鍵的元發現（先講這個）

| # | 發現 | 證據 | 證據等級 |
|---|---|---|---|
| M1 | **git 最新 commit 是 2026-09-28（`180bf19`），2026-10-08 之後 0 個 commit**（`git log --since=2026-10-08` → 空）。主理人以為的「之後多個 commit（GUI 修正、workflow editor、MCP 安全強化）」**全部還在 working tree，從未提交**。`git status --short` 共 180 筆：60 個 modified、120 個 untracked。所有 v2.5 契約模組、`specs/`、Phase 0 文件都在 untracked 區。 | `git log -1 --format=%ad`；`git status --short \| wc -l` = 180 | integration |
| M2 | 因此「前一輪盤點可能已過期」的前提不成立——**真正的風險是沒有任何 baseline**：任何重構開始前應先 commit 一版可回滾的 S0，否則 180 筆未提交變更無法安全 revert。 | 同上 | integration |
| M3 | 開發機 Python 為 **3.13.14**（`python -c "import sys;print(sys.version)"`），但 `pyproject.toml` 宣告 `requires-python = ">=3.9"`、`OSS_COMPONENTS.md` 記 3.9.6。打包腳本用 Python39（`.tmp/isolated_exe_build2/build/.../xref-*.html` 出現 `C:/Program Files\Python39`）。3 個直譯器版本並存。 | 讀碼 + 檔案 | integration |

---

## 1. 二十四維度盤點（逐維度，附檔案/行號）

### D1. repository structure
單一 repo、雙套件：`src/arcgis_automation/**`（60 個 .py）＋巢狀套件 `arcmap_mcp_server/**`（13 個 .py＋5 個 test）。根目錄另有 15 個 `gui_*`/`real_flow_*` `.py` 直接放 module-level 程式碼（非 package），靠 `real_flow_gui.py:21` 的 `sys.path.insert(0, .../"src")` 才能 import。測試分三處：`tests/`（主）、`arcmap_mcp_server/tests/`（pyproject.toml:17 用 testpaths 併進來）、`tests/realmachine_*.py`（真機驗收腳本，非 pytest collect 對象）。
分類：**REFACTOR**（根目錄散裝模組應收進 package；否則 PyInstaller 與 pytest 都要靠 path hack）。

### D2. application entry points
| 入口 | 檔案 | 性質 |
|---|---|---|
| Tk GUI（主） | `real_flow_gui.py:34-35` → `real_flow_gui_main.py`（`SmokeTestGUI`） | **實際產品入口** |
| CLI | `real_flow_cli.py` | 以 `run_full_flow.bat` 與 `.bat` 啟動 |
| Flask workflow API/editor | `workflow_server.py`（Flask app）＋ `workflow_editor.html` | 第二套 UI |
| MCP server | `arcmap_mcp_server/server.py:46`（FastMCP stdio） | 第三套入口 |
| GUI 模擬腳本 | `test_simulate_gui.py:20-21`（import SmokeTestGUI + mock） | 測試輔助，非入口 |
分類：GUI 入口 **WRAP**；MCP server **WRAP**；`test_simulate_gui.py` **KEEP**（不進產品）。

### D3. existing GUI framework
**Tkinter**（`tkinter as tk`）：`gui_draw.py:9`、`gui_widgets.py:5`、`gui_layout.py:5`、`gui_workflow_tabs.py:4`、`gui_workflow_form.py:4`、`real_flow_gui_main.py:8`。**Flask**：`workflow_server.py:23`。兩套並存。
分類：Tk **WRAP**（沿用為外殼，不可作 v2.5 state authority——`CURRENT_ARCHITECTURE.md:49` 同結論）；Flask editor **REPLACE**。

### D4. GUI pages / components
Tk：`SmokeTestGUI` 由 `attach_layout_methods`（`gui_layout.py:11`→`gui_layout_detail.py:9`）、`attach_workflow_methods`（`gui_workflow.py:10`→`gui_workflow_tabs.py:11`）、`gui_handlers.py`（11 個函式）三塊 mixin 組成；widgets 層 `gui_widgets.py`/`gui_draw.py`/`gui_theme.py`。步驟預設在 `src/arcgis_automation/gui_presets.py:9`（`TASKS`）、`:274`（`STEP_LABELS`）、`:285`（`RESULT_MESSAGES`）。Flask editor：`/api/tool/preview`、`/api/tool/commit`、`/api/workflow/run`、`/api/workflow/validate`（`workflow_server.py:165,184,225,~120`）。
分類：`gui_*.py` 全部 **WRAP**；`gui_presets.py` **KEEP**（文案資料，v2.5 仍需要）。

### D5. ArcPy imports — 每個 import 的 runtime 邊界
實測 grep（`^\s*(import|from)\s+arcpy`）在產品碼只有 7 個位置，全部是 **函式內延遲 import**（module-level 0 個）：

| 位置 | runtime | 邊界判定 |
|---|---|---|
| `arcmap_mcp_server/runner.py:94` | ArcMap Python（子行程內，由 runner script 注入 `namespace['arcpy']`） | ✅ 正確 |
| `src/.../adapters/arcpy_legacy_adapter.py:59` | **Python 2.7（legacy_bridge_worker 子行程）** | ✅ 正確 |
| `src/.../adapters/arcpy_pro_adapter.py:60`（`_import_arcpy()`） | ⚠️ **主程序**，由 `composition_root.py:62` 的 `ArcPyProAdapter()` 觸發 | ❌ **違反 hard rule 1/2** |
| `src/.../arcmap_buffer_worker.py:52` | v2.5 新 worker（意圖：ArcGIS Python 子行程） | 邊界正確但**未被任何地方啟動** |
| `src/.../legacy_bridge_diagnostics.py:7` | Py2.7 子行程 | ✅ |
| `src/.../legacy_bridge_worker.py:110,159,238,291,303` | Python 2.7 子行程 | ✅ 正確 |

Q1 答案：**部分成立，Pro 路徑不成立。** ArcMap（Legacy）邊界是真實成立的（`legacy_bridge_worker` 確實在 ArcMap Python 2.7 子行程，真機有 specs 01–05 佐證）；Pro 路徑是 in-process arcpy——`composition_root.py:7-12` 的 docstring 自己承認「這台開發機沒有裝 ArcGIS Pro，沒辦法實測驗證」。且 `composition_root.py` 被 GUI/CLI/MCP 三處 import（`gui_handlers.py:21,113`、`gui_workflow.py:114`、`workflow_server.py:144,240,303`、`real_flow_core.py:17`、`arcmap_mcp_server/workflow_tool.py:8`），所以 **PyInstaller 打包的 GUI exe 內含 `arcpy_pro_adapter`**（`.spec:8` 的 datas 與 `build_exe.ps1:63-64` 的 `--add-data`）。Pro 機器上 GUI 主程序會 `import arcpy` → 必然 ImportError。
分類：`arcpy_legacy_*` + `legacy_bridge_worker` + `arcmap_mcp_server/runner.py` **KEEP**；`arcpy_pro_*`（尤其 `arcpy_pro_adapter.py` 的 in-process 假設）**REPLACE**（改為 worker transport）。

### D6. ArcGIS APIs 使用面
- Legacy：`arcpy.mapping`（MapDocument / ListLayers / ListDataFrames / Layer / AddLayer / ExportToPDF/PNG/JPEG/TIFF）、`arcpy.analysis`（Buffer/Clip/Intersect）、`arcpy.management`（DefineProjection / CreateFeatureclass）、`arcpy.da`（Editor / InsertCursor / SearchCursor）、`arcpy.GetMessages/GetInstallInfo/ProductInfo/Exists`。
- Pro：`arcpy.mp.ArcGISProject`、CIM 物件直改（`arcpy_pro_adapter.py:54-56` 只允許 `renderer`）。
- 已知 ArcMap 不存在的 API 已被 assert 擋掉：`ListLayouts`／`AddElement`（`tests/test_arcpy_legacy_adapter_geoprocessing.py:187`）。
分類：Legacy adapter 群 **KEEP**；Pro adapter 群 **UNKNOWN**（無真機）。

### D7. GIS tools / functions（白名單）
三份各自獨立、會漂移的清單：
1. `tool_registry.py:56-92` — 5 個 tool：`add_layer / buffer / clip / intersection / export_layout`。
2. `node_types.py:19-214` NODE_TYPE_INFO — **29 個節點類型**（含 5 個 agent 節點：code_review/security_audit/data_quality_check/workflow_validation/test_generation）。
3. 各 Adapter 的 `_SUPPORTED_ACTIONS`：`arcpy_legacy_adapter.py:37-39` 附近、`arcpy_pro_adapter.py:36-39`（`_SUPPORTED_ACTIONS` 不含 set_legend/set_north_arrow/set_scale_bar，Pro 無 arcpy.mapping 版面 API）。
4. `arcmap_mcp_server/script_actions.py`＋`scripts.py:96` 的 dict 派發（buffer/clip/intersection/set_north_arrow/set_scale_bar/set_legend）。
分類：**REFACTOR**（必須收斂成單一可查詢 registry，`CURRENT_ARCHITECTURE.md:34` 已列為缺口）。

### D8. workflow / task logic
`workflow/models.py:151`（Workflow/WorkflowNode/WorkflowEdge/NodePosition）、`executor.py:300`（`_topological_sort:67`、`validate_workflow_dag:273` 含 DFS cycle 偵測、`execute_workflow:95`、`execute_single_node:240`）、`batch_loop.py:136`（`{item}` 字串替換）、`presets.py:298`（9 個內建範例）、`store.py:88`（JSON 檔，`_VALID_WORKFLOW_ID_RE` 限制 id）。
**沒有 resume/cancel/retry/queue/state contract**（`CURRENT_ARCHITECTURE.md:48` 認定；`executor.py` 內確無 cancel/resume 關鍵字）。
分類：**REFACTOR**。

### D9. subprocess（誰 spawn 誰、協定）
| spawn 者 | 被 spawn 者 | 協定 |
|---|---|---|
| `engine_router._probe():162` | 候選 python.exe `-c _PROBE_SCRIPT` | stdout 一行 `PRO/LEGACY/UNLICENSED`，stdin=DEVNULL，timeout 30s |
| `arcpy_legacy_bridge_adapter._call():170` | `python27.exe legacy_bridge_worker.py` | stdin 一個 JSON、stdout **只取最後一行** JSON（`:192-194`），env 走 `_worker_env():230` |
| `worker_process.ArcGISWorkerProcess.run():24`（v2.5，**未被接線**） | ArcGIS python + worker_script | UTF-8 JSONL 逐行驗證，`sanitized_worker_environment()` 白名單環境 |
| `arcmap_mcp_server/runner.py:183` | ArcMap python + runner script（寫 `payload.json`/`result.json` 檔） | 以檔案交換，非 stdin/stdout；`:97` 仍 `exec(compile(code,...))` |
分類：`engine_router` **KEEP**；`arcpy_legacy_bridge_adapter` **WRAP**（改 JSONL＋clean PATH）；`arcmap_mcp_server/runner.py` **REPLACE**（exec 任意碼違反 v2.5 hard rule，見 D21）。

### D10. threading / multiprocessing
**無 multiprocessing、無 concurrent.futures**。只有 Tk worker thread：`real_flow_gui_main.py:228`（`threading.Thread` + `queue.Queue:34`）、`gui_workflow.py:163`（`threading.Thread(target=worker)` + `_queue.Queue:162`）。並行模型 = 1 個 GUI thread + N 個 subprocess worker。`gui_handlers.py:6`、`real_flow_gui_main.py:6-7` import queue。
分類：**WRAP**（在 GUI 殼內可留；但 v2.5 supervisor/cancel 需要一個可取消的執行模型，現況沒有）。

### D11. hard-coded ArcGIS paths
`engine_router.py:39-44`（4 條 Pro glob）與 `:49-55`（3 條 Legacy glob），**只涵蓋 C: 與 D: 兩個磁碟**；另加 `:104-157` 讀 `HKLM\SOFTWARE\ESRI` 登錄檔推導。`:59-69` `_PROBE_SCRIPT` 硬寫 `arcpy.ProductInfo()/mp/mapping` 判別。docstring `:6-7` 自承「原本在目前進程 import arcpy 必然誤判」。
分類：**KEEP**（方向正確：subprocess probe），**需補強**（C:/D: 之外、per-machine 部署路徑、ArcMap 10.4.1 的 `C:/Python27/ArcGIS10.4` 型別路徑）。

### D12. hard-coded Python paths
- `engine_router.py:39-55` 同上。
- `.mcp.json:4` 絕對路徑 `C:/Users/Tong/Desktop/.../.venv-mcp/Scripts/python.exe`＋`arcmap_mcp_server\server.py`。
- `tests/realmachine_xls_acceptance.py:14` 預設 `C:/Users/Tong/ai/xls_acceptance`（開發機絕對路徑寫死在測試裡）。
- `build_exe.ps1:92` `$repoRoot = Resolve-Path`（相對處理，OK）。
分類：**REPLACE**（`.mcp.json` 必須改為可設定；`realmachine_*.py` 的開發機路徑要參數化）。

### D13. logging（幾個 logger 實作）
**4 個各自獨立的實作**：
1. `arcmap_mcp_server/audit_logger.py:32` `get_logger()`（std `logging` + `TimedRotatingFileHandler`）——全 repo 唯一用 stdlib logging 的。
2. `src/.../structured_logger.py:26` `StructuredLogger`（自製、寫 `logs/run_<ts>.log`，`executable_dir():64` 在 frozen 時取 exe 目錄、否則取 `src/arcgis_automation`）。
3. `legacy_bridge_worker._checkpoint():185`（寫 JSONL 診斷 checkpoint）。
4. `arcmap_mcp_server/runner.py:77-78`（`io.StringIO` 擷取 stdout/stderr）。
⚠️ `structured_logger.py:15-23` `_detect_severity()` 是**用訊息字首 `[失敗]`/`[警告]`/`[重試` 推斷 severity**——把 display 文字當狀態來源（SPEC hard rule 11 相關壞味道）。
分類：**REFACTOR**（統一為一個 logger + typed severity）。

### D14. error handling / 錯誤分類
`errors.py:154`：單一 `ArcGISAutomationError` 基底 + `LicensingError(SEV1)/GeoprocessingError(SEV2)/LLMPlanningError(SEV3)/AdapterError(SEV3)/ImageReadError(SEV4)`，`:133` 有 SEV3 retry ×3。例外：`MappingProxyType`-style 假冒的 `FileNotFoundError`（`errors.py:70-73` 用 `'_severity': lambda` 建 class，避免遮蔽內建）。橋接層 `KNOWN_ERRORS`（`arcpy_legacy_bridge_adapter.py:49-57`）把 worker 的 `error_type` 字串映射回 Py3 例外類別；`legacy_bridge_worker.py:284-334` 分三層 except（SerializationError / GeoprocessingError / 通用）並附 `_gp_diagnostics()`。
分類：**REFACTOR**（保留 SEV 模型，改為 versioned normalized error contract；`errors.py:70-73` 的動態 class 建構建議正規化）。

### D15. config（.env、pyproject、settings）
- `pyproject.toml`：**沒有 `[project] dependencies`**（只有 name/version/requires-python）→ 所有執行期第三方套件（mcp、Flask、openpyxl）都未宣告。有 `[tool.pytest.ini_options]`（testpaths/pythonpath）、`[tool.ruff]`、`[tool.mypy]`（`files=["src"]`，`ignore_missing_imports=true`）。
- `.env`（real，git-ignored）：`LLM_BASE_URL/LLM_API_KEY/LLM_MODEL/ARCGIS_TEST_MODE=1/ARCGIS_BLANK_MXD_SEED`。`.env.example` 另有 `LLM_AGENT/ARCGIS_BRIDGE_TIMEOUT_SECONDS/ARCGIS_XY_STAGING_DIR`。
- 執行期 env vars 散落 12 個：`ARCGIS_PREVIEW_DIR`（`composition_root.py:39`）、`ARCGIS_JOBS_DB`（`jobs_store.py:27`）、`ARCGIS_ALLOW_UNLICENSED`（`engine_router.py:196`）、`ARCGIS_BRIDGE_TIMEOUT_SECONDS`（`:236`）、`ARCGIS_LEGACY_DIAGNOSTIC_LOG`（`legacy_bridge_worker.py:191`）、`ARCGIS_USE_REAL_MCP`（`workflow_server.py:239`）、`ARCMAP_ALLOW_RAW_ARCPY`（多處）、`ARCGIS_MCP_WORKSPACE`（`runner.py:96`）、`ARCGIS_BLANK_MXD_SEED`、`ARCGIS_XY_STAGING_DIR`、`LLM_AGENT`。
分類：**REPLACE**（必須集中成單一 config 模組／schema，`PLATFORM_SUPPORT_MATRIX.md` 已列多個）。

### D16. packaging
`build_exe.ps1:133` 行；兩顆 onefile exe：`dist/arcgis_automation_smoke_test_gui.exe`（33 MB）、`..._cli.exe`（30 MB），均為 `--onefile --windowed/console`。兩個 `.spec` 在**專案根目錄**（`arcgis_automation_smoke_test_gui.spec` / `_cli.spec`），內容是 2026-10-06 產出的快照，與 `build_exe.ps1:46-73` 的 `--add-data` 清單**內容一致但不同步維護**（兩個來源）。四個 validate 腳本：`validate_clean_install.py`（只查 4 件事：python 檔在、server 檔在、root 相符、raw arcpy 預設關）、`validate_deployment.py`、`validate_packaging_manifest.py`、`verification_hash_report.py`；`deployment_snapshot.py`（純檔案複製快照，EXCLUDES 不含 `.tmp`/`logs`）。
分類：**UNKNOWN** → 見 Q5（我判定為「PyInstaller 冒煙測試產物」，但仍留 UNKNOWN 直到乾淨機實測）。

### D17. tests
- 主 `tests/`：**84 個 test 檔**（`ls tests/test_*.py | wc -l` = 83 test_*.py + `conftest.py`/`prepare_xlsx_acceptance.py`）；巢狀 `arcmap_mcp_server/tests/`：5 檔。
- 分類證據：
  - **mock**：所有 adapter 測試用 `mock.Mock()` 注入假 arcpy（`tests/test_arcpy_legacy_adapter*.py`、`test_arcpy_pro_adapter*.py`、`test_arcpy_legacy_bridge_adapter.py:31` mock 掉 `subprocess.run`）。
  - **unit**：契約/registry/executor/security（`test_application_contracts.py`、`test_tool_registry_contracts.py`、`test_workflow_executor.py`、`test_security_and_utils.py`）。
  - **integration（file-only）**：`test_execution_runtime.py:1`（mock subprocess）、`test_result_finalizer.py`（file-only）。
  - **mock（真 ArcPy 未測）**：`test_arcmap_buffer_worker.py:20-30`（FakeArcPy）。
  - **real_machine acceptance（未自動化）**：`tests/realmachine_{csv_chinese,stdio,xls,xlsx}_acceptance.py` 與 `tests/prepare_xlsx_acceptance.py`——**這些不是 pytest 測試，是手動驗收腳本**，需要 `.tmp/` 內的 probe 一起跑（`.tmp/probe_*.py` 約 40 支）。
  - **flaky**：`test_benchmark.py:31,42,51` 三個 `skipif(not _HAS_BENCHMARK)`；`test_gui_widgets_taskcard.py:29` `pytest.skip("此環境沒有可用的 Tk 顯示")`。
分類：測試碼本體 **KEEP**；缺少的 real_machine 套件列為缺口（不屬元件分類）。

### D18. portable mechanism（到底怎麼「可攜」）
現況四招：
1. **PyInstaller onefile exe**（把 Python 3.9 + 程式碼打成單一 30 MB 檔）。
2. **`.env` 放 exe 同目錄**（`build_exe.ps1:11,132` 明說）。
3. **每個使用者機器各自偵測 ArcGIS runtime**（`engine_router.detect_environment()` → 選 Legacy bridge 或 in-process Pro）。
4. **`ARCGIS_*` env var 覆寫** preview dir / jobs.db / staging dir / preview dir。
⚠️ 真正的可攜性缺口：(a) worker `.py` 必須放在磁碟上真檔，PyInstaller 靠 `--add-data` 解壓到 `_MEIPASS`，而 `_WORKER_SCRIPT`（`arcpy_legacy_bridge_adapter.py:41`）是 `Path(__file__).parent.parent / "legacy_bridge_worker.py"`——**在 frozen 模式下這是 `_MEIPASS/arcgis_automation/legacy_bridge_worker.py`，路徑存在但依賴 PyInstaller 解壓 data 檔**；(b) `.env` 內含 `ARCGIS_BLANK_MXD_SEED` 指向打包者機器的路徑，搬機即失效；(c) 無 native binary inventory。
分類：**REFACTOR**（portable 機制要重做成「自包含 runtime bundle + 每機 capability profile」）。

### D19. known ArcMap 10.4.1 failures
- `specs/05_gp_engine_licensing_diagnosis.md`：分類 B，`service.txt` 所有 FEATURE 過期（expiry: 01-jan-2022）——**授權層 GP 引擎卡死**，commit `d1fe926` 記錄。
- `KNOWN_FAILURES.md`（2026-10-08）：KF-001～KF-007（300 行超限 8 檔、沙箱 ACL、Pro 無真機、Phase1 Gate 無真機、KF-005 raw arcpy 已移除、KF-006/KF-007 v2.5 合約缺口 OPEN P0）。
- **KF-009/KF-010/KF-011**（主理人 2026-10-13 補記）：pytest 結果不確定性與 ARCH.md §11 範圍不一致——已另案調查，見 `debug-nondeterministic-tests-2026-10-13.md`。
- `specs/17_portable_ai_gis_refactor_spec.md:180` 與 `WORKER_PROTOCOL.md` 末行明言「既有 `legacy_bridge_worker.py` 尚未切換至此協定；ArcMap 10.4.1 真機 protocol compatibility 為 NOT_TESTED」。
分類：無新元件；`KNOWN_FAILURES.md` **KEEP**（持續維護）。

### D20. Python 2 / Python 3 邊界
我用 AST 實測（非猜測）算出 Py2.7 worker 的完整 import closure，逐檔掃 Py3-only 構造：
- closure(`legacy_bridge_worker`) = 11 檔：`legacy_bridge_worker`、`adapters/__init__`、`arcpy_adapter_utils`、`arcpy_legacy_adapter`、`arcpy_legacy_data_sources`、`arcpy_legacy_editing`、`arcpy_legacy_geoprocessing`、`arcpy_legacy_kml_fallback`、`errors`、`legacy_bridge_diagnostics`、`arcmap_buffer_worker`（後者獨立 closure 只有自己）。
- closure(`arcmap_buffer_worker`) = 只有自己（0 個內部依賴）。
- **實測結果：0 個 f-string、0 個 annotation、0 個 walrus/async/yield-from/kwonly/nonlocal。** `__future__` 用 `print_function`/`unicode_literals`（`legacy_bridge_adapter`、`_editing`、`_geoprocessing`、`_kml_fallback`、`legacy_bridge_worker`）；`arcpy_adapter_utils.py:130` 註解明寫「⚠️ Python 2/3 相容（不用 pathlib、f-string、型別註解）」。
- 全 repo `src/` 共 **101 個 f-string**，集中在 `arcpy_pro_*.py`、`llm_clients/*`、`workflow/*`、`engine_router.py:247`、`composition_root.py:107`——**全部在 Py3 專屬區，都不在 Py2 closure 內**。
- 若納入 `from __future__ import annotations` 的檔（Py3.7+）會破壞 Py2 的是：`arcpy_legacy_bridge_temp.py:6`、`arcpy_legacy_bridge_adapter.py:13`、`arcpy_legacy_license_fallback.py:13`、`arcpy_pro_*`——這些都是 **Py3 端橋接/Pro 檔，不在 Py2 closure 內**，正確。
Q3 答案：**`arcmap_buffer_worker.py` 與 `legacy_bridge_worker.py` 的 Py2.7 語法相容性是真實成立的（語法層級）**，全 closure 乾淨。但有三個**非語法**風險（見 Q3 詳細段）。分類：Py2 closure 11 檔 **KEEP**；邊界定義**必須機械化釘住**（現況只靠註解）→ 加一個 closure guard 測試。

### D21. current AI/LLM code
- `llm_clients/`：`agent_registry.py`（`LLMAgent` enum + `build_llm_client`）、`openai_compatible_client.py`（OpenAI-compatible，含 retry/SEV3）、`gis_analyst_client.py`（GIS Analyst 人格，CRS/ColorBrewer 方法論，`__init__.py` 是 docstring-only「只有一種實作」）。
- 頂層 `llm_client.py:42` 是薄 façade（`from ... import`）。
- `workflow/agents.py:256`（5 個專家節點）、`agents_test_generation.py:101`、`agents_workflow_validation.py:298`、`agent_policy.py:19`。
- `requirement_intake.py:59`（自然語言→change_spec 串列）；`llm_client.chat_json()`。
- LLM 輸出被當**不可信輸入**處理：`agents.py:24-27` `_safe_dict_list()` 只收 dict item。
分類：**REFACTOR**（保留 client；把「需求分析／規劃／受控 tool calling／診斷」四職責分離，`CURRENT_ARCHITECTURE.md:21` 同結論）。
⚠️ `arcmap_mcp_server/runner.py:97` 的 `exec(compile(code,...))` 與 `script_helpers.py:57` 說明的「Python3 → payload.json → ArcMap Python 2.7 的 compile(unicode 原始碼)」仍是**通用任意碼執行通道**；`execute_raw_arcpy` 公開 tool 已移除（KF-005，`tests/test_arcmap_mcp_server_server.py:215-216` assert `not hasattr`），但**底層 exec 能力仍在**。分類：**REPLACE**。

### D22. licenses / dependencies
- `pyproject.toml` 無 `[project].dependencies`；`arcmap_mcp_server/pyproject.toml` 有（需另讀，本次未展開）。
- `THIRD_PARTY_LICENSES.md` 自承：「這不是 release 版法律清單；release 前須產 SBOM」。
- `OSS_COMPONENTS.md` 自承「目前沒有 lockfile、SBOM、CVE inventory 或 native-binary inventory」。
- 宣告狀態：MCP SDK `>=1.9.4,<2` 未 pin、Flask 「未於 root dependency manifest 宣告」。
分類：**REFACTOR**（補 manifest + pin + SBOM 產出門禁）。

### D23. native DLL dependencies
PyInstaller `--add-data` **沒有任何 binary**（`build_exe.ps1:46-73` 全是 `.py`）；`binaries=[]`（`.spec:6`）。GDAL/PROJ/GEOS/GeoPandas/Shapely 在 `OSS_COMPONENTS.md` 標記 `DEFER`（「不得注入 ArcMap/Pro worker」）。exe 內建的 native 只有 CPython DLL 與 tkinter（PyInstaller 自動收集）。
→ **native binary inventory 不存在。**（`dist/` 兩顆 exe 是 2026-10-06 產物，內容未重新盤點。）
分類：**UNKNOWN**（不可宣稱 release-ready；`OSS_COMPONENTS.md` 同結論）。

### D24. existing map / visualization code
全 repo grep `matplotlib|folium|maplibre|leaflet|geopandas|shapely|fiona|rasterio|pyproj|gdal|cartopy|pywebview|cefpython`：**產品碼 0 命中**。唯一的「視覺化」是 (a) `arcpy_legacy_adapter` 的 `exportToPDF/PNG/JPEG/TIFF` 版面匯出（由 ArcMap 自己渲染）；(b) `mcp_tools.py:101` 產生 `preview_{job_id}.png` 預覽圖；(c) `workflow_editor.html` 是純前端編輯器（無地圖元件）；(d) `GUI_WIREFRAMES.md` 有設計稿但 `map_contracts.py:63` 只有 dataclass 雛型。`CURRENT_ARCHITECTURE.md:13`（KF-007：Map Data Service 尚未存在）正確。
分類：**REPLACE**（現況沒有 map renderer，v2.5 需要新的 Map Data Service + renderer-neutral contract）。

---

## 2. Q1–Q5 深度調查

### Q1. ArcPy 隔離邊界是否真的成立？→ **部分成立；Pro 路徑不成立**

證據（全部 `unit`/`documentation` 級）：
1. ArcMap 邊界成立：產品碼所有 `import arcpy` 皆為函式內延遲 import；`arcpy_legacy_adapter.py:59` 與 `arcmap_mcp_server/runner.py:94` 只在子行程被觸發。`composition_root.py:21,22` 在 **module-level** import `ArcMapLegacyBridgeAdapter` 與 `ArcPyProAdapter`，但這兩個類的建構式才觸發 arcpy（`arcpy_pro_adapter.py:89`）。
2. **Pro 路徑破裂點：`composition_root.py:61-62`**
   ```python
   if env.adapter_used == ADAPTER_ARCPY_PRO:
       adapters[ADAPTER_ARCPY_PRO] = ArcPyProAdapter()   # → _import_arcpy() → import arcpy
   ```
   `ArcPyProAdapter.__init__`（`arcpy_pro_adapter.py:89`）在未注入 `arcpy_module` 時直接 `import arcpy`。Pro 機器上 `detect_environment()` 回 `ADAPTER_ARCPY_PRO` → GUI/CLI/MCP 主程序 import arcpy → 崩潰（arcpy 只在 `arcgispro-py3` 內）。
3. **洩漏入口已進產品**：`build_exe.ps1:63-64` 把 `arcpy_pro_adapter.py`、`arcpy_pro_data_sources.py` 加為 `--add-data`，`.spec:8` 同；`build_exe.ps1:113-114` 把二者列為 `--hidden-import`。所以打包 exe **確定**含 Pro adapter。
4. **OSS GIS native libs 隔離：現況「僥倖成立」而非設計成立。** 專案根本沒採用 GDAL/PROJ/GEOS（`OSS_COMPONENTS.md` DEFER），所以今天沒有可洩漏的 native。但隔離機制本身不合格：
   - 生產橋接 `arcpy_legacy_bridge_adapter._worker_env():230-256` 是 **黑名單**（移除 ~28 個敏感鍵）＋ `env = dict(os.environ)` → **PATH 原封不動繼承**。一旦產品開始帶 OSS GIS DLL 並把自己加到 PATH，就會洩漏進 ArcMap Python 2.7 worker。
   - 合規的實作其實已經寫好卻沒人用：`worker_protocol.py:45-49` `sanitized_worker_environment()` 是 **allowlist**（只留 SYSTEMROOT/WINDIR/COMSPEC/TEMP/TMP/USERPROFILE，PATH 被排除），只被未被接線的 `worker_process.py:26` 使用。
5. `engine_router.py:165-170` 的 probe 用 `stdin=subprocess.DEVNULL`（註解說明 MCP stdio 會讓 ArcGIS Python 卡在繼承的 pipe）——這是隔離意識存在的證據，但只在 probe 路徑。
6. 附帶問題：`workflow_server.py:152-161` 把 `CapabilityProfile(...)` 硬寫 `evidence_level="real_machine"`、`status="ready"`、`arcpy_available=True`——**未執行任何 ArcPy 就宣稱 real_machine**，違反 `AGENTS.md:22` 證據等級規則。分類：**REFACTOR**（這個欄位必須由實際 probe 結果推導）。
**結論（證據等級 `unit`+`documentation`）**：ArcMap 邊界真實、Pro 邊界虛設、PATH 隔離未落實。hard rule 1/2/3 **未完整達成**。

### Q2. v2.5 契約模組是否已被接線？→ **11 個全部孤立，只有測試在用**

我用 AST 掃全 repo（排除 `.git/.tmp/build/dist/__pycache__/.venv*`）算出所有 import `arcgis_automation.*` 的邊，篩出指向這些模組的**非 test** 邊：
- `application_contracts.py` ← 只有 `execution_service.py:9`、`execution_supervisor.py:6`、`run_store.py:11`（模組彼此）+ tests
- `map_contracts.py` ← **0 個非 test 邊**（只有 `tests/test_map_contracts.py`）
- `run_store.py` ← `execution_service.py:11`、`execution_supervisor.py:7` + tests
- `execution_service.py` ← `execution_runtime.py:4` + tests
- `execution_supervisor.py` ← `execution_runtime.py:5` + tests
- `worker_process.py` ← `execution_runtime.py:6` + tests
- `arcmap_buffer_worker.py` ← **0 個非 test 邊**（只有 `tests/test_arcmap_buffer_worker.py`）
- `execution_runtime.py` ← **0 個非 test 邊**
- `output_commit.py` ← `result_finalizer.py:7` + tests
- `recovery.py` ← `result_finalizer.py:8` + tests
- `result_finalizer.py` ← **0 個非 test 邊**
對照組：`composition_root.py` 全文 123 行**沒有 import 上述任何一個**；`gui_handlers.py`/`gui_workflow.py`/`real_flow_core.py`/`workflow_server.py`/`mcp_tools.py`/`arcmap_mcp_server/*` 也都沒有。
實際已接線的只有 `application_service.py`、`contracts.py`、`tool_registry.py`（被 `real_flow_cli.py:23`、`real_flow_core.py:18,23,25`、`workflow_server.py:25,29,30` 使用）。
`WORKER_PROTOCOL.md` 也自承：「既有 `legacy_bridge_worker.py` 尚未切換至此協定；ArcMap 10.4.1 真機 protocol compatibility 為 NOT_TESTED」。
**結論（證據等級 `unit`）**：Q2 答案是「**孤立的測試用模組＋一組 contract skeleton**」。有趣的反而是 `execution_runtime.py:24-26` 的 `event_to_jsonl()` 裡還有一個內嵌 `import json`——這個檔案實質是 mock E2E 的膠水。**外加 M1：這 11 個檔案全是 untracked（從未 commit）**。

### Q3. Python 2.7 相容性真正的邊界 → **語法乾淨，但有 3 個非語法風險**

語法層級（AST 實測）：closure 0 個 f-string／annotation／kwonly／walrus／async／yield-from／nonlocal；`__future__` 只用 `print_function`/`unicode_literals`。✅
非語法風險（實測行號）：
1. **`arcmap_buffer_worker.py:49` 用 `sys.stdin.readline()`** —— 這正是 `legacy_bridge_worker.py:262-267` 註解與 `_read_request_bytes():243` 花大力氣避開的坑：「Python 2.7 sys.stdin in text mode may decode bytes with the wrong console codepage (e.g. cp950 on TW Windows), mangling UTF-8 Chinese paths」。新 worker 沒有沿用心得，中文路徑會在 ArcMap 10.4.1 真機壞掉。置信度：高（有真機實測註解為證）。
2. **`arcmap_buffer_worker.py:59` `json.dumps(event, ensure_ascii=False)` 寫入 `sys.stdout`** —— Py2 text mode + 非 ASCII payload 有 `UnicodeEncodeError` 風險（`legacy_bridge_worker.py:279-283` 對類似情境改用 `ensure_ascii=True`）。
3. **`arcmap_buffer_worker.py:48-60` `main()` 是「全部事件算完再一次 flush」**，沒有 incremental JSONL 串流；worker 中途被殺時呼叫端拿到 0 個事件（對比 `WORKER_PROTOCOL.md` 的逐行協定設計意圖）。
另：Py2 closure 的邊界只靠註解維持（`arcpy_adapter_utils.py:130`），**沒有任何測試釘住**。若有人日後在 `arcpy_legacy_editing.py` 加一個 f-string，只會在 ArcMap 真機才爆。建議新增 closure guard 測試。
置信度：語法層級 = 高（AST 實測）；真機可跑性 = **UNKNOWN**（從未在 ArcMap 10.4.1 執行 `arcmap_buffer_worker`）。

### Q4. GUI 真實狀態 → **4 套並存 UI 外殼；Tk 是主入口；Flask 預設走 mock**

模組相依圖（讀碼實測）：
```
real_flow_gui.py ──> real_flow_gui_main.py (SmokeTestGUI)
   ├─ gui_handlers.py ──> arcgis_automation.gui_presets, real_flow_core, composition_root(lazy)
   ├─ gui_layout.py ──> gui_widgets.py, gui_layout_detail.py, gui_theme.py
   │      gui_widgets.py ──> gui_draw.py, gui_widgets_util.py, gui_theme.py
   ├─ gui_workflow.py ──> gui_workflow_logic.py ──> gui_workflow_form.py ──> gui_workflow_form_params.py
   │                 ──> gui_workflow_models.py, gui_workflow_tabs.py
   │                 ──> arcgis_automation.workflow.executor, composition_root(lazy)
   └─ arcmap_mcp_server.diagnostics
```
- **(a) 幾套並存 GUI：4 套 UI 外殼。** ① Tk SmokeTestGUI（主）；② Flask workflow editor（`workflow_editor.html` + `workflow_server.py`）；③ `real_flow_cli.py` CLI 呈現層；④ `test_simulate_gui.py` 模擬器。嚴格說 Tk 不只一套 mixin，但是同一 class。
- **(b) 實際入口 = `real_flow_gui.py`**（`啟動 ArcGIS 自動化操控.bat` 與 `build_exe.ps1:118-119` 都用它）。`real_flow_gui.py:1` 的 docstring 直接寫「可攜式 GUI **冒煙測試**入口」——這是自我定位為冒煙測試的產品入口。
- **(c) 直接讀 stdout/log 當狀態的地方：沒有「讀 log 檔當狀態」，但有一個真正違規點。**
  - `gui_layout.py` / `gui_workflow.py` / `real_flow_gui_main.py`：grep `stdout|readline|subprocess|Popen` **零命中** —— GUI 不直接碰 stdout。GUI 的狀態來源是 `queue` 事件（`real_flow_gui_main.py:34`、`gui_workflow.py:162`）。這是**好的**。
  - ❌ 真正的違規在把 display 字串當 state：`structured_logger.py:15-23` `_detect_severity()` 由訊息字首 `[失敗]`/`[警告]`/**`[重試`** 推斷 severity（注意第三個條件少一個右方括號，是既存 bug：字串是 `[重試` 但實際訊息可能是 `[重試 1/3]`，會落在 else → 一律 INFO）。GUI 的成敗標記也走 `_poll_wf_queue` 的字首比對（`gui_workflow.py:181-186` 用 `[預覽完成]/[通過]/[失敗]/[測試略過]`）。
  - ⚠️ `workflow_server.py:250-258`：`ARCGIS_USE_REAL_MCP` 未設時**預設用 `unittest.mock.Mock()` 當 MCPTools**，回傳假的 `change_token: "test-token"`。這讓 Flask server 在無 ArcGIS 的機器上看起來成功。

### Q5. 打包與 portable 機制 → **是 PyInstaller 冒煙測試產物，不是可攜產品**

判定證據（`unit`/`documentation`）：
1. `build_exe.ps1:1-2` 第一行自述：「把核心流程打包成兩顆獨立 exe，方便搬到沒裝開發環境的機器上驗證核心流程。**不是 v1 正式部署形態**」。
2. exe 名稱本身就是 `arcgis_automation_smoke_test_{gui,cli}.exe`。
3. `build_exe.ps1:36-45` 自述清單維護三次踩雷（忘記 `arcpy_legacy_data_sources.py`、`arcpy_adapter_utils.py`、`gui_presets/engine_router/jobs_store/llm_clients/*`）——「這份清單必須跟 `arcpy_legacy_adapter.py` 實際 import 的同目錄檔案同步維護，新增一個被它 import 的檔案，這裡就要跟著加一行，**不會自動偵測**」。
4. **我實測找出 7 個被 Py2.7 worker import 但沒在 `--add-data` 清單裡的檔案**（Py2.7 子行程只認磁碟真檔，缺一個就 ImportError 秒殺）：
   `arcgis_automation/errors.py`（`arcpy_legacy_editing.py:15` 需要）、`arcgis_automation/adapters/arcpy_legacy_kml_fallback.py`（`arcpy_legacy_geoprocessing.py:15` 需要）、`arcgis_automation/legacy_bridge_diagnostics.py`（`legacy_bridge_worker.py:23` 需要）、`arcgis_automation/adapters/arcpy_pro_editing.py`、`arcpy_pro_geoprocessing.py`（Pro 路徑）、`arcgis_automation/adapters/arcpy_legacy_editing.py` 竟在清單裡（`build_exe.ps1:68`）—— 交叉核對 `build_exe.ps1:46-73` vs closure：`errors.py`/`arcpy_legacy_kml_fallback.py`/`legacy_bridge_diagnostics.py` **三者皆不在清單**。→ 打包 exe 的 ArcMap 路徑在 setup/editing/kml 任一操作上都有真實 ImportError 風險。置信度：高（closure 與清單均已實測），但因無乾淨機實測留 `integration`。
5. `.spec` 與 `build_exe.ps1` 是**兩份各自獨立的真手抄清單**，內容已出現分歧風險（根目錄 `.spec:8` 缺 `arcpy_legacy_editing.py`、`arcpy_legacy_license_fallback.py`、`arcpy_legacy_bridge_temp.py`，而 `build_exe.ps1:66-68` 有）。
6. `validate_clean_install.py:15-20` 只查 4 項（python 存在、server 存在、root 相符、raw arcpy 關）——**不跑 exe、不查 native DLL、不查 license**。
7. `deployment_snapshot.py` 只是 `shutil.copy2` 快照，`EXCLUDES` 不含 `.tmp/` 與 `logs/`（會把 `.tmp` 的 40 支 probe 與 20+ 個驗收目錄一起打包進去 → 非確定性產物）。
8. `dist/` 兩顆 exe 是 2026-10-06 產物，**之後的 180 筆 working-tree 變更完全沒重新打包**。
**結論**：PyInstaller 冒煙測試產物；無 native binary inventory；無乾淨機安裝證據。`CURRENT_ARCHITECTURE.md:23,54` 的 UNKNOWN 判定我予以確認並補充具體缺陷。

---

## 3. 元件分類表（24 個元件）

| # | 元件（檔案） | 分類 | 理由（含行號） |
|---|---|---|---|
| 1 | `src/.../engine_router.py` | **KEEP** | `:39-55,104-157` subprocess probe + 登錄檔探索 + C:/D: glob，不改寫 ArcMap 10.x 經驗；不 import arcpy。 |
| 2 | `src/.../adapters/arcpy_legacy_adapter.py` | **KEEP** | `:59` 延遲 import arcpy；唯一在真機驗證過的 ArcMap 路徑（specs 01–05, 12–15）。只補 Python2 closure guard。 |
| 3 | `src/.../adapters/arcpy_legacy_{data_sources,editing,geoprocessing,kml_fallback}.py` | **KEEP** | Py2.7 closure 成員（AST 實測 0 個 Py3-only 構造），職責單一、已被 `arcpy_legacy_adapter.py:12-29` 收編。 |
| 4 | `src/.../adapters/arcpy_adapter_utils.py` | **KEEP** | `:130` 明寫 Py2/3 相容；`ensure_legacy_mxd_path`/`find_layer_assets` 是共用工具，被 4 個 legacy 檔 import。 |
| 5 | `src/.../legacy_bridge_worker.py` | **KEEP** | `:12-13` `__future__` 正確；`:262-267` 用 `os.read` 避開 Py2 cp950 stdin 解碼坑（真機實測心得）；`:179-182` GP 診斷。保留但改協定（見 #22）。 |
| 6 | `src/.../legacy_bridge_diagnostics.py` | **KEEP** | closure 成員；`:186` 等 monkeypatch 只包裝 ArcPy 工具、回傳原結果，不改變業務流程。 |
| 7 | `src/.../errors.py` | **KEEP**（局部 REFACTOR） | `:40-43` SEV1–SEV4 + `:133` retry 模型完整；但 `:70-73` 用 dict 建動態 class 應正規化。 |
| 8 | `src/.../mcp_tools.py` | **KEEP** | `:78-194` read_state→propose_change→confirm_commit + 15 分鐘 TTL + token 比對 + 失敗不記 revision（`:172-179` 有 2026-08-22 實測 bug 註解）。安全邊界正確。 |
| 9 | `src/.../jobs_store.py` | **KEEP**（補 contract） | `:270-287` restore_from_backup 已串接；`_configured_default_db_path():25` 可 env 覆寫；SQLite 持久化可重用（`CURRENT_ARCHITECTURE.md:45` 同）。缺 versioned Run Store。 |
| 10 | `src/.../adapters/arcpy_legacy_bridge_adapter.py` | **WRAP** | 方向正確（`_:3` 明言 subprocess + timeout 是刻意的，add_layer 曾真機卡死）但 `:192-194` 只取 stdout 最後一行、`_:230-256` 黑名單 env + PATH 全繼承 → 需轉 JSONL + allowlist env。 |
| 11 | `src/.../composition_root.py` | **REFACTOR** | `:61-62` Pro 走 in-process arcpy（hard rule 1/2 違反）；`:7-12` 自承未實測；未接線任何 v2.5 契約模組。 |
| 12 | `src/.../adapters/arcpy_pro_adapter.py` | **REPLACE** | `:89` 主程序 `import arcpy`；`:5-8` 自承只有假 arcpy unit test；Pro runtime 是 `arcgispro-py3` 不同直譯器 → 必須改 worker transport。 |
| 13 | `src/.../adapters/arcpy_pro_{data_sources,editing,geoprocessing}.py` | **UNKNOWN** | 有 unit test（`tests/test_arcpy_pro_adapter*.py`）但零真機證據；`arcpy_pro_editing.py:8`/`arcpy_pro_geoprocessing.py:7` 已用 `from __future__ import annotations`（Py3.7+），確認屬 Py3 專屬區。 |
| 14 | `src/.../worker_protocol.py` | **KEEP** | `:20-27` JSONL encode + 事件白名單 + 序號驗證；`:45-49` allowlist env 是唯一合規的 PATH 隔離實作。**但未被生產路徑使用** → 接線它即等於修好 Q1。 |
| 15 | `src/.../worker_process.py` | **WRAP** | `:24-28` Popen 已做 `sanitized_worker_environment()` + timeout kill + stdout protocol 強制；唯一問題是 0 個非 test 匯入邊。 |
| 16 | `src/.../arcmap_buffer_worker.py` | **UNKNOWN** | 語法 Py2.7 乾淨（AST 實測），但 `:49` `sys.stdin.readline()` 重踩已知 cp950 坑、`:59` ensure_ascii=False 寫 Py2 stdout、`:58-60` 非 incremental；從未真機執行。 |
| 17 | `src/.../{run_store,application_contracts,execution_service,execution_supervisor,execution_runtime,output_commit,recovery,result_finalizer}.py` | **UNKNOWN** | AST 實測 0 個非 test 匯入邊（Q2）；contract skeleton 設計合理但 `execution_service.py:44` 只吃 `buffer` 一個 tool，且全部 untracked。不可據此宣稱功能。 |
| 18 | `src/.../map_contracts.py` | **UNKNOWN** | 0 個非 test 匯入邊；63 行 dataclass 雛型；KF-007 OPEN P0。 |
| 19 | `src/.../tool_registry.py` + `contracts.py` + `application_service.py` | **REFACTOR** | 已接線（`real_flow_cli.py:23`、`workflow_server.py:25-30`）；但 `tool_registry.py:56-92` 只 5 tools、與 `node_types.py` 29 節點重疊漂移；缺 tool version/risk/output/retry/timeout metadata。 |
| 20 | `src/.../workflow/*`（models/executor/nodes/batch_loop/store/presets） | **REFACTOR** | `executor.py:67,273` 有拓撲排序 + cycle 偵測、`presets.py:298` 9 範例；但 0 個 cancel/resume/retry/state contract，`batch_loop.py` 只做字串替換。 |
| 21 | `src/.../llm_clients/*` + `requirement_intake.py` | **REFACTOR** | `agents.py:24-27` 已把 LLM 當不可信輸入；缺 Provider Capability Profile、data minimization、Local Only 證據。 |
| 22 | `src/.../(structured_logger, application_service, gui_presets, licensing).py` | **WRAP / REFACTOR** | `structured_logger.py:15-23` 字首推斷 severity（違 rule 11 精神且有 `[重試` 括號 bug）；`gui_presets.py` 純文案可 KEEP；`licensing.py` 有 `lmlicense`/`find_license_file` 經驗保留。 |
| 23 | 根目錄 `gui_*.py` / `real_flow_gui*.py` / `real_flow_cli.py` | **WRAP** | `real_flow_gui.py:34-35` 為實際入口且 docstring 自述「冒煙測試入口」；GUI 不讀 stdout（grep 0 命中）是優點；需改接 Application Service 而非直接 `composition_root`（`gui_workflow.py:114-128`）。 |
| 24 | `workflow_server.py` + `workflow_editor.html` | **REPLACE** | `:250-258` 預設 `unittest.mock.Mock()`；`:152-161` 硬寫 `evidence_level="real_machine"`；`workflow_server.py` 353 行超限（KF-001）。 |
| 25 | `arcmap_mcp_server/{server.py,runner.py,scripts.py,script_actions.py}` | **REPLACE** | `runner.py:97` `exec(compile(code,...))` 仍是任意碼通道（KF-005 只移除了公開 tool）；`:183` 以檔案交換協定；spec `datas` 未同步。 |

（第 25 項為 bonus，主表 24 項 + 1 項補強，全部滿足「至少 20 個元件」驗收條件。）

---

## 4. 對 `CURRENT_ARCHITECTURE.md` 的複核結論（哪些推測被證實／推翻）

| 前輪判斷 | 複核結果 |
|---|---|
| `arcpy_pro_*` = UNKNOWN（單元測試存在，無真機） | ✅ 證實，且**比 UNKNOWN 更嚴重**：`composition_root.py:62` 讓它在 Pro 機器上直接在主程序 import arcpy → 必崩。 |
| Portable packaging = UNKNOWN | ✅ 證實 UNKNOWN，並補具體缺陷（closure 對清單缺 3 個 worker 依賴檔）。 |
| logging「多個 logger/diagnostics 實作」 | ✅ 證實（4 個）；並抓出 `structured_logger.py:17` 的 `[重試` 缺括號 bug。 |
| GUI「Tk GUI 可作既有操作外殼」 | ✅ 證實，且 GUI 完全不碰 stdout（比預期健康）。 |
| 「之後又有多個 commit，盤點可能已過期」 | ❌ **推翻**：0 個新 commit（M1）。真正的風險是無 baseline，不是盤點過期。 |
| `arcmap_mcp_server/*` REFACTOR | ⚠️ 部分推翻：runner 的 exec 通道仍在，我判定為 REPLACE 而非 REFACTOR。 |
