# SPEC 09 — GDB feature class 路徑解析補強

## 目標

確認並補強 GDB（.gdb / .mdb / .accdb）feature class 的路徑解析邏輯，讓
`add_layer` 能正確接受如 `C:\data\foo.gdb\roads` 這種 folder-style FC 路徑，
而不是被誤判為非法副檔名或解析為 .gdb 根目錄。

## 現況與缺口

### 現況

- `arcpy_legacy_data_sources.py` 第 34 行：
  ```python
  _GDB_DIR_RE = re.compile(r"\.(?:gdb|mdb|accdb)(?=[/\\]|$)", re.IGNORECASE)
  ```
  這個 regex 能匹配 `C:\data\foo.gdb\roads` 中的 `.gdb`，並傳回 `.gdb`。
- `arcpy_legacy_data_sources.py` 第 88-96 行的 `resolve_add_layer_source()`：
  先檢查 `_DIRECT_LAYER_EXTENSIONS`（.lyr/.lyrx），再檢查 `_RAW_VECTOR_EXTENSIONS`
  （.shp），再檢查 `_KML_EXTENSIONS`（.kml/.kmz），最後才檢查 `_gdb_dir_name()`。
  若匹配到 GDB，回傳原始路徑（不做轉換）。
- `arcpy_pro_data_sources.py` 第 9、17-19 行：有平行的 `_GDB_DIR_RE` 和
  `_resolve_gdb_fc_path()`，但目前只在 module-level 定義，Pro adapter 的
  `resolve_add_layer_source()` 也有自己的 `_gdb_dir_name()` 呼叫（第 55 行）。
- `os.path.splitext("foo.gdb\roads")` 在 Windows 上回傳 `("foo.gdb\\roads", "")`
  （副檔名為空），所以用 `Path.suffix` 或直接比對副檔名**無法**正確處理 GDB
  FC 路徑——這正是 `_GDB_DIR_RE` 存在的原因。

### 缺口

