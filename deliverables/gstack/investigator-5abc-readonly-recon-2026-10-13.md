# 唯讀前置調查：5a / 5b / 5c（Task #5 進場前 P0）

- 調查者：gstack-investigator（唯讀；未修改任何 .py／文件／版本控制狀態）
- 日期：2026-10-13
- 依據：`team-lead` 分派（5a/5b/5c）、`AGENTS.md` 證據等級、`DECISIONS.md` D-015
- 工具：`Read`／`Grep`／`git status`／`git check-ignore`（只讀）、`C:/Program Files/Python39/python.exe` 唯讀腳本

---

## 5a. SA-01 / KF-015 路徑白名單缺口

### 5a-1 三處逐行確認（結論：主理人讀碼正確，我獨立確認）

**① `src/arcgis_automation/contracts.py:84-103` `validate_tool_request()` — 無路徑驗證**
```
:91-92  schema_version != CONTRACT_SCHEMA_VERSION
:93-94  request.tool != definition.name
:95-96  profile.status != "ready"
:97-98  profile.backend not in definition.supported_backends
:99-102 required = definition.input_schema.get("required", []); 只檢查「鍵是否存在」
```
`:99-102` 只做 **key presence**，不看值的型別、格式或位置。`input_layer` / `output_path` 在此完全未被觸及。

**② `src/arcgis_automation/execution_service.py:40-62` `ToolExecutionService.accept()` — 無路徑驗證**
```
:41-42  command_type != "ExecuteToolCommand"      → ExecutionValidationError
:44-45  payload.get("tool_id") != "buffer"        → 只允許 buffer
:46-47  approved_by / preview_digest 必須存在
:49-50  arguments 必須是 dict
:52-54  registry.validate_tool_call(...)（= ①，仍無路徑檢查）
:56-57  preview_digest != _digest(command)
:58-62  建 run_id + RunAccepted event + 回 ExecutionPlan（arguments 原封不動帶出）
```
`arguments` 由 `:51` 的 `ToolRequest` 直接包成 plan，`:62` 原樣輸出——**未做任何路徑正規化**。

**③ `src/arcgis_automation/arcmap_buffer_worker.py:17-45` `execute_request()` — 無位置檢查**
```
:23-25  payload.get("tool_id") != "buffer"  → UNSUPPORTED_TOOL
:27-30  required = ("input_layer", "output_path", "distance")；只查鍵存在
:31-33  arcpy.Exists(output_path) → OUTPUT_EXISTS（存在性，非位置）
:37-38  value = "%s %s" % (distance["value"], distance["unit"])
:39     arcpy.Buffer_analysis(input_layer, output_path, value)
:42-44  except Exception → ARCPY_EXECUTION_ERROR（把所有例外都吞成同一碼）
```
**確認：只有白名單工具名 + 鍵存在 + 「輸出不得已存在」三件事，沒有任何 workspace 邊界概念。**

Phase 1 完整呼叫鏈（我已逐段讀碼確認無一處有邊界檢查）：
`ApplicationService.preview_tool/commit_tool`（`application_service.py:70-80`、`:94-115`）
→ `ToolExecutionService.accept()`（②）
→ `ExecutionRuntime.execute(plan)`（`execution_runtime.py:13-21`，只組 request 不驗證）
→ `ArcGISWorkerProcess.request/run`（`worker_process.py:24-38`）
→ `arcmap_buffer_worker.execute_request()`（③）→ `arcpy.Buffer_analysis(...)`。

### 5a-2 全 repo 輸出寫入入口盤點

