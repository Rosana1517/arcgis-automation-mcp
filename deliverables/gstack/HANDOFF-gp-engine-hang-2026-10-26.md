# HANDOFF：真機 GP 引擎無限卡死（2026-10-26）

**狀態**：🔴 BLOCKER — 本機 ArcGIS Desktop 10.4.1 geoprocessing 引擎目前跑不了任何 GP 工具，真機驗證全部受阻。
**性質**：機器／安裝層故障，**與自動化程式碼無關**。
**最後更新**：2026-10-26 ~10:00（台北）

---

## 1. 問題陳述

真機驗收無法進行。任何 geoprocessing 工具執行（連最小的 `CreateFeatureclass_management("in_memory",...)`）都**無限卡死、CPU 持續空轉、從不返回也不報錯**。

- 最後一次成功 GP：**2026-10-25 23:53**（`%APPDATA%\ESRI\Desktop10.4\ArcToolbox\History\H10252026_225356.xml`）。之後全卡。
- 跨重開機存續（2026-10-26 重開機後仍卡）。

## 2. 起因脈絡

- 原始需求：確認全流程「所有節點、任務都通」。
- 先跑 `tests/realmachine_phase1_gate_matrix.py`（22 項全節點矩陣）：**8/22 FAIL**，全是 ArcMap Py2.7 worker 逾時（60s/180s/900s）。
- 隔離逐一重跑：完成項錯誤一致——`worker timeout` / `ArcMap Python 子行程超時（60 秒）` / setup `TimeoutExpired 180s`。xls 的 `confirm_commit status=error` 拆開其實是 60s TimeoutError，**非 commit 邏輯錯**。

## 3. 診斷結果（分步探針）

`scratchpad/gp_probe.py`、`gp_warmup.py`、`gp_stackdump.py` 實測：

| 步驟 | 結果 |
|---|---|
| `import arcpy` | ✅ ~3–7s |
| `arcpy.ProductInfo()` = ArcInfo | ✅ 0s |
| `arcpy.CheckProduct("ArcInfo")` = Available | ✅ 0s |
| `CreateFeatureclass_management("in_memory",...)` | ❌ **>10 分鐘未完成，CPU 空轉** |

卡住行程觀察（PID 快照）：**CPU 持續累加、無子行程、無 TCP 連線、無可見視窗**；Python 看門狗執行緒 35s 無法 dump 堆疊 → 主執行緒卡在**原生 C/COM 呼叫、持著 GIL**。

**結論**：卡點在 arcpy 底層 ArcObjects/COM 的 GP 執行，CPU-bound 空轉。授權「資訊查詢」(ProductInfo/CheckProduct) 正常**不代表** GP 工具授權 checkout 可用。

## 4. 已排除（皆實證無效）

- ❌ 殘留 `arcmap_mcp_server/server.py` 行程競爭 → 清掉 5 對殘留、只留當前 session，**無改善**。
- ❌ 殭屍 arcpy worker / Arc 執行期行程 → 查無。
- ❌ FlexNet / ArcGIS License Manager 服務 → 重開機已等效重置，**無改善**（手動重啟服務受阻於無管理員權限）。
- ❌ 重開機 → **無改善**。
- ❌ Temp 磁碟 / 防毒掃描 → `in_memory` 不碰磁碟也卡，排除。
- ❌ 網路/授權等待 → 卡住行程無任何 TCP 連線。
- ❌ 模態對話框 → 無可見視窗。
- ❌ 慢速快取重建 → 給 10 分鐘仍不完成。
- ❌ Bash 沙箱 → `dangerouslyDisableSandbox` 重跑仍卡。
- ❌ 程式碼回歸 → worker 全卡在 GP 執行前，產品邏輯根本沒跑到。

## 5. 待處理 / 待查（TODO）

優先序：

1. **[待使用者] ArcMap GUI 跑 ArcToolbox 工具（Buffer / Create Feature Class）** — 最快分流：
   - GUI 也卡 → 整個 Desktop GP 引擎壞 → 走第 2 項。
   - GUI 正常 → 只有 arcpy/Python 綁定壞 → 查 Python 端（`C:\Python27\ArcGIS10.4`、PATH、Numpy/相依）。
   - GUI 跳錯 → 記錯誤原文。
2. **[待使用者] 修復 ArcGIS Desktop 10.4.1**（控制台→程式集→變更→Repair，約 15–30 分）— 最可能的修法。
3. **[待查] 2026-10-25 23:53 之後是否有 Windows / .NET / 防毒更新**；若有，加 `C:\Program Files (x86)\ArcGIS` 與 `C:\Python27\ArcGIS10.4` 到防毒即時掃描排除，必要時回退更新。
4. **[待查] 選用**：重生 ESRI 使用者設定檔（更名 `%APPDATA%\ESRI\Desktop10.4`、`%LOCALAPPDATA%\ESRI\Desktop10.4` 讓其重建）。

## 6. 恢復後要做（原始目標，仍未完成）

GP 恢復（`gp_probe.py` 的 in_memory CreateFC 秒過）後：

1. 跑完整 `python tests/realmachine_phase1_gate_matrix.py`（22 項，fail-closed，全 PASS 才 exit 0）。
   - ⚠️ 用 `echo $?` 直接看矩陣回傳碼；勿在指令尾端接 `echo` 等命令，會把真實 exit code 蓋成 0（本次踩過）。
