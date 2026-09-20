# 實作 SPEC 14 — SHP→Excel 匯出（Table To Excel）

**建立日期**：2026-09-19
**優先序**：2（中等）
**對應手冊頁碼**：第 41 頁 Step 10 下半部「Table To Excel 把圖層屬性表匯出成 .xlsx」
**性質**：功能新增 SPEC（一個新 action，Legacy 與 Pro 各一份）

---

## 1. 目標

讓 LLM 能把任何矢量圖層的屬性表匯出成 `.xlsx` Excel 檔案，方便使用者在 Excel 中進一步分析或報表製作。目前兩個 Adapter 都沒有這個能力。

## 2. 現況與缺口

### 現有程式碼位置

| 檔案 | 角色 |
|---|---|
| [arcpy_legacy_adapter.py](file:///c:/Users/Tong/Desktop%202/ArcGIS自動化操控/src/arcgis_automation/adapters/arcpy_legacy_adapter.py) | `_SUPPORTED_ACTIONS` 沒有 `export_to_excel` |
| [arcpy_legacy_geoprocessing.py](file:///c:/Users/Tong/Desktop%202/ArcGIS自動化操控/src/arcgis_automation/adapters/arcpy_legacy_geoprocessing.py) | 需新增 `_apply_export_to_excel` |
| [arcpy_pro_adapter.py](file:///c:/Users/Tong/Desktop%202/ArcGIS自動化操控/src/arcgis_automation/adapters/arcpy_pro_adapter.py) | 需加入新 action 分支 |
| [arcpy_pro_geoprocessing.py](file:///c:/Users/Tong/Desktop%202/ArcGIS自動化操控/src/arcgis_automation/adapters/arcpy_pro_geoprocessing.py) | 需新增對應函式 |

### 缺口詳情

1. **`export_to_excel`**：目前沒有 action 能把圖層屬性表寫成 Excel。arcpy 有 `TableToExcel_conversion` 工具，但 Legacy 與 Pro 的呼叫方式略有差異。
2. **Python 2.7 相容**：Legacy 端如果需要用 pandas 輔助（例如處理中文欄名），必須確認 pandas 在 ArcMap 內建 Python 2.7 是否可用。**決策：本 SPEC 優先走 arcpy 原生 `TableToExcel_conversion`，不依賴 pandas**，避免環境相容問題。若 arcpy 工具的輸出格式不夠好（例如不支援 .xlsx），再考慮 fallback 到 pandas。
3. **副檔名校驗**：輸出路徑必須是 `.xlsx`（不是 `.xls`），明確拒絕其他副檔名。

## 3. 設計決策

### 3.1 Action 名稱與參數契約

**`export_to_excel`**：
```python
{
    "action": "export_to_excel",
    "layer": "districts",                          # 現有圖層名稱（在 mxd/aprx 中）
    "output_path": "C:\\output\\districts.xlsx",   # 輸出路徑，必須 .xlsx 副檔名
    # 可選
    "fields": ["NAME", "AREA_SQM"],                # 只匯出指定欄位；None = 全部
    "where_clause": "ZONE = 'RESIDENTIAL'",        # 可選 SQL WHERE 條件
}
```
- `output_path` 副檔名不是 `.xlsx` → 拋 `ValueError`（SEV3），訊息明確指出只接受 `.xlsx`。
- `layer` 不存在 → 拋 `LayerNotFoundError`（SEV3）。
- `output_path` 父目錄不存在 → 自行 `os.makedirs`。
- Legacy 回傳 `{"success": True, "rows_exported": <int>}`。
- Pro 回傳 summary 字串（與 Pro adapter 其他分支一致）。

### 3.2 實作策略：arcpy 原生 vs pandas

**Primary path（arcpy 原生）**：
```python
# Legacy
self._arcpy.TableToExcel_conversion(
    in_table=layer_or_fc,
    out_excel_file=output_path,
    fields=fields,           # 可選
    format="XLSX",           # 明確指定 xlsx 格式（ArcMap 10.2+ 支援）
)
```
- `format="XLSX"` 在 ArcMap 10.2 以上支援。若 `TableToExcel` 不接受 `format` 參數（10.1 以下），改用 `.xlsx` 副檔名即可，arcpy 會自動判斷。
- `in_table` 可以是 layer 物件（Legacy）或 feature class path（Pro）。

**Fallback path（pandas）**：若 `TableToExcel_conversion` 在特定版本不可用或有 bug，可改走：
```python
import pandas as pd
df = pd.DataFrame(arcpy.da.SearchCursor(fc, field_names))
df.to_excel(output_path, index=False)
```
- ⚠️ pandas 在 ArcMap 內建 Python 2.7 可能不可用，fallback 只在 bridge adapter（Python 3 端）可考慮。
- **本 SPEC 先不實作 pandas fallback**；若真機測試發現 arcpy 工具不可用，再補。

### 3.3 Legacy（Python 2/3 相容）實作要點

在 `arcpy_legacy_geoprocessing.py` 新增：
```python
def _apply_export_to_excel(self, df, change_spec):
    layer_name = change_spec["layer"]
    output_path = change_spec["output_path"]
    if not output_path.lower().endswith(".xlsx"):
        raise ValueError(
            "export_to_excel 的 output_path 副檔名必須是 .xlsx：%s" % output_path
        )
    _ensure_output_dir(output_path)
    layers = self._arcpy.mapping.ListLayers(df, layer_name)
    if not layers:
        from arcgis_automation.adapters.arcpy_legacy_adapter import LayerNotFoundError
        raise LayerNotFoundError("找不到圖層：%s" % layer_name)
    layer = layers[0]
    fields = change_spec.get("fields")
    where_clause = change_spec.get("where_clause")
    try:
        args = [layer, output_path]
        kwargs = {}
        if fields is not None:
            kwargs["fields"] = ";".join(fields)
        if where_clause is not None:
            kwargs["where_clause"] = where_clause
        self._arcpy.TableToExcel_conversion(*args, **kwargs)
    except Exception as e:
        from arcgis_automation.errors import GeoprocessingError
        raise GeoprocessingError("export_to_excel 失敗：%s" % e)
    # 計算匯出列數（用 search cursor 數一次）
    fc = layer.dataSource
    count = self._arcpy.GetCount_management(fc).getOutput(0)
    return {"success": True, "rows_exported": int(count)}
```

### 3.4 Pro 端實作要點

Pro 的 `TableToExcel` 工具簽名：
```python
def _export_to_excel(adapter, active_map, change_spec):
    layer_name = change_spec["layer"]
    output_path = change_spec["output_path"]
    if not output_path.lower().endswith(".xlsx"):
        raise ValueError(
            "export_to_excel 的 output_path 副檔名必須是 .xlsx：%s" % output_path
        )
    _require_output_dir(output_path)
    fc = _layer_path(adapter, active_map, layer_name)
    fields = change_spec.get("fields")
    where_clause = change_spec.get("where_clause")
    try:
        adapter._arcpy.TableToExcel_conversion(
            in_table=fc,
            out_excel_file=output_path,
            fields=fields,
            where_clause=where_clause,
        )
    except Exception as e:
        from arcgis_automation.errors import GeoprocessingError
        raise GeoprocessingError("export_to_excel 失敗：%s" % e)
    count = int(adapter._arcpy.GetCount_management(fc).getOutput(0))
    return "exported %d rows from %s to %s" % (count, layer_name, output_path)
```

### 3.5 錯誤處理

| 情境 | 拋出例外 | 嚴重度 |
|---|---|---|
| `output_path` 副檔名不是 `.xlsx` | `ValueError`（SEV3） | SEV3 |
| 圖層名稱不存在 | `LayerNotFoundError`（沿用） | SEV3 |
| arcpy `TableToExcel_conversion` 報錯 | `GeoprocessingError`（SEV2） | SEV2 |
| 輸出目錄不存在 | 自行 `os.makedirs` | — |

## 4. 影響檔案

| 檔案 | 變更類型 |
|---|---|
| [arcpy_legacy_geoprocessing.py](file:///c:/Users/Tong/Desktop%202/ArcGIS自動化操控/src/arcgis_automation/adapters/arcpy_legacy_geoprocessing.py) | 新增 `_apply_export_to_excel`；需檢查行數不超過 300 行 |
| [arcpy_legacy_adapter.py](file:///c:/Users/Tong/Desktop%202/ArcGIS自動化操控/src/arcgis_automation/adapters/arcpy_legacy_adapter.py) | `_SUPPORTED_ACTIONS` 加入 `"export_to_excel"`；import 新函式；分派分支 |
| [arcpy_pro_geoprocessing.py](file:///c:/Users/Tong/Desktop%202/ArcGIS自動化操控/src/arcgis_automation/adapters/arcpy_pro_geoprocessing.py) | 新增 `_export_to_excel`；`PRO_GEOPROCESSING_ACTIONS` 更新 |
| [arcpy_pro_adapter.py](file:///c:/Users/Tong/Desktop%202/ArcGIS自動化操控/src/arcgis_automation/adapters/arcpy_pro_adapter.py) | `apply_geoprocessing` 分派新 action |
| `tests/test_arcpy_legacy_adapter_geoprocessing.py` | 新增 export_to_excel mock 測試 |
| `tests/test_arcpy_pro_adapter.py` 或新檔 | Pro 端 mock 測試 |

## 5. 實作計畫

1. **Legacy `export_to_excel`**：在 `arcpy_legacy_geoprocessing.py` 實作，mock 測試覆蓋正常路徑、副檔名錯誤、圖層不存在三種情境。
2. **Legacy adapter 更新**：`_SUPPORTED_ACTIONS` + import + 分派。
3. **Pro `export_to_excel`**：在 `arcpy_pro_geoprocessing.py` 實作。
4. **Pro adapter 更新**：更新 `PRO_GEOPROCESSING_ACTIONS` 與分派。
5. **測試**：兩邊各加 mock 測試。
6. **真機驗證**：在 ArcMap 10.3 與 Pro 各跑一次，確認輸出的 `.xlsx` 能被 Excel 開啟且內容正確。

## 6. 驗收標準

- [ ] `export_to_excel` 在 Legacy 成功匯出圖層屬性表成 `.xlsx`，輸出可被 Excel 開啟
- [ ] `export_to_excel` 在 Pro 同左驗證
- [ ] `export_to_excel` 的 `output_path` 副檔名不是 `.xlsx` 時拋 `ValueError`（訊息明確）
- [ ] `export_to_excel` 的 `fields` 參數只匯出指定欄位（測試至少一個 subset 情境）
- [ ] `export_to_excel` 的 `where_clause` 參數只匯出符合條件的列（測試至少一個過濾情境）
- [ ] 圖層不存在時拋 `LayerNotFoundError`
- [ ] arcpy 工具報錯時拋 `GeoprocessingError`（SEV2）
- [ ] 所有修改檔案未超過 300 行上限
- [ ] `pytest` 全綠，`ruff` lint 過
- [ ] 真機端到端跑通 propose → confirm 流程

## 7. 範圍邊界（不做）

- 不支援 `.xls`（舊版 Excel 97-2003 格式）輸出——只接受 `.xlsx`。
- 不實作 pandas fallback（若 arcpy 工具不可用，由使用者回報，不主動嘗試）。
- 不支援匯出至 `.csv` 或其他格式（若有需求，另開 SPEC）。
- 不支援匯出 Raster 屬性表（本 action 只針對矢量圖層）。
- 不支援「合併多個圖層一起匯出」——每次只匯出一個圖層。
