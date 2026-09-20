# 實作 SPEC 12 — Step 4 數化建圖（建立要素類與手動畫圖）

**建立日期**：2026-09-19
**優先序**：1（最高）
**對應手冊頁碼**：第 25–29 頁「新建 .shp（Point/Polyline/Polygon）並開始編輯，手動畫出要素」
**性質**：功能新增 SPEC（兩個新 adapter，Legacy 與 Pro 各一份；Legacy 必須 Python 2/3 相容）

---

## 1. 目標

讓 LLM 在規劃作業流程時，能夠從零建立新的矢量圖層（.shp 或 GDB Feature Class），並進入編輯模式手動畫出點、線、面要素。這是 GIS 工作流中「從無到有產出資料」的基礎動作，目前兩個 Adapter 都沒有這個能力，LLM 只能手動在 ArcMap/ArcGIS Pro 裡操作。

## 2. 現況與缺口

### 現有程式碼位置

| 檔案 | 角色 |
|---|---|
| [arcpy_legacy_adapter.py](file:///c:/Users/Tong/Desktop%202/ArcGIS自動化操控/src/arcgis_automation/adapters/arcpy_legacy_adapter.py) | Legacy 入口，負責 `_apply_change` 分派；目前有 `_SUPPORTED_ACTIONS` 清單但沒有數化建圖 action |
| [arcpy_legacy_geoprocessing.py](file:///c:/Users/Tong/Desktop%202/ArcGIS自動化操控/src/arcgis_automation/adapters/arcpy_legacy_geoprocessing.py) | Legacy GP 擴充（buffer/clip/intersection/kml_export 等），**需要新增數化建圖函式** |
| [arcpy_pro_adapter.py](file:///c:/Users/Tong/Desktop%202/ArcGIS自動化操控/src/arcgis_automation/adapters/arcpy_pro_adapter.py) | Pro 入口，有 `_apply_change` 分派；同樣缺數化建圖 action |
| [arcpy_pro_geoprocessing.py](file:///c:/Users/Tong/Desktop%202/ArcGIS自動化操控/src/arcgis_automation/adapters/arcpy_pro_geoprocessing.py) | Pro GP 擴充，需新增 |
| [errors.py](file:///c:/Users/Tong/Desktop%202/ArcGIS自動化操控/src/arcgis_automation/errors.py) | `ProjectNotFoundError` 已存在，`create_feature_class` 失敗時拋此例外 |

### 缺口詳情

1. **`create_feature_class`**：沒有任何 action 能產生新的 `.shp` 或 GDB FC。`arcpy.CreateFeatureclass_management` 是底層工具，但目前沒有封裝。
2. **`start_editing` / `add_feature`**：ArcMap 用 `arcpy.da.Editor` + `arcpy.da.Editor.startEditing` 開啟編輯會話；Pro 用 `arcpy.mp.ArcGISProject` 裡的編輯權限。兩者 API 完全不同，需各自封裝。
3. **Python 2.7 相容**：Legacy 端不能用 f-string、型別註解；`add_feature` 的座標參數是 list/dict，要轉成 arcpy 吃得下的 `arcpy.Point` / `arcpy.Array`。

## 3. 設計決策

### 3.1 Action 名稱與參數契約

**`create_feature_class`**（兩個 adapter 都有）：
```python
{
    "action": "create_feature_class",
    "output_path": "C:\\data\\new_points.shp",     # .shp 或 GDB FC 路徑
    "geometry_type": "POINT",                      # POINT | POLYLINE | POLYGON
    "spatial_reference": 4326,                     # WKID 整數，必填
    # 可選
    "has_m": False,
    "has_z": False,
}
```
- `output_path` 不存在時建立父目錄（`os.makedirs`）。
- 失敗（路徑不可寫、授權不足等）拋 `ProjectNotFoundError`。
- 回傳 `{"success": True, "feature_class_path": "..."}`。

**`start_editing`**（兩個 adapter 都有）：
```python
{
    "action": "start_editing",
    "feature_class": "C:\\data\\new_points.shp",   # 或已在地圖中的圖層名稱
}
```
- Legacy：呼叫 `arcpy.da.Editor(start_editing=True, workspace=..., nested=False)`，新增一筆空要素（insert cursor 寫入），回傳 `objectid`。
- Pro：呼叫 Pro 編輯 API（`arcpy.mp.ArcGISProject(...).startEditing(...)` 風格）。
- 若該 FC 已經在編輯中 → 回傳現有的 `objectid`（不重複開啟）。
- 回傳 `{"success": True, "objectid": <int>}`。

**`add_feature`**（兩個 adapter 都有）：
```python
{
    "action": "add_feature",
    "feature_class": "C:\\data\\new_points.shp",
    "geometry_type": "POINT",                      # 與 create 時一致
    "coordinates": [[121.5, 25.0]],                # Point: 單點 [x,y]；Line: [[x,y],...]; Poly: [[x,y],...]
    "attributes": {"name": "站點A", "id": 1},       # 可選，附帶屬性
}
```
- Point：`coordinates` 是 `[x, y]` 或 `[[x, y]]`（統一成內層 list 格式）。
- Polyline：`coordinates` 是 `[[x1,y1], [x2,y2], ...]` 的列表。
- Polygon：同上，但首尾座標需閉合（由呼叫端負責，adapter 不做自動閉合）。
- 結束編輯會話並儲存（`stopEditing(save_changes=True)`）。
- 回傳 `{"success": True, "added_count": <int>}`。

### 3.2 Legacy（Python 2/3 相容）實作要點

```python
# 在 arcpy_legacy_geoprocessing.py 新增以下函式
def _apply_create_feature_class(self, change_spec):
    output_path = change_spec["output_path"]
    geometry_type = change_spec["geometry_type"].upper()
    spatial_reference = change_spec["spatial_reference"]
    if geometry_type not in ("POINT", "POLYLINE", "POLYGON"):
        raise ValueError("geometry_type 只接受 POINT/POLYLINE/POLYGON：%s" % geometry_type)
    _ensure_output_dir(output_path)
    try:
        self._arcpy.CreateFeatureclass_management(
            os.path.dirname(output_path),
            os.path.basename(output_path),
            geometry_type,
            spatial_reference=spatial_reference,
        )
    except Exception as e:
        raise ProjectNotFoundError("create_feature_class 建立失敗：%s（原因：%s）" % (output_path, e))
    return {"success": True, "feature_class_path": output_path}
```

編輯會話（`start_editing` / `add_feature`）：
```python
def _apply_start_editing(self, change_spec):
    fc = change_spec["feature_class"]
    if not os.path.exists(fc):
        raise ProjectNotFoundError("start_editing 的 feature_class 不存在：%s" % fc)
    # Legacy: arcpy.da.Editor 需要 workspace（FC 所在目錄）
    ws = os.path.dirname(fc)
    editor = self._arcpy.da.Editor(ws)
    editor.startEditing(True, False)   # workspace_only=False, transaction=False
    try:
        # 新增一筆空要素，取得 objectid
        with self._arcpy.da.InsertCursor(fc, ["SHAPE@"]) as cursor:
            oid = cursor.insertRow([None])
        return {"success": True, "objectid": oid}
    finally:
        # 注意：先停編輯，再關編輯器
        pass
```

`add_feature` 的座標處理（Python 2 相容，用 `%` 格式化）：
```python
def _make_geometry(self, geometry_type, coordinates):
    """把 coordinates 轉成 arcpy.Geometry 物件（Python 2/3 相容）。"""
    if geometry_type == "POINT":
        pt = self._arcpy.Point(coordinates[0][0], coordinates[0][1])
        return self._arcpy.PointGeometry(pt)
    elif geometry_type == "POLYLINE":
        array = self._arcpy.Array()
        for x, y in coordinates:
            array.append(self._arcpy.Point(x, y))
        return self._arcpy.Polyline(array)
    elif geometry_type == "POLYGON":
        array = self._arcpy.Array()
        for x, y in coordinates:
            array.append(self._arcpy.Point(x, y))
        return self._arcpy.Polygon(array)
```

### 3.3 Pro 端實作要點

Pro 的編輯 API 不同：
```python
# arcpy_pro_geoprocessing.py 新增
def _create_feature_class(adapter, active_map, change_spec):
    output_path = change_spec["output_path"]
    geometry_type = change_spec["geometry_type"].upper()
    spatial_reference = change_spec["spatial_reference"]
    _require_output_dir(output_path)
    adapter._arcpy.management.CreateFeatureclass(
        out_path=os.path.dirname(output_path),
        out_name=os.path.basename(output_path),
        geometry_type=geometry_type,
        spatial_reference=adapter._arcpy.SpatialReference(spatial_reference),
    )
    active_map.addDataFromPath(output_path)
    return f"created feature class {output_path} ({geometry_type})"

def _apply_start_editing(adapter, active_map, change_spec):
    fc = change_spec["feature_class"]
    # Pro 的編輯 API：project.startEditing(workspace_path, False)
    project = active_map.parent
    project.startEditing(fc, False)
    with adapter._arcpy.da.InsertCursor(fc, ["SHAPE@"]) as cursor:
        oid = cursor.insertRow([None])
    return {"success": True, "objectid": oid}

def _apply_add_feature(adapter, active_map, change_spec):
    fc = change_spec["feature_class"]
    geometry_type = change_spec["geometry_type"]
    coordinates = change_spec["coordinates"]
    attributes = change_spec.get("attributes", {})
    # 建構 geometry，用 insert cursor 寫入
    # ... （邏輯同 Legacy，但 Pro 不須處理 Python 2 相容）
    # 結束後停編輯：
    project.stopEditing(True)  # save_changes=True
    return {"success": True, "added_count": 1}
```

### 3.4 錯誤處理

| 情境 | 拋出例外 | 嚴重度 |
|---|---|---|
| `output_path` 父目錄不存在 | 自行 `os.makedirs`（成功） | — |
| `output_path` 父目錄寫不入 / 許可權不足 | `ProjectNotFoundError`（SEV4） | SEV4 |
| `geometry_type` 不在 POINT/POLYLINE/POLYGON | `ValueError`（SEV3） | SEV3 |
| `spatial_reference` 缺失 | `SpatialReferenceRequiredError`（沿用既有） | SEV4 |
| `feature_class` 路徑不存在（start_editing/add_feature） | `ProjectNotFoundError` | SEV4 |
| arcpy 工具回報 ERROR 000xxx | `GeoprocessingError`（SEV2） | SEV2 |

### 3.5 `add_feature` 的編輯會話管理

一個重要的設計決策：**`start_editing` 和 `add_feature` 必須是獨立的兩步**，LLM 可以多次呼叫 `add_feature`（每次加一個要素），最後不需要顯式停編輯——但我們選擇讓 `add_feature` 內部自動 `stopEditing(save_changes=True)`，這樣符合「每次 add_feature 都是一次 atomic 寫入」的簡化心智模型。如果 LLM 連續呼叫兩次 `add_feature`，第二次開新編輯會話、第一次的資料被保存。

> ⚠️ 這個決策要在實作前先和使用者確認：是否要支援「一次編輯會話，多次 add_feature」的批量模式？若需要，另外加 `stop_editing` action。本 SPEC 先實作「每次 add_feature 都獨立存檔」的簡化版本。

## 4. 影響檔案

| 檔案 | 變更類型 |
|---|---|
| [arcpy_legacy_geoprocessing.py](file:///c:/Users/Tong/Desktop%202/ArcGIS自動化操控/src/arcgis_automation/adapters/arcpy_legacy_geoprocessing.py) | 新增 `_apply_create_feature_class`、`_apply_start_editing`、`_apply_add_feature`、`_make_geometry`；需檢查行數不超過 300 行 |
| [arcpy_legacy_adapter.py](file:///c:/Users/Tong/Desktop%202/ArcGIS自動化操控/src/arcgis_automation/adapters/arcpy_legacy_adapter.py) | `_SUPPORTED_ACTIONS` 加入 `"create_feature_class"` / `"start_editing"` / `"add_feature"`；`_apply_change` 加入分派分支；import 新函式 |
| [arcpy_pro_geoprocessing.py](file:///c:/Users/Tong/Desktop%202/ArcGIS自動化操控/src/arcgis_automation/adapters/arcpy_pro_geoprocessing.py) | 新增對應三個函式；`PRO_GEOPROCESSING_ACTIONS` 加入新 action |
| [arcpy_pro_adapter.py](file:///c:/Users/Tong/Desktop%202/ArcGIS自動化操控/src/arcgis_automation/adapters/arcpy_pro_adapter.py) | import 新函式（或直接透過 `apply_geoprocessing` 分派） |
| [errors.py](file:///c:/Users/Tong/Desktop%202/ArcGIS自動化操控/src/arcgis_automation/errors.py) | 無變更（沿用既有 `ProjectNotFoundError`、`GeoprocessingError`） |
| `tests/test_arcpy_legacy_adapter_geoprocessing.py` | 新增數化建圖的 mock 測試 |
| `tests/test_arcpy_pro_adapter_geoprocessing.py`（新） | Pro 端 mock 測試 |

## 5. 實作計畫

1. **Legacy `create_feature_class`**：在 `arcpy_legacy_geoprocessing.py` 實作，先用 mock 測試。
2. **Legacy `start_editing` / `add_feature`**：同樣在 `arcpy_legacy_geoprocessing.py` 實作，注意 Python 2.7 的 `arcpy.da.Editor` 可用（ArcMap 10.1+ 支援）。
3. **Legacy `_SUPPORTED_ACTIONS` 更新**：在 `arcpy_legacy_adapter.py` 加入三個新 action，`_apply_change` 加入分派。
4. **Pro `create_feature_class`**：在 `arcpy_pro_geoprocessing.py` 實作，更新 `PRO_GEOPROCESSING_ACTIONS`。
5. **Pro `start_editing` / `add_feature`**：同樣在 `arcpy_pro_geoprocessing.py`。
6. **Pro adapter 更新**：確保 `apply_geoprocessing` 分派新 action。
7. **測試**：兩邊各加 mock 測試，確認參數契約與錯誤路徑。
8. **真機驗證**：在 ArcMap 10.3 與 ArcGIS Pro 各跑一次 `create_feature_class` + `start_editing` + `add_feature` 完整流程。

## 6. 驗收標準

- [ ] `create_feature_class` 在 Legacy 產生 `.shp`，要素型別為 POINT / POLYLINE / POLYGON 各一次，輸出 `.shp` 可被 ArcMap 讀取
- [ ] `create_feature_class` 在 Pro 產生 `.shp` 或 GDB FC，同左驗證
- [ ] `create_feature_class` 失敗時拋 `ProjectNotFoundError`（SEV4），訊息包含路徑與原因
- [ ] `start_editing` 在 Legacy 進入編輯模式，新增一筆空要素，回傳 `objectid`（正整數）
- [ ] `start_editing` 在 Pro 同左驗證
- [ ] `add_feature` 在 Legacy 填入座標序列（Point / Polyline / Polygon 各測一次），結束編輯並儲存
- [ ] `add_feature` 在 Pro 同左驗證
- [ ] `add_feature` 的座標格式容錯：Point 接受 `[x,y]` 或 `[[x,y]]` 兩種輸入
- [ ] `add_feature` 失敗（例如座標格式錯誤）拋 `ValueError`（SEV3）
- [ ] 三檔合計（legacy_geoprocessing + legacy_adapter + pro_geoprocessing）都沒有超過 300 行
- [ ] `pytest` 全綠，`ruff` lint 過
- [ ] 真機（ArcMap 10.3 與 Pro 各一）端到端跑通 propose → confirm 流程

## 7. 範圍邊界（不做）

- 不實作「批量 multi-feature 一次寫入」的專有 action（現有 `add_feature` 每次只寫一筆；若要批量，LLM 可串接多次呼叫）。
- 不實作 `stop_editing` action（`add_feature` 內部自動存檔停編輯）。
- 不支援在編輯會話中修改既有要素（只支援新增）。
- 不支援 GDB topology rules 相關操作。
- 不實作 UI 上的手動畫圖介面（只是 Python 程式化輸入座標）。
