# 實作 SPEC 02 — `arcmap_mcp_server` 真機 arcpy 驗證

**建立日期**：2026-09-07
**優先序**：2
**對應已知問題**：交接文件 TODO #3「`arcmap_mcp_server` 的實際 arcpy 呼叫從未在真機上執行過——只驗證到『產生的腳本字串能不能編譯』」
**性質**：驗證型 SPEC（程式碼已存在，缺真機證據；驗證中若發現 bug 則一併修）

---

## 1. 目標

`arcmap_mcp_server` 是一支獨立的 MCP server（給 AI agent／Claude Desktop 用），跟主線 `arcpy_legacy_adapter.py` 是**平行、不共用程式碼**的實作。它透過 `runner.run_in_arcmap()`（`arcmap_mcp_server/runner.py:121`）把 arcpy 腳本丟進 ArcMap 自帶 Python 子行程執行。

目前這條路徑**只驗證到「script_actions.py 產生的腳本字串能被 `compile()` 通過」**（`247259e` 修的就是產生器的 `%`-formatting bug），**從沒真的透過 server 把腳本送進 ArcMap、打到真 arcpy 執行過**。主線驗證過不代表這裡也驗證過（兩者不共用程式碼）。

本 SPEC 目標：在本機 ArcMap 10.3 上，實際透過 `run_in_arcmap()` 執行至少 buffer／clip／intersection 三個 geoprocessing action 與三個版面元素 action，確認它們真的打到 arcpy 且行為正確，或抓出真機才會現形的 bug。

## 2. 現況與缺口

- **runner 機制**（已讀 `runner.py`）：把 `code` 寫進 `payload.json` → 寫 `runner.py` 包裝腳本 → `subprocess.run([python_exe, runner.py, payload.json, result.json], timeout=60)` → 子行程 `import arcpy` + `exec(code)` → 結果寫 `result.json`。有逾時保底、有 `_build_hint` 對 schema lock／license／arcpy 缺失給提示。
- **action 產生器**（已讀 `script_actions.py`）：`buffer`／`clip`／`intersection`（`analysis.Buffer`/`analysis.Clip`/`analysis.Intersect`）、`set_legend`／`set_north_arrow`／`set_scale_bar`（`ListLayoutElements`）。這些跟主線 `arcpy_legacy_geoprocessing.py` 邏輯相似但**各自獨立維護**。
- **未知數**：`scripts.py`（propose_change／confirm_commit 兩個腳本模板）如何把 action 區塊拼進去、`server.py` 暴露哪些 MCP tool、`python_exe` 偵測是否能在本機找到 `C:\Python27\ArcGIS10.3\python.exe`——**實作前需補讀 `scripts.py` / `server.py` / `server_doctor.py`**（本 SPEC 尚未涵蓋，列為前置工作）。
- 已知一致性風險：版面元素 action 在主線（`arcpy_legacy_geoprocessing.py`）2026-09-03 真機重寫過（`ListLayouts`/`AddElement` 不存在），`script_actions.py` 的同段註解說也一起修了，但**這是靠人工比對兩份程式碼、沒有真機跑過 server 這條**。

## 3. 驗證決策（需在實作前確認）

### 3.1 驗證入口：走完整 MCP server，還是只走 `run_in_arcmap`？
- **方案 A（推薦，先做）**：寫一支獨立驗證腳本，直接呼叫 `runner.run_in_arcmap(code, python_exe=...)`，`code` 用 `script_actions` 產生器產出，跳過 MCP stdio 協定層。理由：先確認「腳本真的能打到 arcpy 並正確執行」這個核心問號，MCP 協定層（server.py 的 stdio 收發）是另一個獨立問題，不要混在一起查。
- **方案 B（後做，可選）**：起真正的 MCP server，用一個 MCP client（或 `server_doctor.py`）走完整 stdio 一趟。留待方案 A 綠了之後再決定要不要做——這模組不在 PRD 六個 child issue 主線內，優先序本就不高。

> 決策傾向：本輪只做方案 A。方案 B 視使用者是否真的要把這個 MCP server 當對外產物再排。