| # | 入口 file:line | 寫什麼 | workspace 邊界驗證 | 證據行 | 風險 |
|---|---|---|---|---|---|
| 1 | `src/arcgis_automation/arcmap_buffer_worker.py:39` | `Buffer_analysis(input, output, dist)` | **N** | `:27-30` 鍵存在、`:31-33` Exists | **P0**：任意 output_path + 未驗距距離 |
| 2 | `src/arcgis_automation/contracts.py:91-102` | 驗證層 | **N** | 只 schema/tool/status/backend/鍵 | 契約層無路徑概念 |
| 3 | `src/arcgis_automation/execution_service.py:41-57` | 驗證層 | **N** | 全函式無 path 字樣 | 批准閘無路徑概念 |
| 4 | `src/arcgis_automation/application_service.py:70-80` | preview 前驗證 | **N** | `:73-74` `Path(output_path).exists()` | 存在性 ≠ 包含性 |
| 5 | `src/arcgis_automation/output_commit.py:23-36` | `os.replace(tmp, output)` | **N** | `:25-30` 只查 tmp/output 存在與同磁碟；`:31` `parent.mkdir(parents=True)` | **P0**：會在任意父目錄 `mkdir` 再 promote |
| 6 | `src/arcgis_automation/result_finalizer.py:23-25` | 委派 promote | **N** | 自身無檢查 | 繼承 #5 |
| 7 | `src/arcgis_automation/mcp_tools.py:90-97` | preview 時把 output_path 改寫成 `preview_dir/preview_{job}_output{suffix}` | **部分（僅 preview）** | `:91` 動作集合只含 `{buffer, clip, intersection}` | 其餘 action 不改寫；且 `:128` `set_pending_change(job_id, change_spec)` 存的是**未改寫**的原 spec，`:169` confirm 用原 output_path |
| 8 | `src/arcgis_automation/mcp_tools.py:101` | `preview_dir/preview_{job_id}.png` | 部分 | `job_id` 未淨化（對比 `:93` 的 `safe_job_id`） | job_id 需先通過 `get_job` 才能到寫入，風險中低 |
| 9 | `src/arcgis_automation/adapters/arcpy_adapter_utils.py:121-124` | `os.makedirs(parent)` + `copy2(seed → project_path)` | **N** | 無包含檢查 | **P0**：任意 project_path 建目錄並寫入種子 .mxd |
| 10 | `src/arcgis_automation/adapters/arcpy_pro_adapter.py:140-141` | `saveACopy(tmp)` + `os.replace(tmp, project_path)` | **N** | 無 | 任意 project_path 覆寫 |
| 11 | `src/arcgis_automation/adapters/arcpy_legacy_adapter.py:153-168` | `saveACopy(tmp)` + 備份/還原 project_path | **N** | 無 | 同上 |
| 12 | `arcmap_mcp_server/scripts.py:283,286,293` | `mxd.saveACopy`、`copy2` 備份/還原 | **N** | 無 | MCP 側同類 |
| 13 | `arcmap_mcp_server/runner.py:170-171` | payload.json／runner 腳本寫入 `temp_dir` | **Y（結構上）** | `:157-159` 自建 temp_dir；`:finally` rmtree | 內含 |
| 14 | `arcmap_mcp_server/diagnostics.py:63-66` | `diagnostics.json` + ZIP | **N** | `:51-52` mkdir only | CLI 運維參數，非終端使用者輸入，風險中低 |
| 15 | `arcmap_mcp_server/server_doctor.py:34` | probe 檔 | Y | staging 目錄內 | 低 |
| 16 | `arcmap_mcp_server/script_helpers.py:41-43` | `MakeXYEventLayer` + `CopyFeatures(out_fc)` | **N** | 只 `data_sources.py:172-173` 覆寫保護 | add_xy_table 輸出未檢查 |
| 17 | `adapters/arcpy_legacy_data_sources.py:187,200,206` | staging `copy2` + `CopyFeatures` + 拷回 `out_fc` | 部分 | `:172-173` 覆寫保護；`:181` `mkdtemp(dir=staging_root)` | staging 內含；最終 `out_fc` 未邊界檢查 |
| 18 | `src/arcgis_automation/legacy_bridge_worker.py:191,200-202` | 對 `_diagnostic_log` 路徑 **append** JSONL | **N** | `:197-199` 只查 parent 存在 | 可由 workflow 節點 params 指定路徑（`:213-214` 從 `change_spec["_diagnostic_log"]` 取）→ 任意附加寫入 |
| 19 | `src/arcgis_automation/workflow/store.py:39-55` | `base_dir/{id}.json` | 部分（防穿越 **Y**） | `:48-49` `_VALID_WORKFLOW_ID_RE` | 已修掉 CWE-22 穿越；但 base_dir 非政策根 |
| 20 | `src/arcgis_automation/workflow/nodes.py:235-237` | 帶 output_path 送 propose | **Y（部分）** | `:153-170` `_is_safe_output_path` 兩層 | repo 內唯一位置檢查，但錨點是 `dirname(project_path)` 而非政策根，且不檢查 `input_layer`，且只屬舊棧 |
| 21 | `src/arcgis_automation/jobs_store.py:75-116` | jobs.db + 備份 | 內部 | 設定路徑 | 內部狀態 |
| 22 | `src/arcgis_automation/run_store.py:34-40` | run store db | 內部 | 設定路徑 | 內部狀態 |
| 23 | `src/arcgis_automation/recovery.py:23-36` | unlink 暫存檔 | **Y** | `:27-28` `path == root or self._root not in path.parents` | **repo 內唯一寫法正確的包含判斷 —— 建議直接複用此慣用語** |
| 24 | `src/arcgis_automation/structured_logger.py:41-50` | log | 內部 | 自建目錄 | 內部 |
| 25 | `deployment_snapshot.py:23,34`／`verification_hash_report.py:54`／`generate_mcp_config.py:38` | snapshot/report/config | 不適用 | CLI 運維 | 非產品執行期路徑 |

