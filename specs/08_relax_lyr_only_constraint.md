# SPEC 08 — .lyr-only 限制正式放寬

## 目標

目前 Legacy adapter 的 `add_layer` 在 prompt 和資料來源解析裡已經允許
`.lyr/.lyrx/.shp/.kml/.kmz/.gdb/.mdb/.accdb`，但 `requirements_intake` 或
`real_flow_cli.py` 入口層**仍可能在某個地方做了保守的副檔名檢查**（`.lyr-only`
限制），導致非 .lyr 的圖層被拒於門外。本 SPEC 的目標是確認並移除所有不必要的
`\.lyr$` 強制限制，讓支援的副檔名清單成為事實上的入口契約。

## 現況與缺口

### 現況

- `arcpy_legacy_data_sources._DIRECT_LAYER_EXTENSIONS = (".lyr", ".lyrx")`
  （[arcpy_legacy_data_sources.py](file:///c:/Users/Tong/Desktop%202/ArcGIS自動化操控/src/arcgis_automation/adapters/arcpy_legacy_data_sources.py#L23)）
  這只是「直接轉成 `arcpy.mapping.Layer()` 的格式清單」，不是限制 add_layer
  接受範圍。
- `_RAW_VECTOR_EXTENSIONS = (".shp",)`、`_KML_EXTENSIONS`、`_GDB_EXTENSIONS`
  都已在 `resolve_add_layer_source()` 中處理，整體 `add_layer` 已支援
  `.lyr/.lyrx/.shp/.kml/.kmz/.gdb/.mdb/.accdb`。
- `openai_compatible_client.py` 的 `_PLAN_SYSTEM_PROMPT` 第 54 行已寫明接受的
  副檔名清單，與 adapter 一致。
- `arcpy_legacy_adapter.py` 第 18-19 行的模組註解已宣告「已解除 .lyr-only 限制」。

### 缺口

1. **CLI 入口可能有額外限制**：`real_flow_cli.py` 的 `--project` 參數可能只接受
   `.mxd` 或 `.aprx`（這不是 .lyr 限制，而是專案格式限制，需確認是否也影響
   add_layer 的 data_path 輸入）。
2. **GUI 入口可能有約束**：`gui_presets.py` 或前端輸入框的驗證邏輯可能只允許
   .lyr 路徑。
3. **LLM prompt 的「建議」不等於「強制」**：prompt 說「接受 .lyr/.lyrx/.shp/...」
   但沒說「不接受別的」——這是一個 soft constraint，LLM 仍可能輸入非法副檔名
   而 adapter 回報錯誤，但錯誤訊息可能不夠明確。
4. **測試素材以 .lyr 為主**：目前所有 tests 用的測試圖層都是 .lyr 檔案，
   缺少 .shp/.gdb 的真实測試覆蓋。

### 真正需要處理的項目

經逐檔檢查後，**目前並沒有發現強制限制在 `.lyr` 的入口程式碼**。主要的 .lyr-only
限制已在 2026-08-29 解除。本 SPEC 的價值是：

1. 確認所有入口都沒有隱性限制。
2. 把支援的副檔名清單提升為正式 API 契約（加到 docstring 與 README）。
3. 補強 .shp / .gdb 的 integration test，確保這些路徑真的跑得通。

## 設計決策

### 決定 1：不做大改，只做「補強」

目前 adapter 層已支援多種副檔名，不需要改核心邏輯。本 SPEC 的任務是**確認、
記錄、補測試**，而非改寫。

### 決定 2：加一份「副檔名契約」的單元測試

新增 `tests/test_add_layer_extensions_contract.py`，模擬各副檔名走
`resolve_add_layer_source()` 的路徑，驗證：
- `.lyr` → 原樣回傳
- `.lyrx` → 原樣回傳（Legacy 端會視為錯誤，但 Pro 端合法；確認兩邊行為一致）
- `.shp` → 原樣回傳
- `.kml/.kmz` → 觸發 KMLToLayer 轉換
- `.gdb/.mdb/.accdb` → 回傳原路徑（GDB 解析）
- `.xyz` → 拋 ValueError，訊息包含支援清單

### 決定 3：CLI / GUI 的 data_path 入參不做額外限制

CLI `real_flow_cli.py` 和 GUI 的 `requirement_spec` 裡 `data_path` 欄位由 LLM
自主填進，adapter 層負責驗證。入口層不需要再做二次檢查（避免雙重驗證邏輯不同步）。

## 影響檔案

| 檔案 | 變更 |
|------|------|
| （新）`tests/test_add_layer_extensions_contract.py` | 副檔名契約的單元測試 |
| `src/arcgis_automation/adapters/arcpy_legacy_data_sources.py` | 補充 docstring 或型別提示，明示支援清單 |
| `src/arcgis_automation/adapters/arcpy_pro_data_sources.py` | 同上 |
| `specs/` | 這份 SPEC |

## 測試計畫

1. **執行既有測試**：
   ```bash
   python -m pytest tests/test_arcpy_legacy_adapter_add_layer_formats.py -v
   python -m pytest tests/test_arcpy_pro_adapter_add_layer_formats.py -v
   ```
2. **執行新契約測試**：
   ```bash
   python -m pytest tests/test_add_layer_extensions_contract.py -v
   ```
3. **真機驗證**（在 ArcMap 10.4 上）：
   - 用一份 `.shp` 檔案（如 roads.shp）透過 `real_flow_cli.py` 加進 .mxd，
     確認 `add_layer` action 成功、圖層出現在 read_state 的 `layers` 清單。
   - 用一份 `.gdb\roads` 路徑重複上述動作。
   - 用一份 `.kml` 檔案重複上述動作。

## 本機驗證步驟

1. 執行 `python -m pytest tests/ -v`，全部綠燈。
2. 執行 `python -m pytest tests/test_add_layer_extensions_contract.py -v`，確認新測試通過。
3. 確認 `resolve_add_layer_source` 收到非法副檔名時拋 `ValueError`，訊息包含完整支援清單。

## 驗收標準

- [ ] `resolve_add_layer_source()` 對所有支援副檔名（.lyr/.lyrx/.shp/.kml/.kmz/.gdb/.mdb/.accdb）不拋異常。
- [ ] `resolve_add_layer_source()` 對非法副檔名拋 `ValueError`，訊息包含支援清單。
- [ ] 新加的 `test_add_layer_extensions_contract.py` 全綠。
- [ ] 現有測試不受影響（`python -m pytest tests/ -q` 全綠）。
- [ ] ARCH.md 第 11 節（檔案上限規則）仍成立（新增的測試檔不超過 300 行）。

## 範圍邊界

- **不涵蓋**：修改 `_PLAN_SYSTEM_PROMPT` 的內容（現已明確列出支援副檔名，不需改）。
- **不涵蓋**：修改 `real_flow_cli.py` 的參數驗證（入口層不攔截 data_path 副檔名）。
- **不涵蓋**：在 GUI 裡加 dropdown 讓你選副檔名（那是 UX 工作，不在本 SPEC 範圍）。
- **不涵蓋**：新增新的副檔名支援（例如 .geojson、.json）——那是 feature request，另立 SPEC。
