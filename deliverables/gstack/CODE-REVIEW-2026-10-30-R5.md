# 獨立程式碼審查報告 R5 — FINDING-001 關閉（方案 B 落地）

- **審查者**：工程保障代理（engineering-assurance）
- **日期**：2026-10-30（晚間，接續 R4）
- **基準 commit**：`2596c73`（R4 那輪：關閉 002/003/004/005/007/008）
- **審查方法**：universal-code-review skill（八大關卡＋風險分級＋證據綁定）
- **範圍**：FINDING-001（P1，GUI 紅線 §3-6「GUI 兼任 Orchestrator」）的整治實作

## 一、結論

**FINDING-001 關閉（在地端可驗證的範圍內）；發佈判定由 BLOCK 轉為 CONDITIONAL。**

主理人於 2026-10-30 拍板**方案 B（行程內服務層）**：把「組環境→開 store→組
adapter→跑 DAG」的編排職責收進 `src/arcgis_automation/workflow/service.py`，
tkinter GUI 只呼叫服務層入口。部署模型不變（GUI 仍可單獨啟動），契約文字
同步調整（行程內服務層邊界亦是合法邊界，條件是掃描器禁用清單機械守住）。

轉 CONDITIONAL 而非 PASS 的理由：真機工作流驗收（ArcMap 授權層
`RuntimeError: NotInitialized`）與 tkinter 互動走查（headless 不可行）兩項
**仍為 NOT RUN**——這與 R4 的判定口徑一致：地端能驗的全驗了，真機項誠實留白。

## 二、變更範圍（7 檔：6 modified ＋ 2 new，1 檔同輪既有）

| 檔案 | 變更 |
|---|---|
| `src/arcgis_automation/workflow/service.py` | **新增**（128 行）：`run_workflow()` 單一入口（真跑編排＋示範 mock 路徑）、WorkflowStore 門面四函式、`demo_project_extension()` |
| `tests/test_workflow_service.py` | **新增**（151 行，5 測試）：真跑接線（create_job→for_job→audit 回寫）、示範隔離（碰 store/probe 即炸）、門面委派、副檔名偵測與退回 |
| `gui_workflow.py` | 248 → 206 行：兩個背景函式（`run_workflow_bg`／`run_workflow_real_bg`）合併為 `run_workflow_in_background()`，編排全部委派服務層 |
| `gui_workflow_logic.py` | `WorkflowStore().save()` → `workflow_service.save_user_workflow()` |
| `gui_workflow_tabs.py` | `WorkflowStore` 的 load/delete/list_all → 服務門面 |
| `gui_handlers.py` | `demo_project_path()` 的環境偵測 → `workflow_service.demo_project_extension()` |
| `tests/test_gui_redlines.py` | `_BASELINE` 13 → 6 條（見下） |
| `GUI_BACKEND_CONTRACTS.md` | §3-6 條文改寫（服務層邊界）；§3.1 欠帳表更新；§3.2 改為方案 B 落地記錄（含驗收條件狀態表） |

## 三、關閉的基線條目（棘輪同步）

`tests/test_gui_redlines.py::_BASELINE`：**13 → 6 條**。

| 條目 | 關閉方式 |
|---|---|
| R6×2（gui_workflow 兩處） | 編改收進服務層，`execute_workflow` 不再被 GUI import |
| R4×3（gui_workflow／logic／tabs） | store 直連改走服務門面 |
| R5×2（gui_workflow／demo_project_path） | `detect_environment` 偵測收進服務層 |

剩餘 6 條：R1×3（`_StructuredLog`）、R4×1（gui_handlers 離線示範的 mock）、
R5×2（real_flow_gui_main 的 collect_diagnostics）——獨立欠帳，各有理由，
`test_baseline_is_documented` 把關。

## 四、八大關卡（本次增量）

