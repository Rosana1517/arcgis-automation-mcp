# Phase 1 驗證報告

**狀態：矩陣全綠（22/22）、Claude review 與 Gate 1 第三項皆已完成，第 10 項
cancel 已升級為 real_machine，但 Gate 維持 No-Go（缺真機條件的兩項不升級）。**
2026-10-16 第四輪真機矩陣（`tests/realmachine_phase1_gate_matrix.py`，
**22/22 項 PASS、exit 0**，10m21s，`.tmp/phase1_gate_run8.log`）：本輪將 Gate
第 10 項「cancel」的真機驗收腳本 `realmachine_cancel_acceptance.py` 接線
（4/4，58.8s）——10k 點 500m Buffer 作誠實長時 GP（probe 實測 boot 7.8s +
GP 16s），合作取消落 GP 中段走完整取消鏈（CANCEL_ACK+CLEANUP+FINISHED
{cancelled}+輸出清除）、強制取消走 kill→RUN_CANCEL_TIMEOUT 鏈、not_active
語義；過程中實證並修復 KF-033（arcpy 持 GIL 使 GP 中途取消被檢查點競賽吞掉，
`cancel_run` 曾誤報 cancelled_cooperatively）。該項由 STATIC_ITEMS
（unit+integr）移入 ACCEPTANCE 清單（real_machine），矩陣項數仍為 22。
同日由無共享上下文的獨立 Claude 實例完成 review（總評 🟡 有條件通過），
其實證的兩個邊界漏網欄位已修復並真機 6/6 驗證。
矩陣 22 項與 Claude review 全部 PASS；剩餘缺口為矩陣**本機不可測**的 2 項
（第 21 項跨產品矩陣、第 22 項單平台）——依 AGENTS.md 鐵律維持 NOT_TESTED，
**不得以「程式碼已存在」升級為通過**。

- **執行日期**：2026-10-16（ArcMap 10.4.1 真機，`C:\Python27\ArcGIS10.4\python.exe`）
- **執行方式**：以**具 pytest 的 Py3 解譯器**跑 `tests/realmachine_phase1_gate_matrix.py`
  （本機為 `C://Program Files\Python39\python.exe`；矩陣的 unit/integration 項以
  `sys.executable -m pytest` 執行，用 `.venv-mcp`（無 pytest）跑會使靜態項
  全數假 FAIL——2026-10-16 run7 實測教訓）。報告 JSON：
  `.tmp/phase1_gate_report.json`；日誌 `.tmp/phase1_gate_run8.log`）
- **本輪矩陣涵蓋**：5 項 Py2.7 探針 + 10 支真機驗收腳本（前輪 9 支 +
  `realmachine_cancel_acceptance.py`）+ 7 組靶向 pytest（cancel 移入真機後）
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
| 6 | 5 core tools on Golden Dataset | **PASS（5/5）** | real_machine | buffer（orchestrator case1，`test_assets/_xy_converted/trace_points3`）與 export_layout（stdio commit → PDF）真機 PASS；add_layer/clip/intersection 由 `realmachine_core_tools_acceptance.py` 6/6 補齊（真 MCP server + 真 ArcMap 子行程：add_layer 後 `read_state` 確認圖層入庫、clip/intersection 輸出落碟） |
| 7 | 1 real workflow | PASS | real_machine | Buffer 鏈 preview→核准→execute→FINISHED；legacy read_state→export_layout→confirm_commit |
| 8 | worker event ordering | PASS | real_machine | orchestrator case1 `_chain_assertions`：6 事件嚴格有序 |
| 9 | event replay test | PASS | real_machine | case1 重開 store 後 `replay_events` 仍為 6 事件 |
| 10 | cancel | **PASS** | real_machine | `realmachine_cancel_acceptance.py` 4/4（接線進本矩陣 ACCEPTANCE）：10k 點 500m Buffer 作誠實長時 GP（probe 實測 boot 7.8s + GP 16s），case1 合作取消（grace 60s，cancel 落 GP 中段）→ CANCEL_ACK+CLEANUP{cleaned}+FINISHED{cancelled}+26MB 部分輸出由 `_discard_partial_output` 清除；case2 強制取消（grace 2s，GP 未完）→ kill → RUN_CANCEL_TIMEOUT+FINISHED{cancelled}+輸出移除；case3 not_active 語義。過程中實證並修復 KF-033（arcpy 持 GIL 使 GP 中途取消被檢查點競賽吞掉）；單元回歸 `test_cancel_race_kf033.py` 4 項。KF-016 真機缺口關閉 |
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
| — | Claude review | **PASS** | real_machine（獨立實例讀碼審查） | 2026-10-16 由**無共享上下文**的獨立 Claude 實例審查 commit `fe6502d`（33 檔 +1700/-164）：總評 🟡 有條件通過；實證 KF-028 兩個邊界漏網欄位（`output_dir`／`preview_path`，已修復並真機 6/6 驗證）+ KF-029 兩個 CSV 取捨（已記錄）；宣稱 vs 實際逐項判定（KF-026/025 已達成、KF-023 部分達成→已補、KF-027 大部分達成）；證據誠信檢查未發現把 unit/mock 當真機宣稱，矩陣 PASS 判定不可被 rc=0 偽造 |
| G1-3 | Gate 1 第三項：SPEC §5 S3 固定驗收工作流 | **PASS（11/11）** | real_machine | 新腳本 `realmachine_spec_s3_chain_acceptance.py`：Phase B 落地鏈（add_layer ×2 → read_state → buffer 0.5 → clip → intersection → export_layout，每步 propose→commit 同 spec 並斷言 propose 不落地正式輸出）+ Phase A 節點鏈（run_workflow 節點 schema 參數名，preview-only 產物落盤）+ Phase C 五項驗收（幾何／CRS=GCS_WGS_1984／欄位／輸出／原始資料 sha256 不變）。過程中修掉 KF-030（節點↔adapter 參數名錯配）、KF-031（預覽輸出檔名連字號 → ERROR 000354）、KF-032（arcpy 首次 Describe 假 'File' 描述）；見 `.tmp/s3_chain_run3.log` |