2. **驗證未提交改動的真機正確性**（這些目前 UNVERIFIED，worker 全卡在執行前）：
   - `src/arcgis_automation/adapters/arcpy_legacy_data_sources.py`（+99）
   - `src/arcgis_automation/adapters/arcpy_legacy_editing.py`（重寫 ~89）
   - `src/arcgis_automation/buffer_orchestrator.py`（+26）
   - `arcmap_mcp_server/script_confirm_commit.py`（+7）
   - 註：10-16 之後**無 commit 動過**這些檔；10-23 文件宣稱的「真機 ALL GREEN」**從未提交**，且無法在現況機器重現。
3. 回答原問題「全流程所有節點是否都通」＋「是否可商用」。

## 7. 誠實結論

- 現況**無法宣稱**全節點通過，也無法反證——GP 根本跑不起來。
- 這是機器故障，非程式碼問題。
- 相關記憶：`memory/realmachine-worker-timeout-root-cause.md`。
- 診斷用腳本：`scratchpad/gp_probe.py`、`gp_warmup.py`、`gp_stackdump.py`、`isolate_rerun.py`。

---

## ✅ RESOLVED（2026-10-26 10:27 更新；13:25 獨立複驗通過）

> 本 BLOCKER 經實證**已自動解除**，非人工修復。以下為結案事實：

1. **GP 引擎已恢復**：10:12 起兩次獨立探針（`scratchpad/gp_probe_now.py`，本目錄原引用腳本不存在、已重建）均 9.5s / 12.4s 完整跑通，`CreateFeatureclass` 8s 完成。**13:15 複驗再跑一次：19.2s、exit 0、`GP ENGINE RESPONSIVE`**。根因＝機器／安裝層瞬態故障（自愈型），與程式碼無關。
2. **全流程驗收結案**：完整 `tests/realmachine_phase1_gate_matrix.py` 實跑 **22/22 PASS（fail-closed，exit 0，11m29s）**——5 快速 gate + 10 真機 GP acceptance + 7 組 pytest 全綠。原問題「全流程所有節點是否都通」＝**是**。延伸：另跑 9 個未納入矩陣的真機腳本（8 過、1 個 kml_export 隔離缺口已修復並復驗 5/5）；完整 pytest **1040 passed / 0 failed**；EXE 已重建、dist_exe_smoke 轉綠。
3. **殘留風險**：ArcGIS locale 目錄缺 `950.txt`（Big5 碼頁轉換表）。~~建議執行 ArcGIS Repair 補全~~ → **已作廢：Repair 無效**（見下方複驗第 ③ 點）。
4. **待辦**：49 個未提交改動現已真機驗證，待開發負責人 commit；若 GP 再卡依序試 ArcMap GUI → 清 ESRI 設定檔 → Repair → 重啟 License Manager（管理員）。
5. 結案報告：`deliverables/engineering-assurance/incident-gp-engine-hang-2026-10-26.md`

### 🔁 13:25 獨立複驗（不引用上述結論，全部重新實跑）

| 宣稱 | 複驗結果 |
|------|---------|
| GP 引擎恢復 | ✅ exit 0，`GP OK in 11.7s`，TOTAL 19.2s |
| Gate 矩陣 22/22 | ✅ **22 items, 0 FAIL, exit 0**（19m57s，12:16–12:36） |
| 9 支額外真機腳本 | ✅ **9/9 PASS**（20m14s；差集 11 檔中 2 檔為函式庫模組，故為 9 支） |
| kml_export 缺口已修 | ✅ 基準 5/5；**變異測試**：條件改回雙旗標 → case4 FAIL、317 bytes 寫入正式路徑；還原後 5/5 |
| 修復在提交內 | ✅ `git show 8e06f97:src/.../arcpy_legacy_adapter.py` 含派生隔離邏輯 |
| pytest 全綠 | ✅ **1039 passed / 4 skipped / 0 failed, exit 0** |
| EXE 已重建 | ✅ 12:47 重建，比 28 個根目錄 `.py` 與全部 `src/**/*.py` 都新 |
| 300 行紅線 | ✅ 產品/測試碼無超標（adapter 292 行；超標者僅在 `.tmp/`，D-016 排除） |
| LLM 節點（原 NOT_RUN） | ✅ **已恢復**：`.env` 指 `agnes-2.5-flash`，實呼回傳合法 2 步計畫並解析成功 |

**三處與先前說法不一致（已更正）**

- ③ **`950.txt` 的判定要升級**：不是單一檔案遺失——`locale\codepage` 僅 47 檔，**932/936/949/950 四種 CJK 碼頁全缺**，即東亞語言包從未安裝。Repair 用同一媒體重跑必然無效；正解是安裝繁體中文語言包。
- ② **pytest 數是 1039 passed / 4 skipped**（非 1040/3）。總數同為 1043；差 1 是 `test_gui_widgets_taskcard.py` 的 KF-009 Tk 瞬態條件式 skip。
- ① **EXE 新舊度護欄會被「檔案被 touch」誤觸發**：複驗時 `git checkout` 還原 adapter（內容與 HEAD 位元組相同）刷新了 mtime，護欄即判 dist 落後並讓 pytest 紅 2 項。處置必須是**重建 EXE**，不可 `touch` 改 EXE 時間戳繞過。
