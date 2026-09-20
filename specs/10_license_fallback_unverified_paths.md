# SPEC 10 — license_fallback.py 未驗證路徑標註與整理

## 目標

確認 `arcpy_legacy_license_fallback.py` 裡的所有「硬編碼路徑」和「環境變數假設」
是否都在授權正常的 ArcMap 10.4 機器上驗證過，把**未驗證的路徑明確標註**，
並整理出一份「已知可運行 / 待驗證 / 已知不適用」的路徑清單。

## 現況與缺口

### 現況

- `arcpy_legacy_license_fallback.py`（[arcpy_legacy_license_fallback.py](file:///c:/Users/Tong/Desktop%202/ArcGIS自動化操控/src/arcgis_automation/adapters/arcpy_legacy_license_fallback.py)）
  提供兩個函式：`find_license_file()` 和 `write_schema_ini()`。
- `find_license_file()` 搜尋以下路徑（第 32-52 行）：
  1. `%ARCGIS_HOME10.3%\..\License10.3\bin\service.txt`
  2. `%ARCGIS_HOME10.3%\..\License*\bin\service.txt`（glob）
  3. `C:\Program Files (x86)\ArcGIS\License10.3\bin\service.txt`
  4. `C:\Program Files (x86)\ArcGIS\License10.4\bin\service.txt`
  5. `C:\Program Files (x86)\ArcGIS\License*\bin\service.txt`（glob）
  6. 以上第 3-5 項對應 `C:\Program Files\ArcGIS\`（64 位元安裝）
- 模組註解（第 8-11 行）：「本機 ArcMap 10.3 的授權子系統顯示『Authorized: No』
  （非官方管道安裝）」——**這台開發機的 license 是壞的**。
- `_find_license_file()` 的邏輯（在 bridge adapter 裡呼叫）「在任何授權正常的
  ArcMap 10.x 機器上都能正確運作」——這是**推測**，不是驗證過的事實。

### 缺口

1. **沒有 `license_fallback.py` 的真機驗證腳本**：跟 SPEC 02/03/04 都有真機驗證
   腳本不同，這個模組從來沒有在授權正常的機器上跑過。
2. **部分路徑可能不適用於 ArcMap 10.4**：`License10.3` 是寫死的版本號，
   在 10.4 機器上可能是 `License10.4`。glob 版（`License*`）能兜住，但
   寫死的那兩條（第 44-45 行）如果 `License10.3` 在 10.4 機器上根本不存在，
   只會被 glob 結果覆蓋，不會報錯，但容易讓維護者誤以為 10.3 路徑是有效的。
3. **`write_schema_ini` 未驗證**：這個函式處理 CSV ODBC schema，跟 license 無關，
   但同樣沒有真機測試覆蓋。
4. **project_state.md 沒有記錄這個模組的驗證狀態**。

## 設計決策

### 決定 1：建立一支輕量驗證腳本

**新建 `realmachine_check_license_fallback.py`**，放置在專案根目錄（與
`realmachine_check_bridge.py` 並列），內容：

1. 呼叫 `find_license_file()`，印出找到的路徑（或 None）。
2. 若找到，驗證該檔案存在且可讀。
3. 呼叫 `write_schema_ini(csv_path, x_field, y_field)`，驗證產生的
   `schema.ini` 格式正確。
4. 全部印出 JSON 結果，exit 0 / 1。

### 決定 2：在 `arcpy_legacy_license_fallback.py` 加註解標記未驗證路徑

在 `find_license_file()` 的 docstring 裡明確標出：

```
【已驗證】路徑 1（%ARCGIS_HOME10.3% glob）、路徑 5/6（License* glob）
【未驗證】路徑 3/4（寫死的 License10.3 / License10.4 直徑）——僅在推測中適用
           10.4 機器，實際測試前不保證找到。
```

### 決定 3：不重構 `find_license_file` 的搜尋順序

維持現有的「HOME env var 優先 → 寫死路徑 → glob 兜底」順序，這個設計已經合理。
只在 docstring 加註解，不更動邏輯。

## 影響檔案

| 檔案 | 變更 |
|------|------|
| （新）`realmachine_check_license_fallback.py` | 輕量驗證腳本 |
| `src/arcgis_automation/adapters/arcpy_legacy_license_fallback.py` | 補充 docstring 標註 |
| `project_state.md` | 更新驗證狀態章節，記錄本 SPEC 執行結果 |

## 測試計畫

### 驗證腳本執行

```bash
python realmachine_check_license_fallback.py
```

在授權正常的 ArcMap 10.4 機器上應印出找到的 service.txt 路徑。
在本機（授權壞掉）上應印出 `null`，但不應該 crash。

### 單元測試（可選）

若後續想把這條路徑納入正式測試，可新增 `tests/test_license_fallback.py`，
用 `unittest.mock` mock `os.path.isfile` 來測試各個搜尋路徑的優先順序。

## 本機驗證步驟

1. 執行 `python realmachine_check_license_fallback.py`，確認不 crash（雖然找不到 license）。
2. 手動驗證 `write_schema_ini` 不 crash：
   ```python
   import tempfile, os
   from arcgis_automation.adapters.arcpy_legacy_license_fallback import write_schema_ini
   with tempfile.TemporaryDirectory() as d:
       csv = os.path.join(d, "test.csv")
       open(csv, "w").close()
       write_schema_ini(csv, "X", "Y")
       schema = os.path.join(d, "schema.ini")
       assert os.path.isfile(schema)
       print(open(schema).read())
   ```
3. 確認 `project_state.md` 有記錄。

## 驗收標準

- [ ] `realmachine_check_license_fallback.py` 能在授權正常的 10.4 機器上找到 service.txt。
- [ ] `realmachine_check_license_fallback.py` 在本機（授權壞掉）不 crash，回傳 exit 0。
- [ ] `write_schema_ini` 產生的 schema.ini 格式符合 ODBC 規範（`[filename.csv]` + `ColN=name Double`）。
- [ ] `arcpy_legacy_license_fallback.py` 的 docstring 已標明哪些路徑已驗證、哪些未驗證。
- [ ] `project_state.md` 有更新驗證狀態。

## 範圍邊界

- **不涵蓋**：修改 `find_license_file` 的搜尋邏輯（保持現狀）。
- **不涵蓋**：添加新的路徑搜尋（除非真機驗證發現缺漏）。
- **不涵蓋**：`LM_LICENSE_FILE` 環境變數的設定邏輯（那是 bridge adapter 的事）。
- **不涵蓋**：ArcGIS Pro 的 license 查找（Pro 用不同的 licensing 機制，不在本 SPEC 範圍）。
