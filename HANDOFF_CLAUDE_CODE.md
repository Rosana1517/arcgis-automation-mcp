# ArcGIS 自動化操控 — 偵錯 Handoff

> ⚠️ **本文件已過時（2026-10-15 以前）**。它提到的 `gui_layout_detail.py`、675 passed、
> 舊 `.env` 變數名等全部不再成立。**現行交接請讀 `HANDOFF_CLAUDE-2026-11-02.md`。**

> 給 Claude Code：本文件列出三個剛修完的症狀（UnboundLocalError / 排版錯亂 / 手冊工作流無法執行）、已做完的修改、待驗證的重點。請依下方清單跑完整驗證，並在發現新問題時追加報告。

## 工作目錄
```
c:\Users\Tong\Desktop\Project 2\ArcGIS自動化操控
```

## 環境
- Python 3.x（tkinter GUI，Windows）
- 行數上限：**300 行 / 檔案**（由 `tests/test_file_size_limit.py` 強制；超過即 FAIL）
- 主要入口：`real_flow_gui_main.py`
- `.env` 已設定 `LLM_API_KEY`、`LLM_BASE_URL`、`LLM_MODEL`、`ARCGIS_TEST_MODE=1`、`ARCGIS_BLANK_MXD_SEED`
  （⚠️ 變數名是 `LLM_BASE_URL` / `LLM_MODEL`，**不是** `ARCGIS_LLM_*`；程式實際讀取見 `composition_root.py:101-103`。舊版本文件誤植為 `ARCGIS_LLM_*` 已於 2026-09-28 更正）
- 工作流圖引擎：`src/arcgis_automation/workflow/`（models / nodes / executor / batch_loop / presets / agents* / agents_test_generation）

## 三個症狀 & 根因

### 症狀 1 — 執行出錯（UnboundLocalError）
- 重現路徑：手動跑 LLM 流程（`real_flow_gui_main._on_run_clicked` → `run_flow`），當 `blank_seed.mxd` 缺失時，`read_state` 失敗 → `results_callback(FAILED, collected_errors)` → 但 `collected_errors` 在 step 5 才初始化。
- 修法：`real_flow_core.py::run_flow` 開頭加 `collected_errors: list[dict] = []`；step 5 不再重新宣告，只保留 `any_step_failed = False` 標記。
- 改動檔案：`real_flow_core.py`

### 症狀 2 — 圖片處介面排版混亂（重複「需求描述」列）
- 重現路徑：`gui_layout_detail._build_input_area` 結尾又建了一個「需求描述」`build_field_row`，但上方已有一行「02 告訴 AI 你想完成什麼」+ 副標 + `desc_box` 當需求輸入區 → 兩處重複。
- 修法：下方那列改成空 label `build_field_row(outer, "", tk.StringVar(), None, self._help_var, ...)`，只保留 `desc_box` 上方的提示行。
- 改動檔案：`gui_layout_detail.py`

### 症狀 3 — 手冊工作流無法執行（agent 節點全失敗）
- 重現路徑：`gui_workflow_tabs.run_selected_workflow` → `threading.Thread(target=run_workflow_bg)`。`run_workflow_bg` 用的 mock MCP 沒掛 `llm_client`，且 `validated_export` 預設值 5 個 agent 節點（`code_review` / `security_audit` / `data_quality_check` / `workflow_validation` / `test_generation`）的 `params` 有 `workflow_json=""` 留空。執行時 agent 節點全數失敗：「workflow_json 為空」或「無法建立 LLM client」。
- 修法兩處：
  1. **執行器**：在 `src/arcgis_automation/workflow/executor.py` 新增 `_AGENT_NODE_TYPES` + `_agent_spec(node, workflow_payload)`，執行 DAG 時把 `{"nodes": [n.to_dict()...], "edges": [...]}` 自動注入 agent 節點的 `workflow_json`，避免 agent 節點讀不到被驗證的工作流。
  2. **GUI mock**：`gui_workflow.py::run_workflow_bg` 掛一個「無問題」的 mock LLM client（`chat_json` 回 `{"issues": [], "findings": []}`），對齊 `tests/test_agent_collaboration_e2e.py::_make_mock_mcp` 慣例，讓 5 個 agent 節點在「測試模式」能真正跑完而不消耗 API Token。
- 改動檔案：`executor.py`、`gui_workflow.py`

## 關鍵檔案狀態（行數 / 300）
| 檔案 | 行數 | 本次改動 |
|---|---|---|
| `real_flow_core.py` | 265 | 把 `collected_errors` 初始化移到 `run_flow` 開頭（i2） |
| `gui_layout_detail.py` | 221 | 下方重複「需求描述」行改空 label（i3） |
| `src/arcgis_automation/workflow/nodes.py` | 229 | **無改動**（先前加 `_agent_spec` 後還原回原狀；`_AGENT_NODE_TYPES` 與 `_agent_spec` 搬到 executor.py） |
| `src/arcgis_automation/workflow/executor.py` | 223 | 新增 `_AGENT_NODE_TYPES` + `_agent_spec`；主迴圈 `result = executor(_agent_spec(node, wf_payload), mcp_tools, project_path)`（i4） |
| `gui_workflow.py` | 145 | `run_workflow_bg` 掛 mock LLM client（i4） |
| `gui_workflow_tabs.py` | 183 | **無改動** |