| 關卡 | 判定 | 證據 |
|---|---|---|
| 1 輸入契約 | PASS | 服務層簽名與 GUI 呼叫點逐一比對；`run_workflow(wf, path, real=, progress_callback=)` |
| 2 失敗路徑 | PASS | 例外仍由 GUI 背景執行緒轉佇列事件（行為等價）；服務層不吞例外 |
| 3 資料流 | PASS | audit 事件回寫 store 的接線由 `test_real_path_wires_job_store_and_audit` 逐項斷言 |
| 4 資源管理 | PASS | 無新增資源；store 開關只在真跑路徑、語意與搬遷前一致 |
| 5 維護性 | PASS | 編排邏輯從 GUI 執行緒移入可測模組；5 個單元測試直接釘接線 |
| 6 安全 | PASS | 兩段式預覽／批准語意未動（服務層只是編排，工具層閘門不變） |
| 7 監控回滾 | PASS | 紅線棘輪＋基線理由＋新測試三重把關；回滾＝revert 本輪 commit 即回 R4 狀態 |
| 8 責任驗收 | **CONDITIONAL** | 地端全綠；真機工作流與 tkinter 走查 NOT RUN（見第六節） |

## 五、驗證記錄（可追溯，2026-10-30 晚）

| 項目 | 指令 | 結果 |
|---|---|---|
| 新測試＋紅線 | `pytest tests/test_workflow_service.py tests/test_gui_redlines.py -q` | **19 passed, 1 warning** |
| 安全電池 | `pytest -m "not realmachine and not gp and not dist_smoke" -q` | **1453 passed, 3 skipped, 11 deselected** |
| ＋EXE 護欄 | `pytest -m "not realmachine and not gp" -q` | **1461 passed, 3 skipped, 3 deselected** |
| ruff | `ruff check src tests scripts` | All checks passed |
| mypy | `mypy src` | Success: no issues found in **74** source files（R4 為 73，+1＝service.py） |
| EXE 重建 | `build_exe.ps1` | exit 0；日誌明載「Building because gui_workflow.py changed」 |
| EXE 打包內容 | `CArchiveReader`/`ZlibArchiveReader` 解析 `dist/arcgis_automation_smoke_test_gui.exe` | **`arcgis_automation.workflow.service` 確認在 PYZ 內**（含 executor/store/models 全套 workflow 模組）——非推測，直接開檔驗證 |

已知情事（非回歸）：skipped 3↔4 浮動為 headless Tk 探測的設計行為；根目錄
`gui_workflow_tabs.py` 有 2 個既有 ruff F401（不在門檻範圍 `src tests scripts`，
HEAD 上即存在，本輪未動該 import 行）。

## 六、未驗證範圍（誠實記錄）

| 項目 | 狀態 | 原因 |
|---|---|---|
| ArcMap 真機工作流跑完 | **NOT RUN** | 本機授權層 `RuntimeError: NotInitialized`；須在授權機器補驗（§3.2 驗收條件 3） |
| tkinter 互動走查（modal、佇列輪詢、進度條） | **NOT RUN** | headless 不可行；須人工走查（§3.2 驗收條件 4） |
| ArcGIS Pro 路徑 | **NOT RUN** | 無 Pro 授權（FINDING-006 同因，維持 UNVERIFIED） |

## 七、需求追蹤

| 需求 | 狀態 |
|---|---|
| FINDING-001（R6 整治，方案 B） | **已關閉（地端可驗範圍）** |
| FINDING-002/003/004/005/007/008 | R4 已關閉，本輪無變動 |
| FINDING-006（Pro 端 docstring 矛盾） | 維持 UNVERIFIED（無授權） |
| 契約 §3-4/§3-6 字面 | 已同步（§3.2 記錄決策與理由） |

## 八、交付決策

- **可合入**。回滾策略：revert 本輪 commit 即回到 R4 狀態（基線條目與程式碼同步回退）。
- 發佈（release）仍需：①真機工作流補驗；②tkinter 人工走查；③FINDING-006 待 Pro 機器。
- 後續欠帳（不阻擋本輪）：R1×3（`_StructuredLog` 待 RunState 事件源）、R4×1／R5×2
  （gui_handlers mock 與 collect_diagnostics）。
