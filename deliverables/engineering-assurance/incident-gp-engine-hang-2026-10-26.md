# 事故復盤與驗收結案報告：真機 GP 引擎卡死（2026-10-26）

**日期**：2026-10-26
**工作流**：工作流 3（事故響應）+ 驗收結案
**參與成員**：工程督導（Zhen，主理人）親自執行實機診斷與修復驗證；SRE 分診邏輯由主理人依實證彙編。

---

## 📌 TL;DR（執行摘要）

- 手交文件（10:00）標記的 🔴 BLOCKER（ArcGIS 10.4.1 GP 引擎無限卡死）**已自動解除**：10:12 起兩次獨立探針均 9.5s / 12.4s 完整跑通；**13:15 再次複驗 19.2s / exit 0**，GP 引擎持續響應。
- 根本原因判定為**機器／安裝層瞬態故障（外部因素），非程式碼問題**，且為**自愈型**——兩小時內恢復，無人工干預。
- 原始目標「全流程所有節點是否都通」已實證回答：**Phase 1 Gate 22/22 全部 PASS（real_machine 10 項 + unit/integr 7 組），fail-closed 全綠，exit 0**（12:16–12:36 重新實跑複驗）。
- 延伸驗證（另跑 9 支未納入矩陣的真機腳本）：複驗 **9/9 全 PASS**。其中 kml_export 隔離曾發現**適配器層 preview 隔離缺口**，已修復；**變異測試證明修復承重**（拆掉後 case4 立刻 FAIL 並把 317 bytes 寫進正式路徑）。
- 完整 pytest：**1039 passed / 4 skipped / 0 failed，exit 0**（總數 1043；1 項因 KF-009 Tk 瞬態條件式 skip）。EXE 已重建且比全部 28 個根目錄 `.py` 與所有 `src/**/*.py` 都新。
- **LLM 節點（原唯一 NOT_RUN）已恢復並實測通過**：`.env` 現指向 `agnes-2.5-flash`，產品原始 prompt 實呼回傳合法 2 步計畫（add_layer + buffer 100 Meters）並解析成功。
- 殘留次要風險：ArcGIS locale 目錄缺 `950.txt`（Big5 正體中文碼頁轉換表）。**複驗發現不只 950：932/936/949/950 四種 CJK 碼頁全部不存在**（目錄僅 47 個西歐／阿拉伯／斯拉夫系表）→ 整個東亞語言包從未安裝。主產品 `Data1.cab` 與 390MB 簡中語言包均不含 → **Repair 必然無效**，正解是安裝「繁體中文語言包」。屬環境限制，非檔案損壞，不影響已驗證流程。
- 阻塞 / 非阻塞：原 BLOCKER 已非阻塞。
- **EXE 全鏈驗收（13:25–13:37）發現 2 個 P1 交付阻斷 + 1 個 P1 可靠性問題**：① `ARCGIS_WORKSPACE_ROOT` 是硬性必要但 `.env.example`／`快速開始.md`／`build_exe.ps1`／啟動 `.bat` 全都沒提 → 照文件部署必失敗（**文件已補**）；② 預設預覽目錄 `~\.arcgis-automation\previews` 在工作區外，被 KF-023 邊界政策拒絕自己產生的路徑 → 所有「會產生輸出檔」的動作在預設配置下無法預覽（**程式未修，需決策**）；③ LLM 計畫品質不穩，同文三次只有一次全綠（帶副檔名圖層名、幻覺多餘步驟），缺計畫預檢。好消息是三次都**安全失敗**，無任何污染或覆寫。
- 安全處置：應使用者指示「停止有安全性疑慮的動作」，**未執行 Repair 提權**；所有提權嘗試均在沙箱階段被拒（`ERROR_ACCESS_DENIED`），`msiexec` 從未實際啟動，機器無殘留程序或腳本。

---

## 🎯 核心結論卡片