**結論（5a-2）**：31 個候選入口中，真正做「位置包含檢查」的只有 3 處，且全部不在 Phase 1 buffer 路徑上：
- `recovery.py:27-28`（寫法正確，但是 cleanup 用途）
- `nodes.py:153-170`（舊棧、錨點是 project 目錄、只查 output_path）
- `runner.py:157-159` / `data_sources.py:181`（靠自建 temp 目錄，結構上內含）

**建議修法（供審核，我不動手）**：把 `recovery.py:27` 的判斷抽成單一共用 helper（`is_path_within(root, candidate)`，用 `Path.resolve()` + `root in path.parents` 或 `path.is_relative_to(root)`），然後在三處呼叫：`arcmap_buffer_worker.py:27-30`（對 `input_layer` 與 `output_path` 兩個都查）、`output_commit.py:24`、`arcpy_adapter_utils.py:121`。根目錄來源新增一個 `ARCGIS_WORKSPACE_ROOT` 設定，未設定時**預設拒絕**（不是預設放行）。

### 5a-3 workspace root 現況 grep 複驗（主理人「零命中」我複驗為真，但有三個新發現）

| 搜尋模式 | 命中數 | 位置 |
|---|---|---|
| `ARCGIS_WORKSPACE_ROOT` | **0** | 全 repo（含所有 .md）皆無 |
| `workspace_root` | 0（產品碼） | 只出現在 QA 自己的建議測試名稱裡 |
| `is_relative_to` | **0** | 沒有任何程式用這個 API |
| `.resolve()/.realpath()` 前綴比對 | 2 | `recovery.py:21,26`（對自己的 root）、`nodes.py:163-164`（`realpath`+`commonpath`） |

**新發現 1（文件宣稱已實作、碼上不存在）**：
`ARCMAP_RAW_WORKSPACE_ROOT` / `ARCMAP_RAW_WORKSPACE` 在 **`.py` 內 0 命中**，但
- `project_state.md:28-29` 宣稱「新增 `ARCMAP_RAW_WORKSPACE_ROOT`，只有其下的實際 workspace 可進入 raw runner；root 本身與 root 外路徑均拒絕」；
- `specs/16_commercial_readiness_p0_p2.md:255,258` 兩處標記 **`[x]`（已完成）**。
→ 這是一個 **doc/implementation divergence**：一項被打勾完成的控制，碼上並不存在（KF-005 記載 raw ArcPy 出口已被移除，推測連同其 workspace root 一起被刪，但文件的勾沒跟著改）。**P1，建議列為獨立的文件誠實性缺陷。**

**新發現 2（dead configuration）**：`ARCGIS_MCP_WORKSPACE` 只在 `arcmap_mcp_server/runner.py:96,299` **被寫入** ArcMap 子行程環境，**全 repo 沒有任何 .py 讀它**（只有 `tests/test_runner.py:171` 斷言它被設對）。→ 一個「workspace」概念被傳遞卻從未被任何地方強制，正好說明全棧都沒有 workspace 邊界。

**新發現 3（未被驗證的設定根目錄清單）**：repo 已有 6 個可改變寫入位置的環境變數，全部只做「有值就用」，沒有任何包含檢查：
`ARCGIS_PREVIEW_DIR`（`composition_root.py:39`）、`ARCGIS_WORKFLOW_DIR`（`workflow/store.py:24`）、`ARCGIS_JOBS_DB`（`jobs_store.py:27`）、`ARCGIS_XY_STAGING_DIR`（`arcpy_legacy_data_sources.py:179`、`server_doctor.py:29`）、`ARCGIS_BLANK_MXD_SEED`（conftest／adapter assets）、`ARCGIS_LEGACY_DIAGNOSTIC_LOG`（`legacy_bridge_worker.py:191`）。
→ SA-01 的範圍應包含這些，否則封了 `output_path` 仍可從設定層繞過去。

