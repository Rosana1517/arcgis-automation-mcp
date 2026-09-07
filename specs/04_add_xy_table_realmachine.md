# 實作 SPEC 04 — `add_xy_table`（Excel/CSV 座標表格）真機驗證

**建立日期**：2026-09-07
**優先序**：4
**對應已知問題**：`project_state.md` 2026-08-29 條目「⚠️ 尚未真機驗證：`XYTableToPoint` 這個工具本身、Excel 分頁限定路徑（`file.xlsx\Sheet1$`）語法在真機上能不能吃，都還沒有真機測過」
**性質**：驗證型 SPEC（主線程式碼已存在，缺真機證據）

---

## 1. 目標

`add_xy_table` action（實作在 `src/arcgis_automation/adapters/arcpy_legacy_data_sources.py:115`）把帶 X/Y 欄位的 Excel/CSV 座標表格轉成點圖層。目前**只有 mock 測試 + LLM 規劃驗證**，底層 `arcpy.management.XYTableToPoint` 從沒在真機上跑過，Excel 分頁限定路徑語法也沒真機測過。

本 SPEC 目標：在本機 ArcMap 10.3 上，透過完整 bridge adapter 跑通 `add_xy_table`，先驗證 CSV（單純、無分頁問題）、再驗證 Excel（含 `file.xlsx\Sheet1$` 分頁路徑），確認 `XYTableToPoint` 呼叫、座標系統套用、輸出點位正確。

## 2. 現況與缺口

已讀 `arcpy_legacy_data_sources.py`，`add_xy_table` 合約：
- 參數：`layer`、`data_path`（.xlsx/.xls/.csv）、`x_field`、`y_field`、`spatial_reference`（**必填**，WKID 整數，無預設值 → `SpatialReferenceRequiredError`）
- Excel 分頁路徑處理：`xy_table_workbook_path()` 切掉 `\Sheet1$` 只驗證活頁簿存在（`os.path.exists` 對整串 `file.xlsx\Sheet1$` 永遠 False，已有防護）
- 呼叫：`SpatialReference(wkid)` → `management.XYTableToPoint(data_path, out_fc, x_field, y_field, None, sr)`
- 輸出：獨立 `.shp` 存到來源旁 `_xy_converted/` 子目錄，`AddLayer` 進 df

缺口：
- `XYTableToPoint` 本身沒真機跑過（這工具 10.1+ 就有，但真機行為未證）
- **Excel 分頁路徑 `file.xlsx\Sheet1$` 傳給 `XYTableToPoint` 的 `in_table` 在真機吃不吃**，是這次最大的問號
- CSV 的欄位名解析（有無標頭、欄位型別推斷）真機行為未證

## 3. 驗證決策（需在實作前確認）

### 3.1 素材準備（誰提供、什麼內容）
- **CSV**：可自製一份小的（3–5 筆已知經緯度點，例如台灣幾個地標的 TWD97 或 WGS84 座標），欄位名明確（如 `lon,lat` 或 `X,Y`）。**決策點**：座標系統用 WGS84（4326）還是 TWD97 TM2（3826）？傾向自製一份 4326 的（經緯度最直覺、好核對點位）＋一份 3826 的（貼近使用者真實情境）。
- **Excel**：需要一份 `.xlsx`，至少一個分頁有座標欄。**決策點**：Excel 素材由使用者提供真實檔案，還是自製?自製較快可控；若要驗證使用者真實資料格式（多分頁、中文欄名）則需使用者提供。傾向先自製驗證機制通不通，再用使用者真實檔驗證邊界。

### 3.2 驗證層級
- 走完整 `ArcMapLegacyBridgeAdapter`（同 SPEC 03 方案 A）。CSV 先、Excel 後——CSV 通了才有意義去查 Excel 分頁路徑這個更刁鑽的問題。

### 3.3 輸出正確性檢查
- 最低：輸出 `.shp` 存在、點數 == 表格列數、`propose_change`/`confirm_commit` 成功。
- 建議：抽查點座標值是否落在合理範圍（用已知座標的自製素材，可精確核對點位沒有偏移——這正是 `SpatialReferenceRequiredError` 存在的理由：座標系統錯了點位會偏但不報錯）。**決策點**：要不要做到座標值核對？強烈傾向要（這是這個 action 最容易「假成功」的地方）。

### 3.4 必填座標系統的真機反向驗證
- mock 已驗證「沒給 spatial_reference → `SpatialReferenceRequiredError`」。真機補驗一次：確認這個檢查在 arcpy 呼叫**之前**就擋下（不會先跑了 XYTableToPoint 才失敗）。

## 4. 影響檔案（預期）

| 檔案 | 變更 |
|---|---|
| （新）驗證腳本 + 測試素材 | 透過 bridge adapter 跑 CSV/Excel，放 scratchpad；素材（自製 CSV/xlsx）不進版控 |
| `arcpy_legacy_data_sources.py` | 僅在真機發現 bug 時才改（Excel 分頁路徑最可能出問題） |
| `tests/test_*add_xy_table*` | 若真機揭露盲點補測試 |

## 5. 驗證計畫（本機 ArcMap 10.3）

1. 自製 CSV（已知座標、明確欄名），走 bridge adapter `add_xy_table` propose → confirm，確認：輸出 `.shp` 存在、點數正確、抽查座標值正確落點。
2. 自製 `.xlsx`（單分頁），用 `data_path = file.xlsx\Sheet1$` 語法，確認 `xy_table_workbook_path` 切分頁 + `XYTableToPoint` 真的吃這個路徑、輸出正確。
3. Excel 多分頁：指定非第一個分頁，確認分頁選擇真的生效（輸出的是該分頁的資料）。
4. 反向：不給 `spatial_reference` → 確認 `SpatialReferenceRequiredError` 在 arcpy 呼叫前就擋（真機補驗）。
5. 反向：不支援副檔名（如 `.txt`）→ 確認被拒。
6. 若有使用者真實 Excel（多分頁、中文欄名/分頁名），跑一次驗證中文與真實格式邊界。

## 6. 驗收標準

- [ ] CSV 真機跑通，輸出點數正確 + 座標值抽查正確落點
- [ ] Excel `file.xlsx\Sheet1$` 分頁路徑真機跑通（本 SPEC 最關鍵問號）
- [ ] Excel 多分頁選擇正確生效
- [ ] 缺 `spatial_reference` 在 arcpy 呼叫前被擋（真機補驗）
- [ ] 真機發現的任何 bug 已修 + 配釘住測試（特別留意 Excel 分頁路徑）
- [ ] `sh verify.sh` 全綠
- [ ] 驗證結果 + `XYTableToPoint` 真機行為記進 `project_state.md`

## 7. 範圍邊界（不做）

- 不驗證 Pro 版 `add_xy_table`（若有；需 Pro 機器）。
- 不做座標系統自動推斷——維持「必填、不猜」的既有設計決策。
- 不擴充 Z 值/3D 點、不處理 `XYTableToPoint` 的其他選用參數。