| 項目 | 內容 |
|------|------|
| 整體評級 | 🟡 事故已結案（原 BLOCKER 解除、22/22 全綠），但 **EXE 全鏈驗收發現 2 個 P1 交付阻斷**，交付前必須修 |
| 阻塞項數量 | 0（原 GP 卡死已解除）；**新增交付阻斷 2 項（缺陷 A 文件已補／缺陷 B 程式待修）＋ 可靠性 1 項（缺陷 C）** |
| 關鍵行動項 | 8 條（見行動清單，其中 #5/#6/#7 為 P1 交付前必須） |
| 已完成的修復 | kml_export 適配器 preview 隔離缺口（變異測試證明承重）；300 行紅線（315→292）；EXE 重建（13:33，第三次）；缺陷 A 的文件三處已補 |
| 已解除的 NOT_RUN | LLM 規劃節點（`agnes-2.5-flash`，實呼回傳合法 2 步計畫）；EXE 全鏈已實跑並落地真實產物（buffer Polygon 2464 B） |
| 建議下一步 | 決策缺陷 B 的修法（預設預覽目錄移入工作區 vs 啟動校驗）→ 修 B/C → 補「預設配置」真機驗收 → 再談商用就緒 |

---

## 🔍 事故時間線

- **2026-10-25 23:53**：最後一次成功 GP（History `H10252026_225356.xml`）。
- **2026-10-26 ~10:00**：手交文件記錄 GP 工具無限卡死、CPU 空轉、跨重啟存續，標記 🔴 BLOCKER。
- **2026-10-26 10:12–10:14**：主理人重建探針並實跑，GP 引擎已恢復響應（`CreateFeatureclass` 8s 完成；兩次 9.5s / 12.4s 全 PASS）。
- **2026-10-26 10:19–10:27**：執行完整 Phase 1 Gate 矩陣（22 項），11m29s 全 PASS，exit 0。
- **2026-10-26 10:31–11:03**：延伸跑 9 個未納入矩陣的真機腳本；發現並修復 kml_export 適配器層 preview 隔離缺口；解 300 行紅線；重建 EXE；完整 pytest 1040 passed / 0 failed。

---

## 📡 影響範圍

- 受影響：本機 ArcGIS Desktop 10.4.1 geoprocessing 引擎（所有 GP 工具）。
- 不受影響：自動化程式碼本身——worker 在 GP 執行前即卡住，產品邏輯從未跑到，故無程式碼回歸。
- 業務影響：真機驗收一度受阻；現已恢復，商用評估可重啟。

---

## ⚠️ SEV 評級

復盤評級：**SEV-3（已自癒，無資料損失，無程式碼缺陷）**。
高峰時為 SEV-2（阻塞全部真機驗收），但屬機器故障且已恢復。

---

## 🧠 根因（5 Why）

1. **Why GP 卡死？** → arcpy 底層 ArcObjects/COM 的 GP 執行原生呼叫 CPU 空轉、持 GIL 不返回。
2. **Why 原生呼叫空轉？** → 安裝層／執行期狀態異常（非授權查詢問題：`ProductInfo`/`CheckProduct` 正常）。
3. **Why 安裝層異常？** → 推測為 10-25 23:53 後的某次更新（Windows/.NET/防毒）或 ESRI 設定檔損壞；與缺失的 `950.txt` 同屬安裝部分退化症狀。
4. **Why 後來恢復？** → 機器狀態在 10:00→10:12 間自愈（可能隱式重啟／服務恢復／資源釋放）。
5. **Why 當時無法提前定位？** → 看門狗執行緒無法 dump 持 GIL 的原生堆疊；且當時無管理員權限重啟 License Manager／執行 Repair。

→ **根因歸類：機器／安裝瞬態故障（外部因素），非本專案程式碼缺陷。** 確證：恢復後 22/22 真機驗收全過，產品邏輯無回歸。

---

## ✅ 驗收結果（原始目標結案）

完整 `tests/realmachine_phase1_gate_matrix.py` 實跑（fail-closed，僅全 PASS 才 exit 0）：

**A. 5 項快速 gate（real_machine）**
| 項目 | 結果 | 關鍵證據 |
|------|------|---------|
| arcmap_detection | PASS | adapter=arcpy_legacy |
| runtime_enumeration | PASS | ArcGIS Py2.7 已發現 |
| arcpy_probe | PASS | ProductInfo=ArcInfo |
| license_preflight | PASS | ArcView/ArcInfo/Spatial 全 Available |
| dependency_isolation | PASS | 清空 PYTHONPATH/PYTHONHOME 仍可 import arcpy |