**規格端佐證**（需求確實存在，只是沒實作）：`GUI_BACKEND_CONTRACTS.md:47,82`、`GUI_WIREFRAMES.md:71`、`GUI_SCREEN_INVENTORY.md:50`、`APPLICATION_COMMAND_SCHEMA.md`、`specs/16:284`「所有 output path 經統一白名單與 workspace 檢查」——≥5 處文件要求同一件事，0 處實作。

---

## 5b. SA-02 距離單位／數值驗證現況

### 5b-1 現況：唯一的處理就是字串串接

`src/arcgis_automation/arcmap_buffer_worker.py:37-39`
```python
distance = args["distance"]
value = "%s %s" % (distance["value"], distance["unit"])
arcpy_module.Buffer_analysis(args["input_layer"], args["output_path"], value)
```
- 上游 `tool_registry.py:50-51` 的 `_schema()` 只回 `{"type":"object","required":[...]}` —— **無 property 型別、無 enum、無數值約束**。
- `tests/test_arcmap_buffer_worker.py` 只有 2 個測試：`:21` 用 `{"value":500,"unit":"meter"}`（happy path）、`:28` 用 `{"value":1,"unit":"meter"}`（測 OUTPUT_EXISTS）。**沒有一個負面案例。**

### 5b-2 目前會被接受的 distance 形態與後果推測

| 形態 | `distance["value"]/["unit"]` 的結果 | 推測後果 | 嚴重度 |
|---|---|---|---|
| `{"value":500,"unit":"meter"}` | `"500 meter"` | 正常 | — |
| `{"value":500}` 缺 unit | `KeyError: 'unit'` | 被 `:42-44` 吞成 `ARCPY_EXECUTION_ERROR`，**錯誤碼誤導**（不是 GP 失敗） | 中 |
| `{"unit":"meter"}` 缺 value | `KeyError: 'value'` | 同上 | 中 |
| `"500 Meters"`（**字串**，舊棧／LLM prompt 的形式） | `TypeError: string indices must be integers` | 同上 → `ARCPY_EXECUTION_ERROR`；**這是跨棧契約不一致，必然會被打到** | **高** |
| `[500,"meter"]`（list） | `TypeError` | 同上 | 中 |
| `500`（int）／`None`／`True` | `TypeError` | 同上 | 中 |
| `{"value":True,"unit":"meter"}` | `"True meter"` | bool 進入 GP 層；ArcPy 回 ERROR 000622（參數型別錯）→ 又被吞成 `ARCPY_EXECUTION_ERROR` | 中 |
| `{"value":None,"unit":"meter"}` | `"None meter"` | 同上 | 中 |
| `{"value":"abc","unit":"meter"}` | `"abc meter"` | GP ERROR 000622 → 被吞 | 中 |
| `{"value":0,"unit":"meter"}` | `"0 meter"` | 空輸出，ArcMap **回 success** → `status: succeeded` 但產出無意義 | **高（靜默錯誤）** |
| `{"value":-100,"unit":"meter"}` | `"-100 meter"` | ArcPy 常回 ERROR 000590／空產出；行為版本相依 | **高** |
| `{"value":1e-7,"unit":"meter"}` | `"1e-07 meter"` | ArcPy 可能無法解析科學記號 → GP 錯誤或退化緩衝 | 中 |
| `{"value":500,"unit":"Meter"}`／`"meters"` | `"500 Meter"`／`"500 meters"` | ArcPy 對單位名大小寫寬容 → **正常通過**（不該被擋） | — |
| `{"value":500,"unit":"feet"}`（使用者意思 500 公尺） | `"500 feet"` | ArcMap **成功**，產出 152 m 緩衝，`status: succeeded`、無任何 warning | **最高（靜默資料錯誤）** |
| `{"value":500,"unit":"meter; --foo"}`／任意字串 | 原樣串接進 GP 參數 | `Buffer_analysis` 沒有 shell/ARC 注入面，但單位無法解析 → GP 錯誤再被吞；**若日後同樣的串接模式用在會產生程式碼的路徑就有注入風險** | 中 |

### 5b-3 跨棧契約不一致（我認為這是比「沒驗證」更該先修的問題）

`distance` 在 repo 內有**兩種互不相容的形式**：