## 本輪執行的真機驗收腳本（全 PASS）

| 腳本 | 案例 | 結果 |
|---|---|---|
| `realmachine_buffer_orchestrator_acceptance.py` | case0-4（含 case1 全鏈/case2 中文/case3 OUTPUT_EXISTS/case4 digest） | rc=0 |
| `realmachine_workspace_boundary_acceptance.py` | case1-5（含 4 項拒絕場景） | rc=0 |
| `realmachine_stdio_acceptance.py` | workflow + propose/commit 正式 PDF | rc=0 |
| `realmachine_csv_chinese_acceptance.py` | 中文 CSV → XY 工作流 | rc=0 |
| `realmachine_mcp_boundary_acceptance.py` | MCP 鏈邊界 4 案例（KF-023） | 4/4 PASS |
| `realmachine_core_tools_acceptance.py` | add_layer ×2 + read_state + clip + intersection（第 6 項） | 6/6 PASS |
| `realmachine_xls_acceptance.py` | .xls → XY 圖層 3 案例（KF-025） | 3/3 PASS |
| `realmachine_xlsx_acceptance.py` | .xlsx → XY 圖層 3 案例（KF-025/027） | 3/3 PASS |
| `realmachine_spec_s3_chain_acceptance.py`（新） | Gate 1 第三項：落地鏈 6 步 + 節點鏈 2 節點 + 五項驗收 | 11/11 PASS（`.tmp/s3_chain_run3.log`） |
| `realmachine_cancel_acceptance.py`（新） | Gate 第 10 項：合作取消（GP 中段，CANCEL_ACK+CLEANUP+FINISHED{cancelled}+輸出清除）+ 強制取消（grace 2s → kill → RUN_CANCEL_TIMEOUT 鏈）+ not_active | 4/4 PASS（`.tmp/kf016_cancel_run3.log`） |

## 本輪修復的真機鏈缺陷（2026-10-15）

除 KF-023（MCP 鏈邊界）外，本輪為補齊第 6 項與對齊 xls/xlsx 驗收，在真機上
揭露並修復了三個舊棧缺陷（詳見 `KNOWN_FAILURES.md`）：

- **KF-025（已修）**：`.xlsx` 的 add_xy_table 在邊界政策下完全不可用——bridge 的
  Excel→CSV 暫存 CSV 建在 `%TEMP%`，被 worker 邊界正確拒絕。改為暫存落政策根
  （cleanup 護欄同步擴充但未放寬）。
- **KF-026（已修）**：worker 錯誤被完全遮蔽——含中文路徑的 traceback 使 Py2
  `json.dumps` 崩潰、結果檔變 0 bytes，父行程只看到 JSON 解析錯誤。harness 新增
  `_text()` 逐編碼正規化 + 父行程結構化錯誤。**此缺陷先前遮蔽了所有 worker 錯誤**。
- **KF-024（已修）**：legacy `propose_change` 對 GP 動作（buffer/clip/intersection）
  非無副作用——真的執行 GP 並把**正式輸出**寫到磁碟，同 spec 的 propose→commit
  必在 commit 撞 `ERROR 000725`，核准閘實務上不可用，且違反 SPEC §5 S2「提交
  不可覆寫既有輸出」。修復：propose 模式的 GP 輸出導向正式輸出的
  `_arcgis_preview` 姊妹目錄，commit 仍寫正式路徑。真機 7/7 PASS，**全部以
  同一份 spec 走 propose→commit** 並斷言 propose 後正式輸出尚不存在。
  殘留：`add_xy_table` 的 propose 仍落地（`_xy_converted`／`output_dir`）。