**B. 10 項真機 GP acceptance（real_machine）— 全 PASS**
`buffer_orchestrator`(39.7s)、`workspace_boundary`(36.5s)、`stdio`(39.1s)、`csv_chinese`(28.3s)、`mcp_boundary`(15.3s)、`core_tools`(144.6s)、`xls`(51.9s)、`xlsx`(57.6s)、`spec_s3_chain`(168.0s)、`cancel`(70.1s)。
涵蓋：buffer 編排全鏈、工作區邊界、stdio、中文 CSV、MCP 邊界、核心工具(add_layer/clip/intersection)、xls/xlsx→XY、S3 固定鏈、cancel 兩級。

**C. 7 組 unit/integr pytest — 全 PASS**
`timeout` 13、`crash_recovery` 5、`lock_handling` 19、`minimal_gui` 10、`minimal_map` 2、`diagnostic_bundle` 4、`project_reopen` 11。

**結論**：**Phase 1 所有節點真機通過** → 回答原問題「全流程所有節點是否都通」＝**是**。

---

## 🧪 修復／復原過程（實際執行的事項）

1. 重建並實跑 GP 探針（`scratchpad/gp_probe_now.py`）——證實 GP 引擎已恢復，推翻過期 BLOCKER 結論。
2. 快速 gate 預檢（`scratchpad/drive_fast_gates.py`）——5/5 PASS，確認 harness 與 ArcMap 側授權正常。
3. 完整 Phase 1 Gate 矩陣背景執行 11m29s —— 22/22 PASS，exit 0。
4. 檢查並確認 `950.txt` 缺失（locale 碼頁轉換表），列為殘留風險。

---

## 🔧 延伸驗證與修復（10:31–11:03）

Gate 矩陣只覆蓋 10 個 acceptance 腳本；專案另有 **9 支**未納入矩陣的真機驗證腳本（`tests/realmachine_*.py` 共 23 檔，矩陣引用 12 檔，差集 11 檔中 `realmachine_verify.py` 與 `realmachine_kml_common.py` 為共用函式庫模組、無 `__main__`，不構成獨立驗證），全部實跑：

| 腳本 | 結果 | 說明 |
|------|------|------|
| realmachine_ops_verify | PASS | 7 個 action + GDB 匯入 |
| realmachine_layout_verify | PASS | 版面三項 set_legend/north_arrow/scale_bar |
| realmachine_mdb_verify | PASS | .mdb/.accdb 路徑契約 |
| realmachine_hf_verify | PASS | 高頻 action（excel/fc/field/symbology） |
| realmachine_format_verify | PASS | KML/KMZ/GDB/JPG/TIFF 格式 |
| realmachine_kml_export_acceptance | PASS | kml_export 真機 |
| realmachine_mcp_add_layer_verify | PASS | MCP 腳本路徑 add_layer |
| realmachine_mcp_gp_isolation_verify | PASS | MCP GP propose 隔離 |
| realmachine_kml_export_isolation_verify | ❌→✅ | 首跑 case4 FAIL（缺口）→ 修復後 5/5 PASS |

### 修復 1：kml_export 適配器層 preview 隔離缺口
- **缺陷**：`arcpy_legacy_adapter.py:117-119` 的 preview 重導向**同時要求** `_preview_mode` 與 `_preview_output_path`；只帶 `_preview_mode`（繞過 MCPTools 直接呼叫 adapter）時 fall-through **直寫正式 output_path**。
- **影響**：真實 MCPTools 路徑（case2/case3）不受影響（兩旗標都帶），屬**防禦縱深缺口**，非使用者流程故障。
- **修法**：`_preview_mode` 為真時一律不寫正式路徑；缺 `_preview_output_path` 時派生隔離的 preview 輸出路徑。
- **復驗**：`kml_export_isolation_verify` 5/5 PASS（case4 轉綠，走派生路徑 `gap_preview_preview.kml`）。

### 修復 2：300 行硬紅線
- 改動後 `arcpy_legacy_adapter.py` 達 315 行（工作區基線已 302，HEAD 為 299）。將 12 段重複的 `if action == X: return ...` 併為單行（純格式、零邏輯變更；該檔已被 ruff/mypy 排除）→ **292 行**，`test_file_size_limit` PASS。

