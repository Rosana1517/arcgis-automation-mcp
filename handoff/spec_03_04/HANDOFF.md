# 交接：SPEC 03 / SPEC 04 真機驗證續作

**交接日期**：2026-09-08  
**這份文件寫給**：接手的另一個 LLM Agent / session  
**目前狀態**：SPEC 03 全通；SPEC 04 的 CSV 路徑已通；Excel 分頁路徑已修到 `propose_change` 成功，但 `confirm_commit` 仍在 Step 2 失敗。

---

## 0. 一句話狀態

現在不是「整體 GP 引擎卡死、什麼都不能測」的階段了。這輪已經把 `add_xy_table`
針對 Excel 分頁路徑（`file.xlsx\Sheet1$`）的三個真問題修掉兩個半：

1. `JobsStore` 的 JSON round-trip 會吞掉預處理後的 `data_path`
2. 轉出 CSV 用 `utf-8-sig` 造成 BOM，ArcPy/ACE-ODBC 讀第一欄欄名出錯
3. 固定 temp 目錄殘留的 `_xy_converted/` 與 `schema.ini` 會污染 CSV 解析

修完後的最新真機結果：

- SPEC 03：`polygon_to_point` / `kml_export` 已通
- SPEC 04 Step 1：CSV WGS84 已通
- SPEC 04 Step 2：Excel `Sheet1$`
  - `propose_change`：已通
  - `confirm_commit`：仍失敗，`ERROR 000212: Cannot create XY event source`
- SPEC 04 Step 3：尚未驗到，因為 Step 2 先卡住

所以接手 agent 的工作不是重做全部，而是**集中追 `confirm_commit` 為什麼會在同一份
change_spec 下失敗，而 `propose_change` 卻成功**。

## 1. 這輪已改過的檔案

### `src/arcgis_automation/mcp_tools.py`

已加：

- `propose_change()` 內先呼叫 `adapter.preprocess_change_spec(change_spec)`
- 預處理後的 `change_spec` 同時用於：
  - `adapter.propose_change(...)`
  - `store.set_pending_change(...)`

目的：避免 `JobsStore.set_pending_change()` 的 `json.dumps()` / `json.loads()`
把 bridge adapter 對 `change_spec["data_path"]` 的 mutation 吞掉。

### `src/arcgis_automation/adapters/arcpy_legacy_adapter.py`

已加：

- no-op `preprocess_change_spec()`，預設直接回傳原 spec

目的：讓 `MCPTools` 可以對所有 adapter 一視同仁呼叫，不必特判 bridge adapter。

### `src/arcgis_automation/adapters/arcpy_legacy_bridge_adapter.py`

已改三件關鍵事：

1. `preprocess_change_spec()` 公開暴露 `_preprocess_excel_to_csv()`
2. CSV 輸出編碼從 `utf-8-sig` 改成 `utf-8`
3. temp 目錄從固定路徑改成 `tempfile.mkdtemp(prefix="arcgis_xypoint_")`

現在流程是：

- `add_xy_table` + Excel `data_path`
- Python 3 端先用 `openpyxl` 讀 workbook / 指定 sheet
- 轉成隔離 temp 目錄下的 CSV
- 把 `change_spec["data_path"]` 改成該 CSV 路徑
- 再送進 Python 2.7 worker 跑 ArcPy

## 2. 已知最新驗證結果

以 `handoff/spec_03_04/verify_spec03_04_realmachine.py` 為主測腳本。

### 已通

- SPEC 03 全部
- SPEC 04 Step 1：`points_wgs84.csv`
- SPEC 04 Step 2：`xy_table.xlsx\Sheet1$` 的 `propose_change`

### 仍失敗

SPEC 04 Step 2：

```text
tools.confirm_commit(job_id_spec04, r["change_token"])
-> BridgeError
-> ExecuteError: ERROR 000212: Cannot create XY event source
```

失敗點在 `mcp_tools.confirm_commit()` 內：

- 從 `pending_changes` 取回 `pending["change_spec"]`
- 再呼叫 `adapter.confirm_commit(job["project_path"], pending["change_spec"])`

換句話說，**不是 `propose_change` 內部 arcpy 呼叫本身不能跑**，而是：

- 同一份邏輯在 `propose_change` 成功
- 但從 store 取回後進 `confirm_commit` 失敗

## 3. 已做過的診斷，避免重複踩坑

### 已鎖定並修掉的根因

#### A. BOM 問題

以前 CSV 用 `utf-8-sig` 輸出，第一欄欄名會被 ArcPy 讀成帶 BOM 的字串，
導致 `x_field` / `y_field` 對不上，觸發 `ERROR 000212`。

這個已修掉。

#### B. 固定 temp 目錄污染

以前 temp 路徑固定在類似：

`%TEMP%\arcgis_xypoint\xy_table.csv`

那個目錄曾殘留：

- `_xy_converted/`
- `schema.ini`

這些 ArcGIS / ACE-ODBC 相關殘留會干擾 CSV 解析。改成每次獨立 `mkdtemp()` 後，
`propose_change` 已經能通，表示這個方向是對的。

#### C. 不是 mxd 一開始就壞

目前同一支驗證腳本裡：

- SPEC 03 能通
- SPEC 04 Step 1 CSV 能通
- SPEC 04 Step 2 propose 能通

代表不是「GP 引擎整體壞掉」或「這份 fixture mxd 根本不能跑」。

### 已做過的重要對照實驗

這些結論已經拿到，不要重做一輪：

