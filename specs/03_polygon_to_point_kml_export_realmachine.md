# 實作 SPEC 03 — `polygon_to_point` / `kml_export` 真機驗證

**建立日期**：2026-09-07
**優先序**：3
**對應已知問題**：交接文件 TODO #2「`polygon_to_point` / `kml_export` 兩個 action 只有 mock 測試覆蓋，沒有真機驗證過（是在拿到 ArcMap 10.3 真機存取權之前的某輪加的）」
**性質**：驗證型 SPEC（主線程式碼已存在，缺真機證據）

---

## 1. 目標

主線 Legacy Adapter 的兩個 action `polygon_to_point` 與 `kml_export`（實作在 `src/arcgis_automation/adapters/arcpy_legacy_geoprocessing.py:77` 與 `:98`）目前**只有 mock 測試**（`tests/test_adapters_polygon_to_point_and_kml.py`）。它們是在拿到 10.3 真機存取權之前加的，底層 arcpy 呼叫（`management.FeatureToPoint`、`conversion.LayerToKML`）從沒在真機上跑過。

本 SPEC 目標：在本機 ArcMap 10.3 上，透過完整的 `ArcMapLegacyBridgeAdapter`（Python 3 → Python 2.7 橋接）跑通這兩個 action 的 `propose_change` → `confirm_commit`，確認底層 arcpy 呼叫、參數傳遞、輸出檔案都正確。

## 2. 現況與缺口

已讀 `arcpy_legacy_geoprocessing.py`，兩個 action 的合約如下：

**`polygon_to_point`**（`_apply_polygon_to_point`）：
- 參數：`input_layer`（圖層名）、`output_path`、`point_location`（預設 `"CENTROID"`，可選 `"INSIDE"`）
- 呼叫：`management.FeatureToPoint(in_fc, output_path, point_location)`；`in_fc` 由 `_find_layer_path` 從圖層名解析成 dataSource
- 產出：新點圖層 `AddLayer` 進 data frame
- ⚠️ `FeatureToPoint` 是 **Advanced（ArcInfo）授權才有**的工具——本機是 `ArcInfo`，OK；但要記錄這個授權相依（換低授權機器會失敗）

**`kml_export`**（`_apply_kml_export`）：
- 參數：`layer`（圖層名）、`output_path`（必須 `.kml`/`.kmz`）
- 呼叫：`conversion.LayerToKML(layer_object, output_path)`——吃 layer 物件本身，不是 dataSource（跟 buffer 那類不同）
- 找不到圖層 → `LayerNotFoundError`

缺口：兩者都沒真機跑過，`FeatureToPoint` 的 CENTROID/INSIDE 差異、`LayerToKML` 對不同幾何型別圖層的行為，都只是 mock 假設。

## 3. 驗證決策（需在實作前確認）

### 3.1 驗證層級：走 bridge adapter，還是直接呼叫函式？
- **方案 A（推薦）**：走完整 `ArcMapLegacyBridgeAdapter`（跟真實入口一致：Python 3 → subprocess → Python 2.7 worker → `ArcMapLegacyAdapter` → geoprocessing 函式）。理由：這才是產品實際跑的路徑，能一併驗證跨行程序列化沒問題（先前踩過中文編碼、錯誤跨行程壓縮的坑）。
- **方案 B**：在 ArcMap python 內直接呼叫 `_apply_polygon_to_point`。只在方案 A 出錯、要縮小問題範圍時才用。

> 傾向方案 A 為主、B 為除錯備援。

### 3.2 測試素材
- `polygon_to_point`：需要一份含**面圖層**的 `.mxd`（沿用主線用過的測試 `.mxd`，確認裡面有 polygon 圖層；沒有就手動加一個）。
- `kml_export`：需要 `.mxd` 裡有可匯出的圖層。**決策點**：CENTROID 與 INSIDE 兩種 `point_location` 都測，還是先測預設 CENTROID？傾向兩種都測（INSIDE 是保證點落在面內的關鍵差異，值得各跑一次看輸出）。

### 3.3 輸出檢查深度
- 最低：輸出檔案存在、`propose_change` 回 `success: True`、`confirm_commit` 有 `revision_id`。
- 建議：再開輸出 `.shp`/`.kml` 確認要素數合理（polygon_to_point 的點數應等於輸入面數；kml 能被 ArcMap/Google Earth 開啟）。**決策點**：要做到哪一層？傾向做到「要素數比對」，KML 開啟檢查可選。

## 4. 影響檔案（預期）

| 檔案 | 變更 |
|---|---|
| （新）驗證腳本 | 透過 bridge adapter 跑兩個 action，放 scratchpad（或併入既有 `realmachine_check_*` 系列） |
| `arcpy_legacy_geoprocessing.py` | 僅在真機發現 bug 時才改 |
| `tests/test_adapters_polygon_to_point_and_kml.py` | 若真機揭露 mock 盲點，補測試 |

> 同 SPEC 02 原則：驗證任務，預設不改產品碼；跑出錯才修 + 補釘住的測試。

## 5. 驗證計畫（本機 ArcMap 10.3）

1. 確認測試 `.mxd` 內有面圖層與可匯出圖層，記下圖層名。
2. `polygon_to_point`（CENTROID）：透過 bridge adapter `propose_change` → `confirm_commit`，確認輸出點 `.shp` 產生、點數 == 輸入面數。
3. `polygon_to_point`（INSIDE）：同上，確認點都落在面內。
4. `kml_export`（.kml）：匯出後確認檔案存在、非空、可開啟。
5. `kml_export`（.kmz）：同上驗證副檔名分流。
6. 反向：對不存在的圖層名跑 `kml_export`，確認得到 `LayerNotFoundError`（正確跨行程序列化回來，不是裸 IndexError）。
7. 每步記錄耗時（注意大 `.mxd` 可能需要調 `ARCGIS_BRIDGE_TIMEOUT_SECONDS`）。

## 6. 驗收標準

- [ ] `polygon_to_point` CENTROID + INSIDE 兩種模式真機跑通，輸出點數正確
- [ ] `kml_export` .kml + .kmz 兩種副檔名真機跑通，輸出可開啟
- [ ] 找不到圖層時 `LayerNotFoundError` 正確跨行程回報
- [ ] `FeatureToPoint` 的 Advanced 授權相依記進 `project_state.md`（換機注意事項）
- [ ] 真機發現的任何 bug 已修 + 配釘住測試
- [ ] `sh verify.sh` 全綠
- [ ] 驗證結果記進 `project_state.md`

## 7. 範圍邊界（不做）

- 不驗證 Pro 版對應路徑（`arcpy_pro_geoprocessing.py`，需 Pro 授權機器）。
- 不擴充新的 point_location 選項或 KML 匯出參數——只驗證既有合約。