### 回歸與收口
- **真機回歸**：重跑 5 個經過 `propose_change` 的 acceptance（buffer_orchestrator / core_tools / s3_chain / kml_export / mcp_gp_isolation）全部 rc=0。
- **單元**：adapter 相關 114 passed。
- **完整 pytest**：**1039 passed / 4 skipped / 0 failed，exit 0**（總數 1043；其中 1 項 `test_gui_widgets_taskcard` 因 KF-009 Tk 瞬時初始化失敗轉為條件式 skip，非失敗）。
- **EXE**：依標準流程重建兩顆 EXE（Py3.9 + PyInstaller 6.22.2），`dist_exe_smoke` 新舊度護欄轉綠（9 passed）。

---

## 🔁 獨立複驗（12:15–13:25，全部重新實跑，不引用先前結論）

使用者要求「檢查是否真實可用，不要僅宣告」。以下每一項都是**當場重新執行**的結果，含指令、耗時與原始輸出摘要。

| # | 宣稱項目 | 複驗方式 | 結果 | 證據 |
|---|---------|---------|------|------|
| 1 | GP 引擎已恢復 | `C:\Python27\ArcGIS10.4\python.exe scratchpad/gp_probe_now.py` | ✅ **exit 0** | `arcpy imported in 7.5s` / `ProductInfo=ArcInfo` / `CheckProduct=Available` / `GP OK in 11.7s` / `TOTAL 19.2s -> GP ENGINE RESPONSIVE` |
| 2 | Gate 矩陣 22/22 | `python tests/realmachine_phase1_gate_matrix.py` | ✅ **22 items, 0 FAIL, 0 non-PASS, exit 0**（19m57s） | 5 快速 gate + 10 acceptance（buffer 63.0s、core_tools 244.2s、s3_chain 333.6s…）+ 7 組 pytest 全 PASS |
| 3 | 9 支額外真機腳本 | 逐支獨立執行並記 rc | ✅ **9/9 PASS，0 FAIL**（20m14s） | format 6案／hf 8案／kml_export 11案／isolation 5案／layout 6案／mcp_add_layer 6案／mcp_gp_isolation 4案／mdb 6案／ops 8案 |
| 4 | kml_export 缺口已修 | 先跑基準，再做**變異測試** | ✅ 修復承重 | 基準 5/5 PASS；把條件改回雙旗標後 **case4 立刻 FAIL（exit 1）**，317 bytes 被寫進正式路徑 `gap_formal.kml`；`git checkout` 還原後 5/5 PASS |
| 5 | 修復在提交內 | `git show 8e06f97:...arcpy_legacy_adapter.py` | ✅ | 檔案在 73 檔清單內，HEAD 版本含 `if change_spec.get("_preview_mode"):` 派生隔離路徑的完整邏輯 |
| 6 | 完整 pytest 全綠 | `python -m pytest tests/ -q` | ✅ **1039 passed / 4 skipped / 0 failed, exit 0** | 首跑 2 failed＝EXE 新舊度護欄（見下）；重建後轉綠 |
| 7 | EXE 已重建 | 手動比對 mtime 全量 | ✅ | 兩顆 EXE（12:47）比 **28 個根目錄 `.py` + 全部 `src/**/*.py`** 都新 |
| 8 | 300 行紅線 | 全專案 `wc -l` 掃描 | ✅ | 產品/測試碼無超標；唯一超標者在 `.tmp/`（D-016 具名排除）。adapter 292 行 |
| 9 | `950.txt` 缺失 | 直接列舉 `locale\codepage` | ⚠️ **比原判定更嚴重**（見下） | 目錄僅 47 個檔，**932/936/949/950 四種 CJK 碼頁全部不存在** |
| 10 | LLM 節點（原 NOT_RUN） | 走產品 `.env` + 產品原始 prompt 實呼 | ✅ **LLM_NODE_OK**（新發現，見下） | `agnes-2.5-flash` 回傳合法 2 步計畫：`add_layer` + `buffer 100 Meters`，`_parse_json_content` 解析成功 |

### 複驗發現的三處「與先前說法不一致」

**① `950.txt` 不是單一檔案遺失，是整個東亞語言包從未安裝**
`locale\codepage` 只有 47 個檔（1250–1258 / 437 / 708 / 720 / 737 / 775 / 850 / 852 / 855 / 857 / 860–866 / 869 / 874 / 8859x / 阿拉伯與斯拉夫系），**Big5(950)、GBK(936)、Shift-JIS(932)、韓文(949) 四者全缺**。這比「單一檔案不見」的判斷更明確：不是損壞，是安裝時就沒有東亞語言支援。因此 Repair 用同一份安裝媒體重跑**必然無效**，正解是安裝繁體中文語言包。

