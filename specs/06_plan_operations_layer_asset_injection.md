# SPEC 06 — plan_operations 注入磁碟可用圖層資產清單

## 目標

在 `plan_operations` 呼叫 LLM 之前，把「專案目錄周邊實際存在的 .lyr/.lyrx 檔案清單」
注入到傳給 LLM 的 `current_state` 裡，欄位名稱為 `disk_available_layers`。
讓 LLM 知道哪些圖層是真實可用的，減少它「猜一個不存在的路徑」而失敗的機率。

## 現況與缺口

### 現況

- `arcpy_legacy_adapter.read_state()`（[arcpy_legacy_adapter.py](file:///c:/Users/Tong/Desktop/Project%202/ArcGIS自動化操控/src/arcgis_automation/adapters/arcpy_legacy_adapter.py#L97-L122)）
  回傳的 `layers` 欄位是 `ListLayers(mxd, "", default_df)` 的結果 —— 即**已在 .mxd
  裡載入的 arcpy 內部圖層名稱**，完全不是「磁碟上有哪些 .lyr 檔案」。
- `arcpy_pro_adapter.read_state()`（[arcpy_pro_adapter.py](file:///c:/Users/Tong/Desktop/Project%202/ArcGIS自動化操控/src/arcgis_automation/adapters/arcpy_pro_adapter.py#L89-L110)）
  同樣只回傳 `active_map.listLayers()` 的名稱。
- `plan_operations` 的 LLM prompt
  （[openai_compatible_client.py](file:///c:/Users/Tong/Desktop/Project%202/ArcGIS自動化操控/src/arcgis_automation/llm_clients/openai_compatible_client.py#L43-L122)）
  第 118-120 行有一段警告：「如果目前專案狀態沒有現成的 .lyr/.lyrx 檔案可用、
  需求也沒指定，不要編造不存在的檔案路徑」——但因為 `current_state` 根本沒有這個資訊，
  這段警告對 LLM 來說沒有對照的已知資訊，等於只是口頭上的勸阻，無法發揮實際效用。
- `requirement_intake.plan_operations()`（[requirement_intake.py](file:///c:/Users/Tong/Desktop/Project%202/ArcGIS自動化操控/src/arcgis_automation/requirement_intake.py#L50-L57)）
  第 57 行直接 `current_state = self._mcp_tools.read_state(job_id)`，無任何擴充。

### 缺口

1. **LLM 不知道磁碟上有哪些 .lyr/.lyrx 可用**：使用者可能在專案同目錄放了一份
   `roads.lyr`，但 LLM 看不到這個資訊，所以不會把它規劃進 `add_layer` 步驟。
2. **LLM 會自己編造路徑**：即使 prompt 勸阻，缺少具體「可用清單」作為錨點時，
   LLM 仍可能根據需求描述（「加一個道路圖層」）隨意猜一個路徑，然後在 adapter
   執行時報錯。
3. **沒有現成的工具函式可掃描 .lyr/.lyrx**：`arcpy_adapter_utils.py` 目前只有種子
   專案複製邏輯，沒有「找磁碟圖層資產」的工具；兩個 data_sources 模組裡的
   `_GDB_DIR_RE` 模式只處理 .gdb/.mdb/.accdb，沒管 .lyr/.lyrx 掃描。

## 設計決策

### 決定 1：在哪裡做掃描

**放在 `arcpy_adapter_utils.py`，新增 `find_layer_assets(project_path: str) -> list[str]`。**

理由：
- 這個工具是「純粹的檔案系統掃描」，跟 adapter 無關，不該綁在 Legacy 或 Pro adapter
  各自的 `read_state()` 裡（那樣會重複兩次相同的邏輯）。
- `arcpy_adapter_utils.py` 已經是兩個 adapter 共用的前置處理工具庫（目前已有
  `ensure_legacy_mxd_path`、`ensure_pro_aprx_path`），放這裡最符合既有架構。
- 這個函式會被兩個 adapter 的 `read_state()` 共用，避免散落到 `mcp_tools.py`
  （MCPTools 是 action-guard 層，不該懂掃描 .lyr 的細節）。

### 決定 2：掃描範圍

只掃**專案目錄及其直接子目錄**（不遞迴進更深的巢狀結構）。理由：
- .lyr/.lyrx 通常放在專案同目錄的 `data/` 或 `layers/` 資料夾裡，深度不會超過一層。
- 如果連根掃描會觸及使用者不希望被掃的目錄（`AppData`、系統資料夾等），
  可能產生大量無關結果，也會影響效能。
- 明確的範圍（專案同目錄 + 下一層）比「掃整個 drive」好理解，也容易在 unit test
  裡用 `tempfile.TemporaryDirectory` 模擬。

### 決定 3：欄位名稱與位置

在 `current_state` 裡新增欄位 `"disk_available_layers": [ str, ... ]`，值為
「相對於 `project_path` 所在目錄的絕對路徑」字串列表，每個字串指向一個現存的 .lyr 或 .lyrx 檔案。

例子：
```python
{
    "layers": ["roads", "buildings"],        # 這是現有的 arcpy 內部圖層
    "supported_actions": [...],
    "data_frames": [...],
    "disk_available_layers": [              # ★ 新欄位
        "C:\\\\Users\\\\Tong\\\\Project 2\\\\ArcGIS自動化操控\\\\sample.lyr",
        "C:\\\\Users\\\\Tong\\\\Project 2\\\\ArcGIS自動化操控\\\\data\\\\streets.lyrx",
    ],
}
```

注意：**用絕對路徑**。原因：
- LLM 規劃 `add_layer` 步驟時需要完整的 `data_path`，Relative path 還得再拼一次，
  不如直接用絕對路徑。
- `current_state` 會被 json.dumps 序列化後傳給 LLM，絕對路徑在 JSON 裡就是普通字串，
  沒有歧義。

### 決定 4：如何影響現有流程

在兩個 adapter 的 `read_state()` 最後 append 這個欄位：

```python
def read_state(self, project_path):
    ensure_legacy_mxd_path(self._arcpy, project_path)
    mxd = self._arcpy.mapping.MapDocument(project_path)
    ...
    result = { ... }   # 原有欄位
    result["disk_available_layers"] = find_layer_assets(project_path)
    return result
```

因為 `mcp_tools.read_state()` 直接把 adapter 的返回結果透傳出去，所以
`requirement_intake.plan_operations()` 不用改；LLM 的 prompt 也不用改 ——
它會自然看到這個新欄位，並據此規劃。

### 決定 5：不改變現有的 `layers` 欄位

現有的 `layers` 欄位保持原意（arcpy 已載入的內部圖層名稱）。
新增的 `disk_available_layers` 是額外資訊，不會覆蓋既有欄位。
兩者的差別：
- `layers` = 已經在 .mxd/.aprx 裡、arcpy 認得的圖層。
- `disk_available_layers` = 還沒載入、但磁碟上存在的 .lyr/.lyrx 檔案路徑。

## 影響檔案

| 檔案 | 修改內容 |
|------|---------|
| `src/arcgis_automation/adapters/arcpy_adapter_utils.py` | 新增 `find_layer_assets(project_path)` 函式 |
| `src/arcgis_automation/adapters/arcpy_legacy_adapter.py` | `read_state()` 回傳前 append `disk_available_layers` |
| `src/arcgis_automation/adapters/arcpy_pro_adapter.py` | `read_state()` 回傳前 append `disk_available_layers` |
| `tests/test_requirement_intake.py` | 新增測試：驗證 `disk_available_layers` 出現在 current_state |
| `tests/` 其他相關測試 | 若 mock 了 `read_state`，需同步補上該欄位避免 KeyError |

## 測試計畫

### Unit test（mock）

在 `tests/test_requirement_intake.py` 新增一個測試 case：

1. 建立一個 `tempfile.TemporaryDirectory`，裡面放兩個 .lyr 檔案：
   - `dir/sample.lyr`
   - `dir/data/sub.lyrx`
2. 建立一個假 Adapter，`read_state()` 回傳包含 `layers=["roads"]` +
   `disk_available_layers`（預期包含上面兩個絕對路徑）的字典。
3. 呼叫 `intake.plan_operations(job_id, requirement_spec)`，驗證：
   - 傳給 LLM 的 `current_state["disk_available_layers"]` 包含這兩個路徑。
   - `disk_available_layers` 不含 `sample.lyr` 的父目錄（只會列出檔案，不會列資料夾）。
   - 順序不重要（用 set 比較）。

### Integration test（真機，可選）

在 ArcMap 10.4 機器上：
1. 建立一個空白 .mxd，同目錄放 `roads.lyr`。
2. 呼叫 `real_flow_cli.py` 規劃一個「加上 roads 圖層」的需求。
3. 觀察 LLM 規劃出的 `operations` 序列：應出現 `{"action": "add_layer", "layer": "roads", "data_path": "C:\\...\\roads.lyr"}`，
   而不是亂猜一個路徑。

## 本機驗證步驟

本機沒有 ArcMap 授權，無法跑完整流程，但可做以下驗證：

1. **單測 `find_layer_assets`**：
   ```bash
   python -m pytest tests/test_requirement_intake.py -k disk_available -v
   ```
2. **確認兩個 adapter 的 `read_state` 都包含該欄位**：
   ```bash
   python -m pytest tests/test_adapter_read_state.py -v   # 若存在此檔
   ```
   或手動：
   ```python
   from arcgis_automation.adapters.arcpy_legacy_adapter import ArcPyLegacyAdapter
   from arcgis_automation.adapters.arcpy_adapter_utils import find_layer_assets
   import tempfile, os
   with tempfile.TemporaryDirectory() as d:
       open(os.path.join(d, "a.lyr"), "w").close()
       open(os.path.join(d, "b.lyrx"), "w").close()
       print(find_layer_assets(d))
       # 預期：[d + "/a.lyr", d + "/b.lyrx"]
   ```
3. **確認 mock 的 `read_state` 已補上欄位**：
   ```bash
   python -m pytest tests/test_requirement_intake.py -v
   ```

## 驗收標準

- [ ] `find_layer_assets(path)` 回傳「路徑下及直接子目錄中所有 .lyr/.lyrx 檔案的絕對路徑列表」，無重複。
- [ ] 目錄不存在時回傳空列表，不報錯。
- [ ] `ArcPyLegacyAdapter.read_state()` 回傳的 dict 包含 `"disk_available_layers"` 欄位。
- [ ] `ArcPyProAdapter.read_state()` 回傳的 dict 包含 `"disk_available_layers"` 欄位。
- [ ] 現有 unit test 全部通過（`python -m pytest tests/ -v`）。
- [ ] LLM prompt 不需修改（因為它會自動看到新欄位，現有警告文字仍然適用）。

## 範圍邊界

- **不涵蓋**：.shp/.kml 等其他資料格式的掃描（那是另一個需求，屬於資料來源解析範疇）。
- **不涵蓋**：遞迴掃描超過一層子目錄（若未來有深層組織需求，可另行擴充）。
- **不涵蓋**：修改 `_PLAN_SYSTEM_PROMPT`（新欄位的出現本身就是 prompt 的強化，不需要另外改 prompt）。
- **不涵蓋**：修改 `mcp_tools.py`（它只需透傳 adapter 的 read_state，不動邏輯）。
- **不涵蓋**：修改 `requirement_intake.py` 的 `plan_operations()`（因為 `current_state` 已透過 adapter 自動包含新欄位，caller 不需要動）。
