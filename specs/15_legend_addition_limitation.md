# 實作 SPEC 15 — 新增圖例元素限制回報（`add_legend` unsupported）

**建立日期**：2026-09-19
**優先序**：3（低）
**對應手冊頁碼**：第 42–47 頁 Step 11 Legend Wizard
**性質**：限制回報 SPEC（不實作新功能，而是明確回報 arcpy.mapping 的根本限制，讓 LLM 知道無法自動化）

---

## 1. 目標

在 LLM 規劃作業流程時，若它嘗試呼叫 `add_legend` action（手冊第 42–47 頁的 Legend Wizard），系統必須**明確回報這個操作在 arcpy.mapping 中不可行**，而不只是靜默失敗或返回空結果。透過 `unsupported_options=["arcpy_mapping_no_add_legend"]` 機制，讓 plan_operations 的 LLM prompt 收到可解析的訊號，進而建議使用者手動在 ArcMap 裡操作。

## 2. 現況與缺口

### 現有程式碼位置

| 檔案 | 角色 |
|---|---|
| [arcpy_legacy_geoprocessing.py](file:///c:/Users/Tong/Desktop%202/ArcGIS自動化操控/src/arcgis_automation/adapters/arcpy_legacy_geoprocessing.py:L160-L239) | 已有 `_set_legend` 函式，但只處理「調整既有圖例」，沒有 `add_legend`；註解中已記載「arcpy.mapping 無法新增版面元素」（見第 168 行附近） |
| [arcpy_legacy_adapter.py](file:///c:/Users/Tong/Desktop%202/ArcGIS自動化操控/src/arcgis_automation/adapters/arcpy_legacy_adapter.py) | `_SUPPORTED_ACTIONS` 目前只有 `set_legend`，沒有 `add_legend` |
| [gui_presets.py](file:///c:/Users/Tong/Desktop%202/ArcGIS自動化操控/src/arcgis_automation/gui_presets.py:L99-L111) | `layout_elements` 任務卡片已明確寫「無法新增」的警告（第 103 行註解） |
| [arcpy_pro_adapter.py](file:///c:/Users/Tong/Desktop%202/ArcGIS自動化操控/src/arcgis_automation/adapters/arcpy_pro_adapter.py) | Pro 本來就沒有 `set_legend`（arcpy.mp 也沒有 AddLegend），`_SUPPORTED_ACTIONS` 不含任何圖例 action |

### 缺口詳情

1. **沒有 `add_legend` action**：目前 `_SUPPORTED_ACTIONS` 只有 `set_legend`（調整既有），沒有 `add_legend`。
2. **LLM 仍可能嘗試規劃**：如果 LLM 看到手冊第 42–47 頁的 Legend Wizard 說明，它可能認為可以自動化，於是規劃 `add_legend`。這個 action 若不在 `_SUPPORTED_ACTIONS` 裡，會被 `UnsupportedActionError` 擋下，但訊息是泛指的「不在支援範圍內」，**沒有告訴使用者根本原因**（arcpy.mapping 不能加圖例）。
3. **Pro 端同理**：arcpy.mp 的 `AddElement` 雖然存在，但沒有「AddLegend」這個 mapsurround 類型——arcpy.mp 也做不到。

## 3. 設計決策

### 3.1 Action 名稱與參數契約

**`add_legend`**（Legacy 與 Pro 都存在，但都回報 unsupported）：

```python
{
    "action": "add_legend",
    "map_surround_name": "Legend 1",              # 可選，期望的圖例名稱
    "element_type": "LEGEND_ELEMENT",             # 固定值
    # 以下參數即使提供了也完全無效，會列入 unsupported_options
    "x": 0.5,
    "y": 4.0,
    "width": 2.0,
    "height": 3.0,
}
```

### 3.2 回報機制

**Legacy 端**：在 `_apply_change` 中，當 action 為 `add_legend` 時，不回傳 `unsupported_options`，而是直接拋出自訂例外 `NoAddLegendError`（或回傳帶有 `unsupported_options` 的結果）。

**決策：直接回傳 unsupported_options，不走例外。**

理由：`propose_change` 的設計是「部分失敗就回報 unsupported_options，不 raise」。若 raise `UnsupportedActionError`，整個流程會中斷，使用者看不到任何說明。改成回傳結構化結果，讓 MCP tools 層能把訊息傳給 LLM 和使用者。

```python
# 在 arcpy_legacy_adapter.py 的 _apply_change 中
if action == "add_legend":
    return {
        "summary": "",
        "unsupported_options": ["arcpy_mapping_no_add_legend"],
    }
```

但這不符合現有的 `propose_change` 行為模式——現有的 `set_legend` 找不到時也是回傳 `unsupported_options: ["legend_not_found_in_layout"]`，所以 `add_legend` 用同樣的模式是對齊的。

**Pro 端**：arcpy.mp 的 `AddElement` 根本沒有 `LEGEND_ELEMENT` 類型，所以 `add_legend` 一律回報 unsupported。

### 3.3 `unsupported_options` 的訊息內容

`unsupported_options` 是一個字串清單，本 SPEC 固定為：

```python
["arcpy_mapping_no_add_legend"]
```

這個 token 會出現在 `project_state.md` 或 LLM prompt 的說明中，讓 LLM 知道：
> 「ArcMap 的 arcpy.mapping 無法透過程式新增圖例元素（只有 set_legend 能調整既有圖例）。請告知使用者：需在 ArcMap 版面配置中手動插入圖例（插入 → 圖例）。」

### 3.4 Pro 端的處理

Pro 端沒有 `set_legend` action（`_SUPPORTED_ACTIONS` 不含任何 legend action），所以 `add_legend` 在 Pro 中也應該回報 unsupported，token 相同：`["arcpy_mapping_no_add_legend"]`。

## 4. 影響檔案

| 檔案 | 變更類型 |
|---|---|
| [arcpy_legacy_adapter.py](file:///c:/Users/Tong/Desktop%202/ArcGIS自動化操控/src/arcgis_automation/adapters/arcpy_legacy_adapter.py) | `_SUPPORTED_ACTIONS` 加入 `"add_legend"`；`_apply_change` 加入 `add_legend` 分支，回傳 unsupported |
| [arcpy_pro_adapter.py](file:///c:/Users/Tong/Desktop%202/ArcGIS自動化操控/src/arcgis_automation/adapters/arcpy_pro_adapter.py) | `_SUPPORTED_ACTIONS` 加入 `"add_legend"`；`_apply_change` 加入分派分支 |
| [gui_presets.py](file:///c:/Users/Tong/Desktop%202/ArcGIS自動化操控/src/arcgis_automation/gui_presets.py) | 可選：在 `TASK_FIELDS` 或 HELP_TEXTS 中補充說明 |
| `tests/test_arcpy_legacy_adapter.py` | 新增 `add_legend` 回報 unsupported 的測試 |
| `tests/test_arcpy_pro_adapter.py` | 同上 Pro 端測試 |

## 5. 實作計畫

1. **Legacy**：在 `arcpy_legacy_adapter.py` 的 `_SUPPORTED_ACTIONS` 加入 `"add_legend"`，在 `_apply_change` 中加入：
   ```python
   if action == "add_legend":
       return {"summary": "", "unsupported_options": ["arcpy_mapping_no_add_legend"]}
   ```
2. **Pro**：在 `arcpy_pro_adapter.py` 的 `_SUPPORTED_ACTIONS` 加入 `"add_legend"`，在 `_apply_change` 中加入相同分支。
3. **測試**：兩邊各加一個 mock 測試，確認 `propose_change` 回傳 `unsupported_options=["arcpy_mapping_no_add_legend"]`。
4. **文件**：在 `project_state.md` 紀錄這個限制的認知，避免之後有人誤以為可以實作。

## 6. 驗收標準

- [ ] `add_legend` 在 Legacy 的 `_SUPPORTED_ACTIONS` 中存在（read_state 可發現）
- [ ] `add_legend` 在 Pro 的 `_SUPPORTED_ACTIONS` 中存在
- [ ] `propose_change` 呼叫 `add_legend` 後，回傳 `unsupported_options=["arcpy_mapping_no_add_legend"]`、`success=False`
- [ ] `confirm_commit` 呼叫 `add_legend` 後，回傳 `unsupported_options=["arcpy_mapping_no_add_legend"]`、`success=False`（不執行任何寫入）
- [ ] Legacy 測試：mock 環境下 `propose_change` 回傳正確 unsupported_options
- [ ] Pro 測試：同上
- [ ] `pytest` 全綠，`ruff` lint 過

## 7. 範圍邊界（不做）

- **不實作 `add_legend` 的替代方案**（如透過 arcpy 操作 .mxd XML 來手動注入圖例元素）——這需要解析 .mxd 的 XML 格式，複雜度高且脆弱，不在 v1 範圍內。
- **不實作 `add_north_arrow` / `add_scale_bar`**——原因相同，arcpy.mapping 不支援新增任何 mapsurround 元素。
- **不在 Pro 端實作任何 workaround**——arcpy.mp 的 CIM（Cartographic Information Model）雖然允許某些版面操作，但「新增圖例」這個動作仍然沒有對齊的 API，不在本 SPEC 範圍。
- **不改動既有 `set_legend` 的行為**——調整既有圖例的功能維持不變。