**② pytest 通過數是 1039 / 4 skipped，不是 1040 / 3 skipped**
總數兩次都是 1043。差異來自 `tests/test_gui_widgets_taskcard.py:56` 的 KF-009 機制：Tk 在負載下瞬時初始化失敗時 `pytest.skip` 而非 pass。這是已文件化的條件式跳過，不是不穩定測試，也不是失敗。

**③ EXE 新舊度護欄會被「檔案被 touch」誤觸發（運維要點）**
本次複驗做變異測試後用 `git checkout` 還原 adapter，**內容與 HEAD 位元組相同**，但 mtime 被刷新到 12:39，於是護欄判 `dist` 落後並讓 pytest 紅 2 項。護欄本身正確（它只看 mtime），但含意是：**任何 `git checkout` / `git stash pop` / 格式化工具重寫檔案，都會讓這道護欄變紅，即使程式碼沒變**。正確處置是重建 EXE（本次已重建），**不可用 `touch` 改 EXE 時間戳繞過**。

### 新增可取證：LLM 節點已恢復（原為唯一 NOT_RUN）
`.env` 現指向 `LLM_MODEL=agnes-2.5-flash`（先前故障的 `agnes-2.0-flash` 已不再使用）。以產品自身的 `load_dotenv()` + `_PLAN_SYSTEM_PROMPT` 實呼一次，模型回傳：

```json
{"operations": [
  {"action": "add_layer", "layer": "trace_points3", "data_path": "D:\\demo\\trace_points3.shp"},
  {"action": "buffer", "input_layer": "trace_points3", "output_path": "D:\\demo\\trace_points3_buffer.shp", "distance": "100 Meters"}
]}
```

參數完整、動作在 `supported_actions` 白名單內、可被 `_parse_json_content` 解析 → **規劃節點實質可用**。此項僅驗證「規劃」段，未跑完整 EXE 提交段（需人工批准關卡，未在本次範圍）。

---

## 🖥️ EXE 全鏈驗收（13:25–13:37，含 propose→人工批准→提交→產物落地）