### 3.2 測試素材與 workspace
- geoprocessing 需要真實輸入圖層：沿用主線真機驗證用過的測試 `.mxd`（含圖層）＋一份 in_memory 或臨時 gdb 當輸出 workspace。**決策點**：輸出寫到臨時資料夾的 `.shp` 還是 `in_memory\...`？傾向臨時資料夾 `.shp`（跟主線一致、可肉眼檢查輸出）。
- 版面元素 action 需要 `.mxd` 版面裡**已經存在**的 legend／north_arrow／scale_bar（ArcMap 無法用 arcpy 新增）。**決策點**：用哪份 `.mxd`？需要一份版面裡已放好這三種元素的檔案，可能要手動在 ArcMap 裡擺一份 fixture。

### 3.3 驗證通過後要不要沉澱成可攜診斷腳本？
比照 `raw_dataset_diagnostic.py` 的前例（獨立、不透過套件、每步子行程隔離、逾時可中止）。**決策點**：若之後要在別台機器重驗，值得把驗證腳本做成同類可攜工具；若只是一次性確認，放 scratchpad 即可。傾向做成可攜（跟專案既有紀律一致）。

## 4. 影響檔案（預期）

| 檔案 | 變更 |
|---|---|
| （新）驗證腳本 | 呼叫 `run_in_arcmap` 跑各 action，印結構化結果；放 scratchpad 或做成可攜工具（見 §3.3） |
| `arcmap_mcp_server/script_actions.py` | 僅在真機發現 bug 時才改 |
| `arcmap_mcp_server/scripts.py` / `runner.py` | 僅在真機發現 bug 時才改 |
| `arcmap_mcp_server/tests/` | 若真機驗證揭露 mock 測試的盲點，補對應測試 |

> 原則：這是**驗證**任務，預設不改產品程式碼；只有真機跑出錯才修，且修完要回頭補一個能釘住該 bug 的測試。

## 5. 驗證計畫（本機 ArcMap 10.3）

前置：補讀 `scripts.py`／`server.py`／`server_doctor.py`，確認 `python_exe` 偵測能定位到 `C:\Python27\ArcGIS10.3\python.exe`。

逐 action 驗證（每個都經 `run_in_arcmap` 真打 arcpy）：
1. `buffer`：對測試圖層跑 `analysis.Buffer`，確認輸出 `.shp` 真的產生、要素數 > 0。
2. `clip`：兩圖層裁切，確認輸出範圍正確、要素數合理。
3. `intersection`：兩圖層交集，確認輸出產生。
4. `set_legend` / `set_north_arrow` / `set_scale_bar`：對版面已含對應元素的 `.mxd`，確認屬性真的被改（位置/尺寸/title），且找不到元素時回報 `*_not_found_in_layout`（跟主線行為一致）。

每步記錄：`status`、`exit_code`、`stderr`、`data`、耗時。逾時／錯誤要能區分是「機器元件問題」還是「我方腳本問題」（沿用 `_build_hint` 的分類）。

## 6. 驗收標準

- [ ] 前置：`scripts.py`/`server.py`/`server_doctor.py` 已讀懂並確認 python_exe 偵測可用
- [ ] buffer／clip／intersection 三個 geoprocessing action 在本機 10.3 真機跑通，輸出可驗證
- [ ] 三個版面元素 action 在含 fixture 版面的 `.mxd` 上真機跑通（含「找不到元素」的回報路徑）
- [ ] 真機發現的任何 bug 都已修，且各配一個釘住的測試
- [ ] `python -m pytest -q` 全綠（含 `arcmap_mcp_server/tests/`）
- [ ] 驗證結果（含耗時、每步輸出）記進 `project_state.md`

## 7. 範圍邊界（不做）

- 本輪不驗證 MCP stdio 協定層完整往返（方案 B，除非使用者要求）。
- 不重構 `arcmap_mcp_server` 與主線 `arcpy_legacy_geoprocessing.py` 的重複邏輯（那是另一個「架構債收斂」任務，見交接文件建議的 improve-codebase-architecture）。
- 不在沒有 Pro 的情況下驗證任何 Pro 相關路徑。