| 位置 | 形式 | 證據 |
|---|---|---|
| v2.5 worker（新，Phase 1 路徑） | `{"value": <num>, "unit": <str>}` | `arcmap_buffer_worker.py:38` |
| LLM prompt 指引（送給模型的） | **字串** `"500 Meters"` | `src/arcgis_automation/llm_clients/openai_compatible_client.py:82`「distance（字串，含單位，例如 \"500 Meters\"）」 |
| workflow presets／GUI | **字串** `"500 Meters"` | `workflow/presets.py:63,235,280` |
| node params schema | 無型別 | `workflow/node_types.py:47` |
| Pro／Legacy adapters | **字串**（`change_spec.get("distance","100 Meters")`） | `adapters/arcpy_pro_geoprocessing.py:63`、`adapters/arcpy_legacy_geoprocessing.py:35` |
| MCP 產生的 ArcMap 腳本 | **字串** | `arcmap_mcp_server/script_actions.py:43` |

→ 模型照 prompt 產出字串 `"500 Meters"`，進到新 worker 就在 `:38` 丟 `TypeError`，然後被標成 `ARCPY_EXECUTION_ERROR`。**建議先統一契約（單一形式 + 一個轉換器），再補型別驗證**，否則補了驗證也會有兩種合法形式要允許。

### 5b-4 最小負面測試案例草稿（以 fake arcpy，unit 層，不需真機）

命名：**建議沿用 `INVALID_DISTANCE_UNIT` / `INVALID_DISTANCE_VALUE`**，理由：與 `arcmap_buffer_worker.py` 既有的命名慣例一致（`UNSUPPORTED_TOOL`、`VALIDATION_FAILED`、`OUTPUT_EXISTS`、`ARCPY_EXECUTION_ERROR`、`WORKER_REQUEST_ERROR` 全是 `SCREAMING_SNAKE` 的 normalized_error 字面值），且「UNIT／VALUE」對應到 `:38` 的兩個插值來源，日後 `:37-38` 拆開驗證時一對一。**不建議** `INVALID_DISTANCE`（單一碼）——那會讓 0/負數/科學記號與單位白名單失敗混為一談，違反 SPEC 對 normalized error 要可診斷的要求。

| # | 測試名 | 輸入 | 預期 normalized_error | 預期 `arcpy.calls` |
|---|---|---|---|---|
| 1 | `test_buffer_worker_rejects_missing_distance_unit` | `{"value":500}` | `INVALID_DISTANCE_UNIT` | `[]` |
| 2 | `test_buffer_worker_rejects_missing_distance_value` | `{"unit":"meter"}` | `INVALID_DISTANCE_VALUE` | `[]` |
| 3 | `test_buffer_worker_rejects_non_dict_distance` | `distance="500 Meters"` | `INVALID_DISTANCE_VALUE` | `[]` |
| 4 | `test_buffer_worker_rejects_bool_distance_value` | `{"value":True,"unit":"meter"}` | `INVALID_DISTANCE_VALUE` | `[]` |
| 5 | `test_buffer_worker_rejects_zero_and_negative_distance` | `{"value":0,...}`、`{"value":-100,...}` | `INVALID_DISTANCE_VALUE` | `[]` |
| 6 | `test_buffer_worker_rejects_scientific_notation_and_non_numeric_string` | `{"value":"1e-7",...}`、`{"value":"abc",...}` | `INVALID_DISTANCE_VALUE` | `[]` |
| 7 | `test_buffer_worker_rejects_unit_outside_whitelist` | `{"value":500,"unit":"feet"}` | `INVALID_DISTANCE_UNIT` | `[]` |
| 8 | `test_buffer_worker_rejects_injection_like_unit` | `{"value":500,"unit":"meter; --foo"}` | `INVALID_DISTANCE_UNIT` | `[]` |
| 9 | `test_buffer_worker_accepts_normalised_unit_case_variants`（反向斷言，防誤殺） | `{"value":500,"unit":"Meter"}`、`"meters"`、`"METERS"` | 成功，`calls == [("roads","out","500 Meter")]` | 1 次 |
| 10 | `test_buffer_worker_accepts_numeric_string_value`（反向斷言） | `{"value":"500","unit":"meters"}` | 成功 | 1 次 |

斷言形式沿用現有測試的形狀（`events[-1]["payload"]["normalized_error"]` 或直接掃 events 的 `ERROR` payload，`assert arcpy.calls == []` 保證**沒有呼叫 GP**）。補充建議：加一條「`distance` 缺鍵時回 `VALIDATION_FAILED` 而不是 `ARCPY_EXECUTION_ERROR`」的回歸測試，釘住「請求格式錯誤」與「ArcPy 執行失敗」必須是不同碼。

