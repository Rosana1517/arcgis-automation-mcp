# Portable AI GIS 重構進度

日期：2026-10-07

| 階段 | 狀態 | 證據 |
|---|---|---|
| S0 可信基線 | DONE | `S0_BASELINE.md`；已盤點入口、Bridge、Workflow、LLM、測試與 dirty worktree |
| S1 契約與環境 | DONE_WITH_UNIT_EVIDENCE | `contracts.py`、`tool_registry.py`；Registry／契約測試通過；Worker 完整讀取修正通過 |
| S2 `export_layout` 端到端 | PASS_PREVIEW_GATE_COMMIT_PENDING | ArcMap 10.4.1 MCP 入口已重載修正版；正式路徑未建立、隔離 preview 建立成功；尚未取得人工批准，未執行 `confirm_commit` |
| S3 五工具與工作流 | UNIT_PASS_REAL_MACHINE_PENDING | Registry／Application Service／工作流提交邊界／五工具 adapter 測試通過；尚未完成五工具與四步工作流 ArcMap 10.4.1 真機驗收 |
| S4 Portable 與 agnes AI | BLOCKED_BY_GATE_1 | Gate 1 尚未通過，暫不導入 AI Agent |

## 本輪證據

- `tests/test_tool_registry_contracts.py`：4 passed。
- `tests/test_legacy_bridge_worker_protocol.py`：1 passed。
- `tests/test_engine_router.py`、`tests/test_arcpy_legacy_bridge_adapter.py` 與上述測試合計：26 passed。
- 證據等級：契約為 `unit`；既有 ArcMap 證據依 `SUPPORT_MATRIX.md` 保留為歷史 `real_machine`，不等於新架構已真機通過。

## 未完成與 blocker

1. 尚未把 CapabilityProfile 接到 Environment Detector 的實際回傳。
2. Application Service 已接入 workflow API 的新工具端點；既有 GUI／CLI／MCP 舊入口仍需逐步改接。
3. Workflow 的真實 job scope 已禁止節點自行提交；GUI／CLI／MCP 仍需統一接入 Application Service。
4. Legacy geoprocessing 與 XY data source 已改為拒絕既有輸出並設定 `overwriteOutput = False`；尚未取得 ArcMap 真機證據。
5. ArcMap 10.4.1 真機已完成環境探測、健康檢查與 `read_state`；尚未完成新架構的正式寫入驗收。
6. 指定 agency role index 不存在；本輪依 `AGENTS.md` 五個角色職責記錄審查結果。
7. S2 的 MCP 入口預覽隔離已通過；正式 ArcMap 輸出仍須在人工批准後才可提交，且尚未完成完整五工具／四步工作流驗收。

## 本輪新增證據

- Tool API、Application Service、Workflow boundary：30 passed。
- Legacy overwrite policy、ArcMap adapter、XY table、Bridge adapter：36 passed。
- `real_flow_core` 使用測試專用 `ARCGIS_JOBS_DB`：13 passed；真實 MCP 物件會只產生預覽並阻擋自動提交。
- ArcMap 10.4.1：`detect_arcmap_environment`、`doctor`、`read_state(test_assets/blank_seed.mxd)` 通過；`propose_change(export_layout)` 通過，但建立了 `test_assets/out/portable_export_layout_gate1.pdf`，因此目前不能宣稱預覽是零寫入。
- Ruff：新契約、Service、Workflow server 與 overwrite policy 測試檔通過；legacy Python 2/3 檔案的既有 Ruff 診斷依 `pyproject.toml` exclude 保留。
- Preview isolation 修正：`tests/test_export_preview_isolation.py` 與既有 ArcMap adapter／MCP script 測試合計 71 passed；正式輸出副檔名仍先驗證，預覽改寫隔離路徑。
- ArcMap 10.4.1 重測：`read_state` 通過，但目前已連線 MCP bridge 仍將 `portable_export_layout_gate1_formal2.pdf` 寫出，`preview2.pdf` 未產生；此證據為 blocker，不得進入 Gate 1。
- 工作區修正版 ArcMap 10.4.1 真機驗證：`portable_export_layout_gate1_formal3.pdf` 不存在，隔離 `portable_export_layout_gate1_preview3.pdf` 成功建立（2543 bytes）；證據等級 `real_machine`。此驗證使用工作區 `scripts.py` 與 `runner.py`，待 MCP 常駐服務重載後補做 MCP 入口證據。
- MCP 入口重測：`read_state` 通過，但 `portable_export_layout_gate1_formal4.pdf` 仍被建立且 `preview4.pdf` 未建立；確認常駐 bridge 尚未載入工作區修正版，S2／Gate 1 持續阻擋。
- 重啟後 MCP 入口重測：`read_state` 通過；`portable_export_layout_gate1_formal6.pdf` 未建立，`portable_export_layout_gate1_preview6.pdf` 建立成功（2543 bytes）；證據等級 `real_machine`，S2 預覽隔離通過。
- S3 測試：在提升權限的 Windows 執行環境完成 48 passed，涵蓋 Registry、Application Service、工作流提交邊界、五工具 adapter 與既有 agency workflow 驗證；證據等級 `unit`／`integration`，尚不等於 ArcMap 真機 Gate 1。
- S3 測試環境附註：pytest 結束時對先前暫存目錄出現 atexit `WinError 5`，但 pytest exit code 為 0；不影響本次 48 passed 結果。
- 預覽輸出隔離補強：`buffer`、`clip`、`intersection` 的 `MCPTools.propose_change` 會使用 preview workspace 輸出，pending change 仍保留正式輸出路徑；相關 MCP／Legacy adapter 測試 39 passed。
- ArcMap 10.4.1 GP 真機初測：`read_state` 成功；`buffer`（`TRACE_~1`、10 Meters）預覽逾時 60 秒並被終止，正式 `gate1_buffer6.*` 未建立；證據等級 `real_machine`，S3 GP 驗收阻擋，未執行 clip／intersection。
- GP blocker 交叉驗證：改用 `audit_points_ascii` 仍在 `buffer` 預覽逾時 60 秒，正式 `gate1_buffer_points.*` 未建立；此前 `list_layers_detailed` 亦逾時，故測試 MXD／資料來源或 ArcMap layer introspection 需另以乾淨驗收資料重建，不能反覆重試目前副本。
- 真機 `add_layer` 發現新 blocker：MCP 回傳 `_resolve_add_layer_source` 未定義；工作區已補入腳本 helper，相關本地測試 55 passed，但目前常駐 MCP 尚未重載這次修正，待重啟後再驗證。
- Runner 環境補強：明確將存在的 ArcGIS Desktop 10.4 `bin` 與 ArcMap Python 目錄加入子程序 `PATH`；runner／script 測試 46 passed，但直接啟動 `C:\Python27\ArcGIS10.4\python.exe` 仍回 WinError 623，機器層 DLL 問題未解，尚無新增真機成功證據。
- Runner 錯誤契約補強：ArcMap Python `Popen` 啟動失敗現在回傳結構化 `SubprocessLaunchError` 與 DLL／PATH 診斷提示；runner 測試 24 passed。