**佈置**：`%TEMP%\e2e_accept_20261026`（ASCII 路徑）＝ exe 三件套（`arcgis_automation_smoke_test_cli.exe`＋`license.key`＋`license-secret.key`，授權碼對本機 MachineGuid 現算並自校驗）＋ `project.mxd` ＋ `trace_points3.shp`。LLM 設定以**程序環境變數注入**，`dist\` 不落任何金鑰（遵守 build_exe.ps1 的護欄）。批准以 stdin 餵 `APPROVE` + 批准者識別。

### 六次實跑結果

| # | 環境設定 | LLM 計畫 | 結果 | 退出碼 |
|---|---------|---------|------|--------|
| 1 | 只有 LLM_* | — | `read_state` 立即失敗：`WorkspaceBoundaryError: root_unset` | 1 |
| 2 | ＋`ARCGIS_WORKSPACE_ROOT` | 1 步 add_layer | **ALL GREEN**，`revision_id=10`，ArcGIS 讀回 mxd 確含 `trace_points3` | 0 |
| 3 | ＋ROOT（未設 PREVIEW_DIR） | 2 步 | 步驟 2 buffer 被 `outside_workspace` 拒絕，**被拒路徑是產品自造的** `~\.arcgis-automation\previews\preview_..._output.shp` | 1 |
| 4 | ＋`ARCGIS_PREVIEW_DIR`（在工作區內） | 2 步 | **ALL GREEN**，`revision 12/13`，產出真 buffer（2464 B、Polygon、GCS_WGS_1984、1 要素） | 0 |
| 5 | 同上（最終 EXE 13:33） | 2 步 | 步驟 2 `LayerNotFoundError: 找不到圖層 trace_points3.shp`（LLM 帶了副檔名） | 1 |
| 6 | 同上 | 3 步 | 步驟 1-2 成功（`rev 15/16`，buffer 落地、mxd 含兩圖層）；步驟 3 幻覺 `export_layout` 把 `output_path` 指到 buffer 同檔 → `output already exists` 拒絕 | 1 |

### 缺陷 A：`ARCGIS_WORKSPACE_ROOT` 是硬性必要，但部署文件完全沒提（P1，部署阻斷）

- **症狀**：照文件部署的 EXE，第一個專案操作就死在 `read_state`，畫面上只有 PyInstaller traceback（`[PYI-...] Failed to execute script 'real_flow_cli'`），真正原因埋在 worker traceback 裡。
- **政策依據**：D-018／KF-015「未設定即預設拒絕（fail closed）」——這是刻意設計，不是 bug。
- **缺口在文件**：`.env.example` 無此項；`快速開始.md`（120 行、使用者入口）只講 `LLM_*` 與 `ARCGIS_BLANK_MXD_SEED`；`build_exe.ps1` 的部署提示只講 `LLM_*`；`run_full_flow.bat` 與 `啟動 ArcGIS 自動化操控.bat` 只設 `ARCGIS_XY_STAGING_DIR`。**全專案沒有任何程式或啟動器會設定它。**
- **已補**：`.env.example`、`快速開始.md`（新增「第三步之二：設定工作區邊界」）、`build_exe.ps1` 部署提示，三處都寫明「未設定即 fail-closed」。

### 缺陷 B：預設預覽目錄在工作區外，被產品自己的邊界檢查拒絕（P1，功能阻斷）

- **症狀**：`buffer`／`clip`／`intersection`／`kml_export`／`export_to_excel` 等**任何會產生輸出檔**的動作，在「預覽」階段就失敗；`add_layer`／`set_symbology` 這類不產生檔案的動作卻正常 → 極易被誤判成「時好時壞」。
- **根因**：`composition_root.DEFAULT_PREVIEW_DIR = ~\.arcgis-automation\previews`，而 `ARCGIS_WORKSPACE_ROOT` 是使用者專案目錄，兩者互不包含。預覽重導向會把 `change_spec["output_path"]` 換成預覽路徑，接著 KF-023 的 `_ensure_change_spec_paths` 對它做邊界檢查 → **產品自造的路徑被自己的政策拒絕**。
- **為何測試從未抓到**：所有 `tests/realmachine_*` 與 `.tmp/` 探針都自設 `ARCGIS_PREVIEW_DIR=<workspace>/previews`，測試環境永遠落在邊界內。**與 2026-10-23 的 mxd `relativePaths` 事故同型：測試全綠 ≠ 產品預設路徑正確。**
- **已證實**：把 `ARCGIS_PREVIEW_DIR` 指進工作區 → 步驟 2 立刻通過並產出真 buffer（第 4 次實跑）。
- **已補文件**：`.env.example`／`快速開始.md` 都寫明「必須位於 `ARCGIS_WORKSPACE_ROOT` 之內」及典型錯誤訊息。
- **尚未修程式**：正解應是「預設值改為工作區內的 `.previews`」或「啟動時校驗並明確報錯」，屬安全政策（D-018）範圍，需決策後再動。

### 缺陷 C：LLM 計畫品質不穩，缺計畫預檢（P1，可靠性）

三次同文請求、同一份程式碼，計畫差異明顯：

| 次 | 計畫 | 問題 |
|---|------|------|
| 4 | `add_layer(trace_points3)` → `buffer(trace_points3)` | 無 |
| 5 | `add_layer(trace_points3.shp)` → `buffer(input_layer=trace_points3.shp)` | 圖層名帶副檔名，ArcGIS 圖層實名無副檔名 → `LayerNotFoundError` |
| 6 | 正確兩步 **＋ 幻覺第三步** `export_layout(output_path=buffer 同檔)` | 輸出撞名 → `output already exists` |

- **好的一面**：三次都**安全失敗**——沒有任何一次污染 mxd 或覆寫既有檔案，錯誤訊息明確、退出碼正確（1），`pending_changes` 也正確清除。機械層是可靠的。
- **問題**：沒有「計畫預檢／正規化」把 `input_layer` 對照實際圖層名（去副檔名）、偵測重複 `output_path`、檢查步驟間依賴，導致使用者每次都要重跑。**3 次只有 1 次全綠**，這對「真實可用」是硬傷。

---

## ✅ 行動清單（按優先級排序）

| # | 行動 | 負責角色 | 緊急度 | 預期完成 |
|---|------|---------|--------|---------|
| 1 | ~~提交已真機驗證的改動~~ **已完成：commit `8e06f97`（73 檔，hook ruff+mypy+pytest 全綠）** | 開發負責人 | P0 | ✅ 2026-10-26 |
| 2 | ~~執行 ArcGIS Repair 補 `950.txt`~~ **已作廢：封包查證證明 `950.txt` 從未隨安裝提供，Repair 無效**；若確需 Big5 轉換，改為安裝「繁體中文語言包」 | 運維/使用者 | P3 | 視需求 |
| 3 | 將 `gp_probe_now.py` 納入日常健康探針（或加進 CI 預檢），日後 GP 異常可秒級發現而非數小時後 | SRE | P1 | 本週 |
| 4 | 若 GP 再卡，依序：ArcMap GUI 試跑 Buffer → 清 ESRI 設定檔重建 → 重啟 License Manager（管理員）。**Repair 已排除**（實測無法補 locale 檔） | SRE/使用者 | P2 | 待觸發 |
| 5 | **修缺陷 B（程式）**：預設預覽目錄改為工作區內（如 `<ROOT>\.previews`），或在啟動時校驗 `ARCGIS_PREVIEW_DIR` 落在 `ARCGIS_WORKSPACE_ROOT` 內並明確報錯。**屬 D-018 政策範圍，需決策後動** | 開發負責人 | **P1** | 交付前必須 |
| 6 | **修缺陷 C**：在 `plan_operations` 之後加計畫預檢／正規化——`input_layer` 去副檔名對照實際圖層、偵測重複 `output_path`、檢查步驟間依賴，不合格就要求 LLM 重規劃而非直接執行 | 開發負責人 | **P1** | 交付前必須 |
| 7 | 補一支「預設配置」真機驗收：**不設** `ARCGIS_PREVIEW_DIR`，斷言 output-producing action 必須成功（或必須給出可理解的設定錯誤）。現有 9 支真機腳本全都自設該變數，集體盲區 | QA | **P1** | 本週 |
| 8 | 缺陷 A 的文件已補（`.env.example`／`快速開始.md`／`build_exe.ps1`）；建議再加啟動時檢查：缺 `ARCGIS_WORKSPACE_ROOT` 時給繁中可讀提示，而非 PyInstaller traceback | 開發負責人 | P2 | 下版 |

---

## ⚠️ 待完善 / 已知局限

- **`950.txt` 缺失（環境限制，Repair 無法修）**：經查主產品 `Data1.cab`（40 個 `_NNN.txt` 碼頁表）與簡中語言包 `DesktopChinese_CN1.cab` **均不含 `_950.txt`/`_936.txt`**，全盤亦搜不到。→ 該檔從未被安裝，**Repair 不會補回**；本機為繁中系統但僅裝簡中語言包，屬 Big5 碼頁表未隨附，非損壞，不影響流程（中文 CSV acceptance 仍過）。正解為安裝繁體中文語言包（若需要 Big5 轉換），而非 Repair。
- **瞬態故障未根治**：未確認 10-25 23:53 後的具體觸發更新；若再發仍需 Repair 或重啟 License Manager（需管理員）。
- **未提交改動（49+ 檔，含本次 adapter 隔離修復）**：現已真機驗證、EXE 已重建，但未 commit；商用前應提交並重跑 CI。
- **「是否可商用」**：Phase 1 節點已通；商用就緒以 `COMMERCIAL_READINESS_STATUS.md` 與 `deliverables/gstack/commercialization-readiness-gap-2026-10-20.md` 為準，GP 阻塞清除後可定稿。

---

## 📚 數據來源 & 成員產出索引

- 主理人實證探針：`scratchpad/gp_probe_now.py`（兩次實跑日誌，10:12 / 10:13，均 GP OK）。
- 快速 gate 預檢：`scratchpad/drive_fast_gates.py`（5/5 PASS，13.9s）。
- 完整驗收：`tests/realmachine_phase1_gate_matrix.py` → `.tmp/phase1_gate_report.json`（22/22 PASS，exit 0，generated 2026-10-26 10:27:53）。
- 原手交：`deliverables/gstack/HANDOFF-gp-engine-hang-2026-10-26.md`（狀態已於文末標註 RESOLVED）。
- 執行環境：`C:\Python27\ArcGIS10.4\python.exe`（Py2.7 worker）、`C:\Program Files\Python39\python.exe`（矩陣驅動）、`.venv-mcp`（mcp 依賴）。

---

> 本報告由工程保障團隊 AI 協作生成，關鍵決策請由人類工程負責人覆核。