---

## 5c. KF-008 具名清單（可照著 `git add`）

### 5c-0 現況總數（`git status --porcelain=v1` 實測）

- **untracked = 118**、**modified = 63**、deleted = 0，合計 **181**。
- KF-008 原文寫「`git add` 18+ 檔」——**嚴重低估**。真正的變更面是 **63 個已追蹤檔被改 + 118 個新檔**，共 **181**。其中**新的 `.py` 共 70 個**（`src/` 18 + `tests/` 41 + `arcmap_mcp_server/` 4 + 根目錄 7）。
- `.tmp/` 已經是 untracked 清單的**例外**：`.gitignore` 工作區版第 61 行已有 `.tmp/`（HEAD 版沒有）→ **D-016 的 ③ 已被套用**。我在 debug 報告 §4.3／§6.4 提的「`.gitignore` 無 `.tmp/`」已過期，這點先前回報有誤，特此更正。

### 5c-1 【清單 A】該提交（產品碼／測試／正式文件）

**A-1 新產品碼 `src/**`（18 個，全部 untracked）**
```
src/arcgis_automation/adapters/arcpy_legacy_bridge_temp.py
src/arcgis_automation/application_contracts.py
src/arcgis_automation/application_service.py
src/arcgis_automation/arcmap_buffer_worker.py
src/arcgis_automation/contracts.py
src/arcgis_automation/execution_runtime.py
src/arcgis_automation/execution_service.py
src/arcgis_automation/execution_supervisor.py
src/arcgis_automation/legacy_bridge_diagnostics.py
src/arcgis_automation/map_contracts.py
src/arcgis_automation/output_commit.py
src/arcgis_automation/recovery.py
src/arcgis_automation/result_finalizer.py
src/arcgis_automation/run_store.py
src/arcgis_automation/tool_registry.py
src/arcgis_automation/worker_process.py
src/arcgis_automation/worker_protocol.py
src/arcgis_automation/workflow/agent_policy.py
```
⚠️ SA-01 的三個當事檔（`contracts.py`、`execution_service.py`、`arcmap_buffer_worker.py`）**全部在這裡面，且全部未進版控**——P0 修補會落在沒有基線可比的檔案上。

**A-2 MCP server 新檔（5 個）**
```
arcmap_mcp_server/diagnostics.py
arcmap_mcp_server/workflow_tool.py
arcmap_mcp_server/examples/codex-mcp-config.example.json
arcmap_mcp_server/tests/test_audit_logger.py
arcmap_mcp_server/tests/test_workflow_tool.py
```

**A-3 根目錄新產品碼（7 個）**
```
deployment_snapshot.py
generate_mcp_config.py
gui_draw.py
validate_clean_install.py
validate_deployment.py
validate_packaging_manifest.py
verification_hash_report.py
```

**A-4 新測試 `tests/**`（41 個）**
```
tests/prepare_xlsx_acceptance.py
tests/realmachine_csv_chinese_acceptance.py
tests/realmachine_stdio_acceptance.py
tests/realmachine_xls_acceptance.py
tests/realmachine_xlsx_acceptance.py
tests/test_agent_policy.py
tests/test_application_contracts.py
tests/test_application_service.py
tests/test_arcmap_buffer_worker.py
tests/test_arcpy_legacy_bridge_xy_lifecycle.py
tests/test_deployment_snapshot.py
tests/test_diagnostics.py
tests/test_doctor_xls.py
tests/test_execution_runtime.py
tests/test_execution_service.py
tests/test_execution_supervisor.py
tests/test_export_preview_isolation.py
tests/test_generate_mcp_config.py
tests/test_gui_workflow_form.py
tests/test_gui_workflow_mode.py
tests/test_launch_mode.py
tests/test_legacy_bridge_worker_protocol.py
tests/test_legacy_output_overwrite_policy.py
tests/test_map_contracts.py
tests/test_mcp_config.py
tests/test_output_commit.py
tests/test_real_flow_cli_diagnostics.py
tests/test_recovery.py
tests/test_result_finalizer.py
tests/test_run_store.py
tests/test_tool_api.py
tests/test_tool_registry_contracts.py
tests/test_validate_clean_install.py
tests/test_validate_deployment.py
tests/test_validate_packaging_manifest.py
tests/test_verification_hash_report.py
tests/test_worker_process.py
tests/test_worker_protocol.py
tests/test_worker_unicode_transport.py
tests/test_workflow_commit_boundary.py
tests/test_workflow_editor.py
```
（含 5 個 `realmachine_*.py` 真機驗收腳本 + `prepare_xlsx_acceptance.py`；SA-01／SA-02 的迴歸測試日後也應落在 `tests/test_arcmap_buffer_worker.py`／`tests/test_tool_api.py` 這兩個既有檔，不要另開新檔。）