## 下一個執行單位

將既有 Workflow 節點改為只產生預覽結果，提交改由 Application Service 的明確批准入口處理，再接 GUI／CLI。

## 本輪新增證據（2026-10-07）

- Workflow 節點 preview-only 邊界：新增 `workflow_preview_only` job-scope 能力旗標；`export_layout` 與一般 action 節點在此 scope 只回傳預覽與 change token，不呼叫 `confirm_commit`。正式提交仍只能走 Application Service 的 HumanApproval。
- 回歸測試：`tests/test_workflow_executor.py`、`tests/test_workflow_e2e_run.py`、`tests/test_mcp_tools.py` 合計 `62 passed`；證據等級 `unit`／`integration`，不等於 ArcMap 10.4.1 真機通過。
- 測試環境仍有 pytest 結束時 Windows 暫存目錄 `WinError 5` 清理訊息，但 pytest exit code 為 0，未影響上述結果。
- Workflow API 回傳補強：`/api/workflow/run` 與 `/api/workflow/run-node` 現在會回傳 `preview_only`、`preview`（含 change token、預覽路徑及摘要），供 GUI／CLI 將預覽交給 Application Service 的人工批准提交端點；未新增自動提交路徑。
- Workflow API 回歸測試：`tests/test_workflow_e2e_run.py`、`arcmap_mcp_server/tests/test_workflow_tool.py` 合計 `19 passed`；證據等級 `integration`，不等於 ArcMap 10.4.1 真機通過。
- GUI 預覽狀態：`gui_workflow.py` 現在將 preview-only 節點顯示為「預覽完成」，並呈現 change token 與差異摘要；不再把等待人工批准誤報為執行失敗。
- GUI／工作流回歸測試：`tests/test_gui_workflow_form.py`、`tests/test_gui_workflow_mode.py`、`tests/test_workflow_executor.py`、`tests/test_workflow_e2e_run.py` 合計 `58 passed`；證據等級 `unit`／`integration`。
- CLI 人工批准入口：`real_flow_core.run_flow()` 新增可選 `approval_callback`；預設沒有 callback 時只預覽並阻擋提交。`real_flow_cli.py --approve` 會逐步顯示工具、差異、預覽檔，要求輸入 `APPROVE` 與批准者識別後才呼叫 Application Service `commit_tool`；其他輸入取消且不寫入。
- CLI／核心流程測試：`tests/test_real_flow_core.py`、`tests/test_real_flow_cli_diagnostics.py` 合計 `6 passed`；證據等級 `unit`／`integration`。
- 入口整合回歸：Application Service、Tool Registry、Workflow、MCP、CLI、GUI、Runner 與 MCP server 測試合計 `130 passed`；證據等級 `unit`／`integration`，未包含 ArcMap 五工具 Gate 1 真機驗收。
- ArcMap 10.4.1 真機重測（2026-10-07）：`ping` 通過；`doctor` 回報 ArcMap Python `C:\Python27\ArcGIS10.4\python.exe`、ArcPy 10.4.1、ArcInfo、授權有效；`read_state(blank_seed.mxd)` 通過，圖層 `TRACE_~1`、`audit_points_ascii`，資料框 `Layers`。
- `export_layout` 真機預覽：預覽檔 `test_assets/out/gate1_preview_20261007.pdf` 建立成功，2543 bytes；正式輸出 `gate1_formal_20261007.pdf` 不存在；未呼叫 `confirm_commit`。證據等級 `real_machine`，但尚不足以宣稱 Gate 1 通過。
- `add_layer` 真機重測（2026-10-07）：MCP 回傳 `NameError: _resolve_add_layer_source is not defined`，預覽未完成。工作區 `arcmap_mcp_server/scripts.py` 已包含該 helper 並有本地測試證據；錯誤 traceback 顯示常駐 MCP bridge 執行的 generated script 未載入工作區修正版。證據等級 `real_machine`，結果 `BLOCKED`；未呼叫 `confirm_commit`。

## 更新後下一個執行單位

將 GUI／CLI 的工作流執行入口改接同一個 Application Service preview/approval 契約；先完成不寫入正式 GIS 資料的介面與測試，再安排 ArcMap 10.4.1 真機驗收。