- Test A：temp CSV isolated path 仍 fail，表示不是只有 mxd 狀態
- Test B：fixtures 目錄中的 CSV 可通
- Test C：同一份 mxd 先跑 fixtures CSV，再跑 temp CSV，後者 fail
- Test D：把 temp CSV 複製到 fixtures 目錄就通，表示**路徑位置有影響**
- Test F：temp 路徑再加深一層可通，表示**不是 temp 本身，而是某些目錄狀態污染**

這也是為什麼最後採用 `mkdtemp()` 隔離目錄。

## 4. 接手後的最短路線

### Step 1：直接重跑現成腳本，確認現況沒有漂移

```bash
cd "C:\Users\Tong\Desktop\Project 2\ArcGIS自動化操控"
python handoff/spec_03_04/verify_spec03_04_realmachine.py
```

預期：

- SPEC 03 全綠
- SPEC 04 CSV 全綠
- 卡在 Step 2 `confirm_commit`

如果現在連 Step 1 CSV 都掛了，先不要猜新原因，先檢查：

- `%TEMP%` 是否又出現舊的 `arcgis_xypoint` 污染目錄
- `make_fixtures.py` 是否被改過
- `arcpy_legacy_bridge_adapter.py` 是否被回退

### Step 2：優先查 `confirm_commit` 拿到的 `pending["change_spec"]` 到底是什麼

最重要的不是再猜 ArcPy，而是先確認資料面：

1. `pending["change_spec"]["data_path"]` 是不是 isolate temp CSV 路徑
2. 該路徑在 `confirm_commit` 當下是否真的存在
3. 路徑內容是否仍是無 BOM 的 CSV
4. `x_field` / `y_field` / `layer` 是否與 propose 時完全一致

建議做法：

- 寫一支很小的臨時診斷腳本，直接：
  - `r = tools.propose_change(...)`
  - `pending = store.get_pending_change(job_id)`
  - `print(pending["change_spec"])`
  - `os.path.exists(pending["change_spec"]["data_path"])`
  - 再 `tools.confirm_commit(...)`

不要先改 production code 加 debug print，先用外部 script 看清楚。

### Step 3：如果 pending 資料正確，下一個假設是 commit 時的專案狀態差異

要驗的不是「路徑對不對」而已，而是：

- `propose_change` 是否把某種中間狀態留在 preview mxd / worker 流程裡，讓它可通
- `confirm_commit` 對真 project_path 重跑時，遇到 layer name / output path / 既有圖層狀態衝突

建議兩個對照：

1. **全新獨立 mxd 只跑 Step 2**
   - 不先跑 SPEC 03
   - 不先跑 SPEC 04 Step 1
   - 直接建立 job，跑 Excel `Sheet1$`

2. **同一份 preprocessed CSV，直接對 adapter 呼叫**
   - 繞過 `MCPTools`
   - 用同一份 `change_spec` 分別呼叫：
     - `adapter.propose_change(...)`
     - `adapter.confirm_commit(...)`

如果這樣仍是 propose 通、commit 掛，就幾乎可把問題收斂到：

- `confirm_commit` 路徑本身
- 或 `ArcMapLegacyAdapter.confirm_commit` 最終落盤流程

## 5. 目前最值得懷疑的點

以下是假說，**都還沒證實**，請逐一驗掉，不要直接改碼：

1. `pending["change_spec"]` 雖然有 temp CSV 路徑，但 commit 時檔案已不存在或被其他測試清掉
2. `confirm_commit` 走的是真 project mxd，跟 `propose_change` 的 preview copy 狀態不同
3. `sheet1_points` 已在 mxd 中存在，同名圖層 / 同名輸出造成 ArcPy 行為差異
4. `add_xy_table` 的輸出目錄 `_xy_converted/` 在 commit 時與前一步殘留互相干擾
5. `JobsStore` 存回來的 `change_spec` 沒壞，但某些字串型別在 Python 3 → Python 2.7 邊界重新解讀時不同

## 6. 驗證完成標準

接手 agent 完成這輪工作的標準是：

1. 找到並修掉 SPEC 04 Step 2 `confirm_commit` 失敗根因
2. 重跑 `verify_spec03_04_realmachine.py`
3. 看到至少以下結果：
   - SPEC 03 全通
   - SPEC 04 Step 1 CSV 全通
   - SPEC 04 Step 2 Excel `Sheet1$` 全通
   - SPEC 04 Step 3 Excel `座標資料$` 全通
4. 跑 `sh verify.sh`
5. 更新 `project_state.md`
6. 視有無程式碼變更決定是否 commit

## 7. 完成後要更新什麼

### 必做

1. 更新 `project_state.md`
2. 如果改到 `src/`，補對應 pytest
3. 跑 `sh verify.sh`

### 建議寫進 `project_state.md` 的內容

- Step 2 根因是什麼
- 為什麼會出現「propose 成功 / commit 失敗」
- 最終修法是什麼
- Excel 分頁語法 `file.xlsx\Sheet1$` / `file.xlsx\座標資料$` 在真機上是否都可用

## 8. 檔案清單

| 檔案 | 用途 |
|---|---|
| `handoff/spec_03_04/HANDOFF.md` | 這份交接文件 |
| `handoff/spec_03_04/verify_spec03_04_realmachine.py` | 主驗證腳本 |
| `handoff/spec_03_04/make_fixtures.py` | 產生 CSV / xlsx fixture |
| `src/arcgis_automation/mcp_tools.py` | `propose_change` 預處理入口 |
| `src/arcgis_automation/adapters/arcpy_legacy_adapter.py` | `preprocess_change_spec()` no-op 基底 |
| `src/arcgis_automation/adapters/arcpy_legacy_bridge_adapter.py` | Excel -> CSV 預處理主邏輯 |