## 邊界覆蓋範圍聲明（KF-023，2026-10-15 已修復）

本報告第 7.2/POC 第 7 章與矩陣第 6/13/15 項所引用的越界拒絕證據，覆蓋範圍是
**v2.5 Buffer 垂直切片**（buffer worker 的 input_layer/output_path，
`realmachine_workspace_boundary_acceptance.py` 5/5 PASS）。

**2026-10-15 晚已補齊舊棧 MCP 鏈**（KF-023）：安全官審查提出後，真機實測
確認「模板 codegen 鏈」此前完全沒有邊界（root 外 project_path 的 read_state
成功、root 外 output_path 的 confirm_commit 真的寫檔）。修復方式：MCP tool
入口單點把關（`arcmap_mcp_server/server_boundary.py`，涵蓋 project_path 與
change_spec 的 output_path/data_path/**table_path**/_arcgis_bridge_xy_output_dir）
+ adapter 鏈補 `arcpy_legacy_spec_paths.py` + runner env 黑名單改樣式攔截。
真機驗收 `tests/realmachine_mcp_boundary_acceptance.py` 4/4 PASS（合法路徑仍
成功、三類越界全部結構化拒絕且不落地）。**複查補漏**：模板鏈 add_xy_table 的
`table_path` 原未納入檢查，而它的輸出寫到 `dirname(table_path)/_xy_converted`
——不檢就是「輸出落地在政策根之外」的寫入漏洞，已補入兩份 SPEC_PATH_KEYS
（單元 17 項，含 table_path 越界）。

**2026-10-16 獨立 Claude 審查再補兩欄**（KF-028）：審查以讀碼實證本輪新增的
兩個寫入目標漏網——(1) `output_dir`：本輪讓兩條鏈的 add_xy_table 都讀
`change_spec["output_dir"]` 作為 shapefile 落點（並 `os.makedirs` 建立），
但兩份 `SPEC_PATH_KEYS` 都沒有這個鍵，`{"table_path":<根內>,
"output_dir":"C:\\evil"}` 可把產物寫到政策根外而不觸發任何檢查（屬本輪自傷）；
(2) `preview_path`：`propose_change` 的直接 tool 參數，`ExportToPNG` 會往它
寫檔，但守衛只查 project_path 與 change_spec。修復：兩份清單補
`("output_dir","output_path")`，`guard_workspace_boundary` 新增 `preview_path`
參數並在 propose_change 接線。真機驗收 **6/6 PASS**（新增 case5/case6：
兩欄位越界皆回 `WorkspaceBoundaryError / outside_workspace / output_path`，
且目錄與檔案不落地）。

**殘留**：preview/staging 相關的六個環境 consumer（ARCGIS_PREVIEW_DIR 等）與
`symbology_layer_file`（唯讀樣式檔）仍屬 KF-015/D-018 追蹤範圍，尚未納入政策根
約束。另 `xy_table_prep` 轉出 CSV 的兩個取捨（UTF-8 編碼 vs ArcMap ANSI 驅動、
衍生 CSV 的可預期覆寫）記錄於 KF-029。

## 本輪修復的測試設施缺陷

`realmachine_stdio_acceptance.py` 陳舊於 KF-015 工作區邊界政策落地：腳本自建
暫存工作區卻未設 `ARCGIS_WORKSPACE_ROOT`，被 fail-closed 正確拒絕（workflow
2/2 步驟失敗）。已修復：① env 補 `ARCGIS_WORKSPACE_ROOT`；② workflow 的
export 節點只到預覽，正式 PDF 需經核准閘——補上 `propose_change` →
`confirm_commit` 呼叫後全部檢查通過（PDF 落碟、seed 未動）。

## 解除 blocked 的前置條件（依序）

1. Pro runtime 授權（解鎖第 21 項與 KF-003）。
2. 其他平台（解鎖第 22 項單平台矩陣）。

（第 10 項真機取消已於 2026-10-16 以 10k 點 500m Buffer 的誠實長時 GP 解鎖
——「本機 Buffer 秒級完成」的前提不成立：500m 重疊 union 的 GP ~16s，
`realmachine_cancel_acceptance.py` 4/4，過程中修復 KF-033；add_layer /
clip / intersection 真機驗收已於 2026-10-15 完成，第 6 項轉 PASS；Claude
review 已於 2026-10-16 由獨立 Claude 實例完成，見上表最後一列。）

不得以 unit/mock 結果宣稱 Phase 1 PASS；不得以「程式碼已存在」將 NOT_TESTED
升級為通過。
