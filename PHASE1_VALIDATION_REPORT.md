# Phase 1 驗證報告

**狀態：未通過（Gate 維持 No-Go）。** 2026-10-15 首次完成 SPEC §66
「Effective Phase 1 Gate」22 項的真機矩陣執行（`tests/realmachine_phase1_gate_matrix.py`，
17 項探針/驗收全 PASS），剩餘缺口已縮小到 5 項，詳見下表。

- **執行日期**：2026-10-15（ArcMap 10.4.1 真機，`C:\Python27\ArcGIS10.4\python.exe`）
- **執行方式**：`python tests/realmachine_phase1_gate_matrix.py`（報告 JSON：
  `.tmp/phase1_gate_report.json`）
- **證據等級**：`real_machine` = 本輪真機實跑；`unit`/`integr` = 靶向 pytest 實跑；
  `NOT_TESTED` = 本機不可取得並附原因。**NOT_TESTED 永不當 PASS**（AGENTS.md 鐵律）。

## Gate 矩陣（22 項）

| # | Gate requirement | Status | Level | Evidence |
|---|---|---|---|---|
| 1 | ArcMap 10.4.1 detection | PASS | real_machine | `engine_router.detect_environment()` → `arcpy_legacy` + ArcMap Py2.7；health_check：version 10.4.1 / Desktop / ArcInfo |
| 2 | runtime enumeration | PASS | real_machine | 4 個候選直譯器枚舉，ArcGIS bundled 命中 `C:\Python27\ArcGIS10.4\python.exe` |
| 3 | ArcPy probe | PASS | real_machine | `arcpy.ProductInfo()` = `ArcInfo`（子行程隔離探針） |
| 4 | license/extension preflight | PASS | real_machine | `CheckProduct(ArcView/ArcInfo)=Available`、`CheckExtension(Spatial)=Available` |
| 5 | dependency isolation test | PASS | real_machine + unit | 清除 `PYTHONPATH`/`PYTHONHOME` 後 arcpy 仍可用；sanitized worker env codec 3 項 unit |
| 6 | 5 core tools on Golden Dataset | **PARTIAL（2/5）** | real_machine | buffer（orchestrator case1，`test_assets/_xy_converted/trace_points3`）與 export_layout（stdio commit → PDF）真機 PASS；add_layer/clip/intersection 真機 NOT_TESTED（僅 registry/adapter unit） |
| 7 | 1 real workflow | PASS | real_machine | Buffer 鏈 preview→核准→execute→FINISHED；legacy read_state→export_layout→confirm_commit |
| 8 | worker event ordering | PASS | real_machine | orchestrator case1 `_chain_assertions`：6 事件嚴格有序 |
| 9 | event replay test | PASS | real_machine | case1 重開 store 後 `replay_events` 仍為 6 事件 |
| 10 | cancel | unit+integr PASS / real_machine **NOT_TESTED** | unit+integr | `test_worker_cancel.py` + `test_buffer_orchestrator.py` 13 passed；真機取消需長時 GP 作業，本機 Buffer 秒級完成，工時無法誠實控制（KF-016） |
| 11 | timeout | PASS | unit+integr | `test_execution_runtime.py` + `test_execution_supervisor.py` 11 passed |
| 12 | crash recovery | PASS | unit | `test_recovery.py` + commit recovery 4 passed |
| 13 | output commit | PASS | real_machine | case1 輸出落盤 + Result event；stdio commit 真實 `ExportToPDF` |
| 14 | lock handling | PASS | unit | `test_jobs_store.py` 19 passed |
| 15 | Unicode path | PASS | real_machine | case2 中文根目錄全鏈 + `realmachine_csv_chinese_acceptance.py` status ok |
| 16 | Run Store restart/resume | PASS | real_machine | case1 同路徑新連線重放（WAL 持久性） |
| 17 | Project reopen | PASS | unit+integr | `test_arcpy_legacy_bridge_adapter.py` 11 passed；真機側 isolated copy 上 read_state 成功 |
| 18 | minimal GUI | PASS | unit | GUI handlers/form/mode 10 passed |
| 19 | minimal map | PASS | unit | `test_map_contracts.py` 2 passed |
| 20 | diagnostic bundle | PASS | unit | `test_diagnostics.py` + CLI diagnostics 4 passed |
| 21 | compatibility matrix | **NOT_TESTED（跨產品）** | doc | `TOOL_COMPATIBILITY_MATRIX.md` 已建立；ArcMap×Pro 真機比對缺 Pro runtime（KF-003） |
| 22 | platform matrix | **PARTIAL** | real_machine(單平台) | Windows 真機 PASS（本矩陣）；`PLATFORM_SUPPORT_MATRIX.md` 其餘平台未測 |
| — | Claude review | **NOT_TESTED** | — | 本輪未執行外部 Claude review |

## 本輪執行的真機驗收腳本（全 PASS）

| 腳本 | 案例 | 結果 |
|---|---|---|
| `realmachine_buffer_orchestrator_acceptance.py` | case0-4（含 case1 全鏈/case2 中文/case3 OUTPUT_EXISTS/case4 digest） | rc=0 |
| `realmachine_workspace_boundary_acceptance.py` | case1-5（含 4 項拒絕場景） | rc=0 |
| `realmachine_stdio_acceptance.py` | workflow + propose/commit 正式 PDF | rc=0 |
| `realmachine_csv_chinese_acceptance.py` | 中文 CSV → XY 工作流 | rc=0 |

## 邊界覆蓋範圍聲明（KF-023，安全官 2026-10-15 審查）

本報告第 7.2/POC 第 7 章與矩陣第 6/13/15 項所引用的越界拒絕證據，覆蓋範圍是
**v2.5 Buffer 垂直切片**（buffer worker 的 input_layer/output_path，
`realmachine_workspace_boundary_acceptance.py` 5/5 PASS）。**舊棧 MCP 工具鏈
（read_state/propose_change/confirm_commit）的工作區邊界尚未實作**
（KF-023：`arcpy_adapter_utils.py:122` 恆 True，runner env 黑名單漏授權路徑
變數）。本輪為使 stdio/csv 驗收腳本通過而補設的 `ARCGIS_WORKSPACE_ROOT`
目前只是**程式碼註記**——server/worker 都不讀它，不構成資安控制，相關腳本的
通過不代表 MCP 鏈有邊界。KF-023 修復前，不得以本矩陣宣稱 MCP 鏈邊界已覆蓋。

## 本輪修復的測試設施缺陷

`realmachine_stdio_acceptance.py` 陳舊於 KF-015 工作區邊界政策落地：腳本自建
暫存工作區卻未設 `ARCGIS_WORKSPACE_ROOT`，被 fail-closed 正確拒絕（workflow
2/2 步驟失敗）。已修復：① env 補 `ARCGIS_WORKSPACE_ROOT`；② workflow 的
export 節點只到預覽，正式 PDF 需經核准閘——補上 `propose_change` →
`confirm_commit` 呼叫後全部檢查通過（PDF 落碟、seed 未動）。

## 解除 blocked 的前置條件（依序）

1. add_layer / clip / intersection 真機驗收腳本（第 6 項 3/5 缺口）。
2. Pro runtime 授權（解鎖第 21、22 項與 KF-003）。
3. 長時 GP 作業環境（解鎖第 10 項真機取消，KF-016）。
4. Claude review（第 66 節清單最後一項）。

不得以 unit/mock 結果宣稱 Phase 1 PASS；不得以「程式碼已存在」將 NOT_TESTED
升級為通過。