1. **Pro adapter 的 `resolve_add_layer_source` 沒有走 `arcpy_pro_data_sources._gdb_dir_name`**：
   檢視 [arcpy_pro_data_sources.py](file:///c:/Users/Tong/Desktop%202/ArcGIS自動化操控/src/arcgis_automation/adapters/arcpy_pro_data_sources.py#L55) 第 55 行，
   確實有呼叫 `_gdb_dir_name(data_path)`，但**沒有明確測試覆蓋這個分支**。
2. **Legacy adapter 的 `_gdb_dir_name` 沒被 unit test 涵蓋**：
   現有測試只測了 `.lyr`/`.shp`/`.kml`/`.kmz` 的路徑，沒有測 `.gdb\roads` 這種
   folder-style FC 路徑。
3. **docstring 沒有明講 GDB FC 路徑支援**：兩個 `resolve_add_layer_source` 的
   docstring 都沒有提到 `.gdb\roads` 這種路徑格式也接受。
4. **測試素材缺 GDB 檔案**：專案裡沒有 `.gdb` 資料夾可以用來驗證。

## 設計決策

### 決定 1：補強測試，不更動核心邏輯

GDB FC 路徑的 regex 邏輯已存在且看起來正確，不需要改。本 SPEC 的任務是
**補測試覆蓋** + **補 docstring**。

### 決定 2：測試素材用 temp gdb 或 mock

新增 `tests/test_gdb_fc_path_resolution.py`，用以下策略之一：

- **策略 A（推薦）**：用 `tempfile.TemporaryDirectory()` 建立一個空的 `.gdb`
  目錄（或直接用現有的 test data，若有），驗證 `_gdb_dir_name()` 的行為。
- **策略 B**：mock `arcpy_module`，讓 `resolve_add_layer_source` 不需要真的
  import arcpy，只要驗證路徑解析邏輯。

### 決定 3：docstring 補強

在 `arcpy_legacy_data_sources.resolve_add_layer_source` 和
`arcpy_pro_data_sources.resolve_add_layer_source` 的 docstring 末尾加上：

> 支援的路徑格式：`.lyr` / `.lyrx`（直接載入）、`.shp`（shapefile）、
> `.kml` / `.kmz`（會轉成 .lyr/.lyrx）、`.gdb` / `.mdb` / `.accdb` 內的
> feature class（folder-style，如 `C:\data\foo.gdb\roads`）、以及 .gdb 根目錄。

## 影響檔案

| 檔案 | 變更 |
|------|------|
| （新）`tests/test_gdb_fc_path_resolution.py` | 驗證 GDB FC 路徑解析 |
| `src/arcgis_automation/adapters/arcpy_legacy_data_sources.py` | 補 docstring |
| `src/arcgis_automation/adapters/arcpy_pro_data_sources.py` | 補 docstring |

## 測試計畫

### Unit test

在 `test_gdb_fc_path_resolution.py` 裡新增以下測試 case：

1. `_gdb_dir_name("C:\\data\\foo.gdb")` → `".gdb"`
2. `_gdb_dir_name("C:\\data\\foo.gdb\\roads")` → `".gdb"`
3. `_gdb_dir_name("C:\\data\\foo.gdb\\polygons\\buildings")` → `".gdb"`
4. `_gdb_dir_name("C:\\data\\foo.shp")` → `""`
5. `_gdb_dir_name("C:\\data\\foo.mdb")` → `".mdb"`
6. `resolve_add_layer_source` 對 `C:\\data\\foo.gdb\\roads` 回傳原路徑（不拋異常）。
7. `resolve_add_layer_source` 對 `C:\\data\\foo.gdb`（根目錄）回傳原路徑。

### 真機驗證（ArcMap 10.4）

用一份包含 feature class 的測試 GDB：

```bash
python -c "
import arcpy, os
mxd = arcpy.mapping.MapDocument('CURRENT')
df = arcpy.mapping.ListDataFrames(mxd)[0]
arcpy.mapping.AddLayer(df, arcpy.mapping.Layer(r'C:\\data\\test.gdb\\roads'))
mxd.save()
print('OK')
"
```

確認 `read_state()` 的 `layers` 清單會包含 `roads`。

## 本機驗證步驟

1. 執行既有測試確認沒有 regression：
   ```bash
   python -m pytest tests/test_arcpy_legacy_adapter_add_layer_formats.py -v
   python -m pytest tests/test_arcpy_pro_adapter_add_layer_formats.py -v
   ```
2. 執行新測試：
   ```bash
   python -m pytest tests/test_gdb_fc_path_resolution.py -v
   ```
3. 手動驗證 `_gdb_dir_name` 行為：
   ```python
   from arcgis_automation.adapters.arcpy_legacy_data_sources import _gdb_dir_name
   assert _gdb_dir_name(r"C:\data\foo.gdb\roads") == ".gdb"
   assert _gdb_dir_name(r"C:\data\foo.shp") == ""
   ```

## 驗收標準

- [ ] `_gdb_dir_name()` 對所有測試 case 回傳預期值。
- [ ] `resolve_add_layer_source()` 對 `.gdb\roads` 路徑不拋異常且回傳原路徑。
- [ ] `resolve_add_layer_source()` 對 `.gdb` 根目錄路徑不拋異常且回傳原路徑。
- [ ] 新測試 `test_gdb_fc_path_resolution.py` 全綠。
- [ ] 所有既有測試持續綠燈。
- [ ] 兩邊 `resolve_add_layer_source` 的 docstring 都已補上 GDB FC 路徑支援說明。

## 範圍邊界

- **不涵蓋**：修改 `_GDB_DIR_RE` regex（現已正確，不需要改）。
- **不涵蓋**：修改 Pro adapter 的 GDB 解析邏輯（與 Legacy 對稱，兩邊都覆蓋即可）。
- **不涵蓋**：新增 GDB 寫入/建立功能（只驗證讀入 path，不驗證寫出）。
- **不涵蓋**：`.mdb` / `.accdb` 的 ArcMap 相容性驗證（那是另一份獨立驗證）。