## 驗證清單（Claude Code 依序跑）
1. **行數上限**
   ```powershell
   Get-ChildItem -Path . -Recurse -Include *.py | ForEach-Object { $n = (Get-Content $_.FullName | Measure-Object -Line).Lines; if ($n -gt 300) { Write-Host "FAIL: $($_.Name) = $n" } }
   ```
   應全數 ≤ 300。
2. **全測試套件**
   ```powershell
   python -m pytest tests/ -q
   ```
   預期 **675 passed, 3 skipped**（無失敗）。重點關注：
   - `tests/test_agent_collaboration_e2e.py`（14 tests）— 5 個 agent 節點 e2e
   - `tests/test_test_generation_node.py`（7 tests）— 第 5 個 agent `test_generation`
   - `tests/test_real_flow_core.py` — 確認 i2 無回歸
   - `tests/test_file_size_limit.py` — 行數上限
3. **手冊工作流真跑 mock 驗證**（仿照之前臨時腳本 `_verify_i4.py`，用完即刪）
   - 跑 `validated_export` 預設值，5 個 agent 節點全數 `ok=True`
   - 重點看：`code_review` / `security_audit` / `data_quality_check` / `workflow_validation` / `test_generation`
   - 預期 `plan_operations` / `buffer` / `export_layout` 仍 `ok=False`（mock 沒仿造 `plan_operations` return，buffer/export_layout 是 mock 假檔，與 i4 無關）
4. **GUI 實測**（有 Windows 桌面環境時）
   - 啟動 `python real_flow_gui_main.py`
   - 切到「工作流」tab → 選 `validated_export` → 點「開始執行」→ 看 log 箱 5 個 agent 節點全數 `[SUCCESS]`
   - 切回「告訴 AI」tab → 故意讓 `blank_seed.mxd` 不存在 → 點執行 → 確認 log 顯示 `[失敗] 找不到「自動建立空白專案」需要的種子檔案...`（**不再**有 `UnboundLocalError`）
   - 檢查「圖片處介面」：輸入區只有一行「需求描述」提示（`desc_box` 上方），沒有重複列

## 可接受的「非 i4 相關」失敗
- `plan_operations` 失敗：mock 沒仿造 `plan_operations.return_value`（非 i4 目標）
- `buffer` / `export_layout` 失敗：mock 假檔案路徑 `C:\tmp\test.aprx`（非 i4 目標）
- 以上 3 個節點在測試模式下失敗是預期行為，不該影響 agent 節點驗證。

## 待決策（如 Claude Code 想改）
- `gui_workflow.py::run_workflow_bg` 目前是 mock-only。若要做「真實執行」，需把 `mcp` 換成 `composition_root.build_mcp_tools()` + 真實 `plan_operations`；但要小心 `plan_operations` 會真調 ArcGIS（需 ArcGIS 授權）
- `blank_seed.mxd` 缺失：目前設計是「使用者供一個真實 ArcMap 空白 .mxd」（`.env` 的 `ARCGIS_BLANK_MXD_SEED` 指定路徑）。不要嘗試自動建立空白 .mxd（ArcGIS 格式無法純 Python 生成）
- 3 個 skipped 測試：`tests/test_real_flow_core.py` 的 `test_no_arcpy` 等（無 arcpy 環境，正常跳過）

## 已知風險點（需 Claude Code 特別看）
1. **`_agent_spec` 覆蓋問題**：`executor.py` 的 `_agent_spec` 會**無條件覆蓋** agent 節點 `params` 裡已設定的 `workflow_json`。這是設計上的正確行為（agent 該驗證整個 DAG，不是上游傳的一小塊），但若未來要讓 agent 驗證「上游特定子圖」，需加一個 flag（例如 `params={"validate_scope": "upstream"}`）來控制。
2. **mock LLM 的 `chat_json` 回傳結構**：`agents.py::_call_llm` 對 validator 讀 `issues` / `findings`，對 `test_generation` 讀 `test_cases` / `findings`。目前 mock 回 `{"issues": [], "findings": []}`，對 validator 安全（`issues == []` → 成功），對 `test_generation` 會走 `test_cases = []` 分支（正常）。若之後 agent 節點加新產出欄位，mock 也要同步加。
3. **`collected_errors` 初始化位置**：現在在 `run_flow` 開頭。若未來有人重構 `run_flow`（例如把 step 3 抽出來成獨立函式），要記得把 `collected_errors` 跟過去；不要放回 step 5。
4. **行數上限 300**：`real_flow_core.py` 目前 265 行，接近上限。若之後要加 step（例如加 license 檢查之外的環境檢查），會觸發 300 行限制；建議把 step 函式抽到 `real_flow_steps.py`。

## 跑完驗證後請回報
- [ ] 行數檢查：`Get-ChildItem ... *.py` 全數 ≤ 300？
- [ ] `python -m pytest tests/ -q`：675 passed / 0 failed / 3 skipped？
- [ ] mock 驗證：5 個 agent 節點全數 `ok=True`？
- [ ] GUI 實測：無 `UnboundLocalError`？排版無重複列？
- [ ] 發現的其他問題？（新增 bug / 未覆蓋邊界 / 測試缺口）