**A-5 正式文件（42 個 .md + 2 個 json）**
```
41 個根目錄 .md：AGENTS.md, APPLICATION_COMMAND_SCHEMA.md, APPLICATION_EVENT_SCHEMA.md,
  COMMERCIAL_READINESS_STATUS.md, COMMERCIAL_RELEASE_CHECKLIST.md, CURRENT_ARCHITECTURE.md,
  DECISIONS.md, GOLDEN_DATASET_SPEC.md, GUI_BACKEND_CONTRACTS.md, GUI_ERROR_UX.md,
  GUI_INFORMATION_ARCHITECTURE.md, GUI_POC_VALIDATION_REPORT.md, GUI_SCREEN_INVENTORY.md,
  GUI_STATE_MATRIX.md, GUI_USER_JOURNEYS.md, GUI_WIREFRAMES.md, KNOWN_FAILURES.md,
  MAP_DATA_CONTRACT.md, MIGRATION_PLAN.md, OSS_COMPONENTS.md, PHASE1_VALIDATION_REPORT.md,
  PHASE2_AI_VALIDATION_REPORT.md, PLATFORM_SUPPORT_MATRIX.md, PRIVACY_NOTICE.md,
  PROJECT_SCHEMA.md, PROVIDER_MODEL_CAPABILITY_MATRIX.md, REFACTOR_PROGRESS.md,
  RUN_STORE_SCHEMA.md, S0_BASELINE.md, SUPPORTED_ENVIRONMENTS.md, SUPPORT_MATRIX.md,
  SUPPORT_POLICY.md, TARGET_ARCHITECTURE.md, THIRD_PARTY_LICENSES.md,
  TOOL_COMPATIBILITY_MATRIX.md, UPGRADE_POLICY.md, VALIDATION_STATUS.md, WORKER_PROTOCOL.md
specs/16_commercial_readiness_p0_p2.md
specs/17_portable_ai_gis_execution_prompt.md
specs/17_portable_ai_gis_refactor_spec.md
客戶試點驗收清單.md
.mcp.json
agents/schemas/agent_audit.json
```
⚠️ `AGENTS.md`／`DECISIONS.md`／`KNOWN_FAILURES.md`／`ARCH.md`（modified）是治理樞紐，建議**第一批就連同 63 個 modified 一起提交**，否則版本與工作區不同步會讓 D-015/D-016 無從追溯。

**A-6 需你裁示的一項：`deliverables/`（5 個檔，146 KB）**
```
deliverables/gstack/debug-nondeterministic-tests-2026-10-13.md
deliverables/gstack/designer-gui-audit-2026-10-12.md
deliverables/gstack/investigator-repo-audit-2026-10-12.md
deliverables/gstack/investigator-5abc-readonly-recon-2026-10-13.md
deliverables/gstack/qa-validation-inventory-2026-10-13.md
deliverables/gstack/security-audit-contract-layer-2026-10-13.md
```
我傾向**提交**（這是 Phase 0 的稽核證據鏈，KF-008 的教訓正是證據沒進版控），但若你的政策是交付物不入庫，請把它加進 `.gitignore`。

### 5c-2 【清單 B】該 ignore（暫存／實驗／工具產物）

**B-1 `.tmp/`（58 支 .py 暫存腳本）—— 已在工作區 `.gitignore:61` 排除，且 `git status -- .tmp` 為空，確認已忽略。無需動作。**

**B-2 `.workbuddy-ai/`（1 個檔，4704 B）—— 工具本機狀態，建議 ignore**
建議行：`.workbuddy-ai/`

