# 實作 SPEC 13 — Step 6 屬性編輯（新增欄位與計算幾何）

**建立日期**：2026-09-19
**優先序**：1（最高）
**對應手冊頁碼**：第 33–34 頁「Add Field + Calculate Geometry（面積、長度、X/Y 座標）」
**性質**：功能新增 SPEC（兩個新 action，Legacy 與 Pro 各一份；Legacy 必須 Python 2/3 相容）

---

## 1. 目標

讓 LLM 能在既有圖層上增加新欄位（如面積、長度、中心點座標），並用 arcpy 的計算語法填入幾何衍生值。這是 GIS 分析前處理的常見需求，目前兩個 Adapter 都沒有這個能力。

## 2. 現況與缺口

### 現有程式碼位置

| 檔案 | 角色 |
|---|---|
| [arcpy_legacy_adapter.py](file:///c:/Users/Tong/Desktop%202/ArcGIS自動化操控/src/arcgis_automation/adapters/arcpy_legacy_adapter.py) | Legacy 入口，`_SUPPORTED_ACTIONS` 目前沒有 `add_field` / `calculate_field` |
| [arcpy_legacy_geoprocessing.py](file:///c:/Users/Tong/Desktop%202/ArcGIS自動化操控/src/arcgis_automation/adapters/arcpy_legacy_geoprocessing.py) | 需新增兩個函式 |
| [arcpy_pro_adapter.py](file:///c:/Users/Tong/Desktop%202/ArcGIS自動化操控/src/arcgis_automation/adapters/arcpy_pro_adapter.py) | Pro 入口，需加入兩個新 action 分支 |
| [arcpy_pro_geoprocessing.py](file:///c:/Users/Tong/Desktop%202/ArcGIS自動化操控/src/arcgis_automation/adapters/arcpy_pro_geoprocessing.py) | 需新增對應函式 |

### 缺口詳情

1. **`add_field`**：目前沒有任何 action 能在圖層上新增欄位。arcpy 有 `Management.AddField`，但沒有封裝。
2. **`calculate_field`**：需要支援 arcpy 的 field calculator 語法（`!SHAPE.area!`、`!SHAPE.length!`、`!CENTROID.X!`、`!CENTROID.Y!`），且 Legacy 端要用 `%` 格式化字串拼接 expression（Python 2.7 不許 f-string）。
3. **Python 2.7 相容**：expression 字串拼接只能用 `%` 或 `.format()`，不能用 f-string。

## 3. 設計決策

### 3.1 Action 名稱與參數契約

**`add_field`**：
```python
{
    "action": "add_field",
    "layer": "districts",                          # 現有圖層名稱（在 mxd/aprx 中）
    "field_name": "area_sqm",                      # 新欄位名稱
    "field_type": "DOUBLE",                        # TEXT | DOUBLE | LONG | SHORT
}
```
- `field_type` 為 `TEXT` / `DOUBLE` / `LONG` / `SHORT` 四種之一，對應 arcpy 的 `TEXT` / `DOUBLE` / `LONG` / `SHORT`。
- 若欄位已存在 → 拋 `ValueError`（SEV3）而非靜默忽略。
- Legacy 回傳 `{"success": True}`；Pro 回傳 summary 字串。

**`calculate_field`**：
```python
{
    "action": "calculate_field",
    "layer": "districts",
    "field_name": "area_sqm",
    "expression": "!SHAPE.area!",                  # arcpy field calculator VB/Python 語法
    "expression_type": "PYTHON_9.3",              # 預設 PYTHON_9.3（Python 語法）
}
```
- `expression` 支援幾何運算：
  - `!SHAPE.area!` → 面積（Polygon）
  - `!SHAPE.length!` → 長度（Polyline / Polygon 周長）
  - `!CENTROID.X!` → 質心 X 座標
  - `!CENTROID.Y!` → 質心 Y 座標
- 也支援一般 Python 表達式（如 `round(!SHAPE.area!, 2)`）。
- 失敗時拋 `GeoprocessingError`（SEV2，arcpy 回報 ERROR 000xxx）。

### 3.2 Legacy（Python 2/3 相容）實作要點

在 `arcpy_legacy_geoprocessing.py` 新增：
```python
def _apply_add_field(self, df, change_spec):
    layer_name = change_spec["layer"]
    fields = self._arcpy.ListFields(df, layer_name)
    if any(f.name == change_spec["field_name"] for f in fields):
        raise ValueError("欄位 '%s' 已存在於圖層 '%s'" % (change_spec["field_name"], layer_name))
    self._arcpy.management.AddField(
        df,
        change_spec["field_name"],
        change_spec["field_type"],
    )
    return {"success": True}


def _apply_calculate_field(self, df, change_spec):
    layer_name = change_spec["layer"]
    field_name = change_spec["field_name"]
    expression = change_spec["expression"]
    expression_type = change_spec.get("expression_type", "PYTHON_9.3")
    # 驗證欄位存在
    fields = self._arcpy.ListFields(df, layer_name)
    if not any(f.name == field_name for f in fields):
        raise ValueError("圖層 '%s' 中找不到欄位 '%s'，請先執行 add_field" % (layer_name, field_name))
    try:
        self._arcpy.management.CalculateField(df, layer_name, expression, expression_type)
    except Exception as e:
        from arcgis_automation.errors import GeoprocessingError
        raise GeoprocessingError("calculate_field 失敗：%s" % e)
    return {"success": True}
```

### 3.3 Pro 端實作要點

Pro 的 API 不同：`arcpy.management.AddField(in_table, field_name, field_type)`、
`arcpy.management.CalculateField(in_table, field, expression, expression_type)`。
`in_table` 在 Pro 接受 layer 物件或 data element path，這邊直接用圖層名稱解析成資料元素路徑。

```python
# arcpy_pro_geoprocessing.py
def _add_field(adapter, active_map, change_spec):
    layer_name = change_spec["layer"]
    fc = _layer_path(adapter, active_map, layer_name)
    fields = adapter._arcpy.ListFields(fc)
    if any(f.name == change_spec["field_name"] for f in fields):
        raise ValueError("欄位 '%s' 已存在於圖層 '%s'" % (change_spec["field_name"], layer_name))
    adapter._arcpy.management.AddField(fc, change_spec["field_name"], change_spec["field_type"])
    return "added field %s to %s" % (change_spec["field_name"], layer_name)


def _calculate_field(adapter, active_map, change_spec):
    layer_name = change_spec["layer"]
    fc = _layer_path(adapter, active_map, layer_name)
    field_name = change_spec["field_name"]
    expression = change_spec["expression"]
    expression_type = change_spec.get("expression_type", "PYTHON_9.3")
    fields = adapter._arcpy.ListFields(fc)
    if not any(f.name == field_name for f in fields):
        raise ValueError("圖層 '%s' 中找不到欄位 '%s'，請先執行 add_field" % (layer_name, field_name))
    try:
        adapter._arcpy.management.CalculateField(fc, field_name, expression, expression_type)
    except Exception as e:
        from arcgis_automation.errors import GeoprocessingError
        raise GeoprocessingError("calculate_field 失敗：%s" % e)
    return "calculated field %s on %s" % (field_name, layer_name)
```

### 3.4 錯誤處理

| 情境 | 拋出例外 | 嚴重度 |
|---|---|---|
| 圖層名稱不存在 | `LayerNotFoundError`（沿用既有） | SEV3 |
| 欄位已存在（add_field） | `ValueError`（SEV3） | SEV3 |
| 計算欄位時 arcpy 報錯 | `GeoprocessingError`（SEV2） | SEV2 |
| `field_type` 不在允許清單 | `ValueError`（SEV3） | SEV3 |
| `expression` 為空字串 | `ValueError`（SEV3） | SEV3 |

### 3.5 Python 2.7 相容注意事項

- **絕對不能用 f-string**：Legacy 端的字串拼接一律用 `%` 格式化。
- `arcpy.ListFields` 在 Python 2.7 的 arcpy 可用，不需要特殊處理。
- `arcpy.management.AddField` 與 `CalculateField` 在 ArcMap 10.x 都存在，無版本差異問題。

## 4. 影響檔案

| 檔案 | 變更類型 |
|---|---|
| [arcpy_legacy_geoprocessing.py](file:///c:/Users/Tong/Desktop%202/ArcGIS自動化操控/src/arcgis_automation/adapters/arcpy_legacy_geoprocessing.py) | 新增 `_apply_add_field`、`_apply_calculate_field`；需檢查行數不超過 300 行 |
| [arcpy_legacy_adapter.py](file:///c:/Users/Tong/Desktop%202/ArcGIS自動化操控/src/arcgis_automation/adapters/arcpy_legacy_adapter.py) | `_SUPPORTED_ACTIONS` 加入 `"add_field"` / `"calculate_field"`；import 新函式；`_apply_change` 分派分支 |
| [arcpy_pro_geoprocessing.py](file:///c:/Users/Tong/Desktop%202/ArcGIS自動化操控/src/arcgis_automation/adapters/arcpy_pro_geoprocessing.py) | 新增 `_add_field`、`_calculate_field`；`PRO_GEOPROCESSING_ACTIONS` 更新 |
| [arcpy_pro_adapter.py](file:///c:/Users/Tong/Desktop%202/ArcGIS自動化操控/src/arcgis_automation/adapters/arcpy_pro_adapter.py) | `apply_geoprocessing` 分派新 action |
| `tests/test_arcpy_legacy_adapter_geoprocessing.py` | 新增 `add_field` / `calculate_field` mock 測試 |
| `tests/test_arcpy_pro_adapter.py` 或新檔 | Pro 端 mock 測試 |

## 5. 實作計畫

1. **Legacy `add_field`**：先在 `arcpy_legacy_geoprocessing.py` 實作，用 mock 測試覆蓋正常路徑與欄位已存在情境。
2. **Legacy `calculate_field`**：同樣在 `arcpy_legacy_geoprocessing.py` 實作，測試面積/長度/質心座標四種 expression，以及 arcpy 報錯時的 `GeoprocessingError` 傳播。
3. **Legacy adapter 更新**：更新 `_SUPPORTED_ACTIONS` 與 `_apply_change` 分派。
4. **Pro `add_field` / `calculate_field`**：在 `arcpy_pro_geoprocessing.py` 實作。
5. **Pro adapter 更新**：更新 `PRO_GEOPROCESSING_ACTIONS` 與分派。
6. **測試**：兩邊各加 mock 測試。
7. **真機驗證**：在 ArcMap 10.3 與 Pro 各跑一次 `add_field` + `calculate_field` 完整流程（先加欄位、再計算面積）。

## 6. 驗收標準

- [ ] `add_field` 在 Legacy 成功新增 TEXT / DOUBLE / LONG / SHORT 四種欄位各一次
- [ ] `add_field` 在 Legacy 對已存在的欄位拋 `ValueError`（訊息包含欄位名與圖層名）
- [ ] `add_field` 在 Pro 同左驗證
- [ ] `calculate_field` 在 Legacy 用 `!SHAPE.area!`、`!SHAPE.length!`、`!CENTROID.X!`、`!CENTROID.Y!` 四種 expression 各跑一次，值填入正確
- [ ] `calculate_field` 在 Pro 同左驗證
- [ ] `calculate_field` 在欄位不存在時拋 `ValueError`（訊息要求先執行 add_field）
- [ ] `calculate_field` 在 arcpy 報錯時拋 `GeoprocessingError`（SEV2），而非裸 arcpy 錯誤
- [ ] Legacy 端所有字串拼接用 `%` 格式化，無 f-string、無型別註解
- [ ] 行數檢查：所有修改的檔案未超過 300 行上限
- [ ] `pytest` 全綠，`ruff` lint 過
- [ ] 真機端到端跑通 propose → confirm 流程

## 7. 範圍邊界（不做）

- 不實作「批量多欄位一次新增」的 action（LLM 可串接多次 `add_field`）。
- 不支援 Expression 中的 VBScript 語法（只支援 Python_9.3，這是最常用的）。
- 不支援 calculate field 的「where clause」過濾條件（field calculator 支援但此 SPEC 不實作）。
- 不實作 Python 表達式中導入模組的能力（如 `import math`）。
- 不擴充新的 field type（只支援 TEXT/DOUBLE/LONG/SHORT 四種）。