**B-3 `test_assets/`（49 檔，900 KB）—— 混合，切勿整包 `git add`**
`git check-ignore` 實測：**10 個已被 `*.db` 忽略，39 個不會被忽略**。39 個之中：
```
應 ignore（執行期產物 / 備份 / 快照，共 37）：
  test_assets/api_run/api_verification_1.pdf, 2.pdf, 3.pdf
  test_assets/api_run/jobs.db.bak
  test_assets/api_run/previews/preview_f9b2a327-….png
  test_assets/csv_run/jobs.db.bak
  test_assets/csv_run2/jobs.db.bak
  test_assets/out/audit_xy_auto.db.bak, audit_xy_auto2.db.bak, audit_xy_auto3.db.bak
  test_assets/out/gate1_preview_20261007.pdf, gate1_preview_20261007.png
  test_assets/out/portable_export_layout_gate1.pdf, …_formal2.pdf, …_formal4.pdf,
    …_formal5.pdf, …_isolated.pdf
  test_assets/out/portable_export_layout_gate1_preview2.png, _preview3.pdf,
    _preview3.png, _preview4.png, _preview5.png, _preview6.pdf, _preview6.png
  test_assets/out/trace_previews3/preview_dd3fd5ff-….png
  test_assets/out/trace_xy.db.bak, trace_xy2.db.bak, trace_xy3.db.bak, trace_xy4.db.bak
  test_assets/out/verification.pdf, verification_2.pdf, verification_3.pdf
```
```
兩個需要裁示（不該靜靜 ignore，也不該默默提交）：
  test_assets/blank_seed.mxd      ← 262 KB 二進位 GIS 資產。**與現行政策衝突**：
                                .gitignore:44-52 明訂 blank_seed.mxd 不得進版控
                                （src/arcgis_automation/adapters/assets/ 與 /blank_seed.mxd 兩條），
                                test_assets/ 下這份是同一份東西卻不在排除範圍。
  test_assets/coordinates.csv    ← 69 B，看起來是測試用的輸入資料，可提交。
```
```
應 ignore 或另行裁示（產物但可能有人想留）：
  test_assets/_xy_converted/trace_points3.cpg/.dbf/.prj/.shp/.shx
```
建議 `.gitignore` 新增行（逐條列出原因）：
```
# test_assets：JobsStore 執行期產物（jobs.db 已由 *.db 排除，但 *.db.bak 不會）
test_assets/**/jobs.db*
test_assets/**/*.db.bak
# 匯出預覽與驗收截圖（每次真機跑都會重生，含 UUID 檔名）
test_assets/**/previews/
test_assets/out/
test_assets/api_run/*.pdf
test_assets/_xy_converted/
# 空白專案種子：全 repo 一律不入庫，見上方 /blank_seed.mxd 政策
test_assets/blank_seed.mxd
```
⚠️ **`.gitignore` 缺口（新發現，與 5c 直接相關）**：現行規則只有 `*.db`，**`*.db.bak` 完全不被排除**——而 `JobsStore._backup_before_write()`（`jobs_store.py:88-91`）每次寫入都會產生 `.db.bak`。這是為什麼 `test_assets/` 會有 6 個 `.db.bak` 進入候選提交清單的原因。建議補 `*.db.bak`（或 `*.bak`）。
⚠️ `test_assets/blank_seed.mxd` 與 `.gitignore:44-52` 的政策**互相矛盾**：政策說「不管是不是從 Esri 官方範本延伸，乾脆整條路徑都排除」，但 `test_assets/blank_seed.mxd` 這份 262 KB 的種子檔仍在 `git add test_assets` 的射程內。建議補 `test_assets/blank_seed.mxd`。

**B-4 建議一併補的 ignore 行（避免又出現新的暫存目錄）**
```
*.bak
.tmp/
```
（`.tmp/` 已有，此處只是把它和 `*.bak` 放一起說明。）

### 5c-3 建議的提交順序（三批，每批可獨立驗收）

1. **第一批（治理＋文件）**：`AGENTS.md DECISIONS.md KNOWN_FAILURES.md ARCH.md` + 其餘 modified 的 59 個 + A-5 全部 .md。理由：讓 D-015/D-016 與 KF 表格有可追溯基線。
2. **第二批（產品碼＋測試）**：A-1 + A-2 + A-3 + A-4（**共 64 個新檔 = 63 個 `.py` + 1 個 example json**）。理由：這才是 KF-008 的本體，也是 SA-01/SA-02/KF-016 修補前必須有的基線。
3. **第三批（裁示項）**：A-6 `deliverables/`、`test_assets/coordinates.csv`；其餘依 B-3 補 `.gitignore` 後 ignore。

可直接複製的指令（第二批）：
```bash
git add src/arcgis_automation arcmap_mcp_server tests
```
（因為 `src/`、`arcmap_mcp_server/`、`tests/` 底下的 untracked 全部屬於清單 A，`git check-ignore` 對它們皆無命中；我已逐路徑驗證。）
