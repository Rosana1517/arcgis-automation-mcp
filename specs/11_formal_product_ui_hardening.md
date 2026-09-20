# SPEC 11 — 正式產品介面補強（CLI 參數驗證 + 錯誤分類）

## 目標

把 `real_flow_cli.py` 和 `real_flow_core.py` 的錯誤處理從「泛型 Exception 吞掉」
升級為「可觀測、可分類、可復原」的正式產品級介面。讓終端使用者（非開發者）
遇到的錯誤能看見具體原因，而不是只看到 traceback 或靜默失敗。

## 現況與缺口

### 現況

- `real_flow_core.py` 第 177 行：
  ```python
  except Exception as exc:
      log.error(f"步驟 {step_num} 失敗：{exc}")
      return {"success": False, ...}
  ```
  **bare except 吞掉所有異常**，包括 `KeyboardInterrupt`、`SystemExit` 等
  系統級例外，也因為沒有重傳 traceback 讓 debug 變困難。
- `real_flow_cli.py` 第 27-30 行的 argparse 定義只有 `--text` 和 `--image`，
  **沒有對 `project_path` 做任何前置驗證**（路徑是否存在、副檔名是否合法）。
  若 `project_path` 不存在的話，要等到 `read_state()` 裡 `ensure_legacy_mxd_path`
  才知道。
- GUI 的進度追蹤用 `STEP_MARKERS` 匹配 log 字串，**對錯誤步驟沒有細部狀態**
  （只知「失敗」，不知「為什麼失敗」）。
- `project_state.md` 的已知問題清單裡沒有提到這些，但這是 PRD v1.1 明確要求
  的「正式產品介面」需求。

### 缺口

1. **錯誤類別太粗**：`except Exception` 把所有錯誤（授權不足、路徑不存在、
   arcpy 內部錯誤、網路錯誤、LLM API 錯誤）混在一起，無法給使用者不同建議。
2. **CLI 入口沒有預驗證**：使用者傳了不存在的 `.mxd` 路徑，要到 halfway through
   才被發現，體驗差。
3. **GUI 不知道哪一步驟失敗**：`STEP_MARKERS` 只能追蹤到「哪個步驟」，
   但 failure 訊息只印 log，GUI 側讀不到結構化錯誤。
4. **缺少產品級錯誤分類**：應該有明確的錯誤類型，讓前端/CLI 能給出對應用戶提示。

## 設計決策

### 決定 1：建立一組明確的錯誤類別

在 `src/arcgis_automation/errors.py`（新檔案）裡定義錯誤類別層次：

```python
class ArcGISAutomationError(Exception):
    """所有本專案自訂錯誤的基底類別。"""

class FileNotFoundError(ArcGISAutomationError):
    """專案檔案或資料來源不存在。"""

class LicensingError(ArcGISAutomationError):
    """授權不足或找不到 license file。"""

class GeoprocessingError(ArcGISAutomationError):
    """arcpy GP 工具執行失敗（ERROR 000xxx）。"""

class LLMPlanningError(ArcGISAutomationError):
    """LLM 規劃失敗（API 錯誤或回應格式錯誤）。"""

class AdapterError(ArcGISAutomationError):
    """Adapter 內部錯誤（arcpy.mapping / arcpy.mp 層級）。"""
```

每個類別附帶 `message_key` 和 `user_hint`（給使用者的友善提示文字）。

### 決定 2：在 real_flow_core.py 裡分類處理

把第 177 行的 `except Exception` 拆成多個 `except` 子句，每種錯誤類別給不同
的 `step_result` 結構：

```python
try:
    result = _run_step(step, adapter, project_path)
except LicensingError as e:
    log.error(f"[授權] 步驟 {step_num} 失敗：{e}")
    return {"success": False, "error_type": "licensing", "error_msg": str(e)}
except FileNotFoundError as e:
    log.error(f"[檔案] 步驟 {step_num} 失敗：{e}")
    return {"success": False, "error_type": "file_not_found", "error_msg": str(e)}
except Exception as e:
    # 剩餘的泛型錯誤（保留作為安全網）
    log.exception(f"步驟 {step_num} 未知錯誤：{e}")
    return {"success": False, "error_type": "unknown", "error_msg": str(e)}
```

### 決定 3：CLI 入口加前置驗證

在 `real_flow_cli.py` 的 `main()` 裡，讀完 argparse 後立刻檢查：

1. `--project` 指定的路徑是否存在（若不存在，印出明確錯誤並 exit 1）。
2. 副檔名是否為 `.mxd` 或 `.aprx`（若不是，印出警告但不是錯誤，因為
   `ensure_legacy_mxd_path` / `ensure_pro_aprx_path` 可以自動建立空白專案）。
3. `--text` 或 `--image` 至少給一個（原有邏輯，保持）。

### 決定 4：GUI 錯誤訊息透傳

`real_flow_core.run_pipeline()` 的回傳值加上 `errors` 列表（每個 element
是 `{step, error_type, error_msg}`），讓 `real_flow_gui_main.py` 能把具體錯誤
顯示在 GUI 的日志區，而不只是顯示「失敗」。

### 決定 5：保留 backward compatibility

`step_result` 的形狀維持不變（`success`、`diff_summary` 等既有欄位），
只新增 `error_type` 和 `error_msg` 兩個 optional 欄位。現有 consumer
（`mcp_tools.py`、GUI）不會因為這兩個新欄位而崩潰。

## 影響檔案

| 檔案 | 變更 |
|------|------|
| （新）`src/arcgis_automation/errors.py` | 錯誤類別定義 |
| `src/arcgis_automation/real_flow_core.py` | 分類 catch 錯誤，回傳新增欄位 |
| `src/arcgis_automation/real_flow_cli.py` | 前置驗證 project_path |
| `src/arcgis_automation/gui_presets.py` | STEP_MARKERS 不須改；錯誤顯示邏輯可選擴充 |
| `src/arcgis_automation/real_flow_gui_main.py` | 讀取 error_type/error_msg 並顯示 |
| `tests/test_real_flow_core.py` | 新增錯誤分類測試 |

## 測試計畫

### Unit test

新增 `tests/test_error_hierarchy.py`：
- 驗證每個錯誤類別能正確 instantiate 且繼承自 `ArcGISAutomationError`。
- 驗證 `user_hint` 不為空。

新增 `tests/test_real_flow_error_classification.py`：
- Mock adapter，讓它在特定步驟拋 `LicensingError`。
- 驗證 `run_pipeline()` 回傳的 `error_type == "licensing"`。
- 同樣測試 `FileNotFoundError`、`GeoprocessingError`。
- 驗證 `except Exception` 安全網仍能攔截未預期的錯誤（不回傳 None）。

### CLI 入口驗證測試

- `test_real_flow_cli_validation.py`：用 `argparse` 的 `parse_known_args` mock
  不同的 `--project` 路徑，驗證：
  - 存在路徑 → pass-through。
  - 不存在路徑 → `SystemExit(1)` + 正確錯誤訊息。
  - 不存在的副檔名 → warning 但不 exit。

## 本機驗證步驟

1. 執行既有測試確認無 regression：
   ```bash
   python -m pytest tests/ -q
   ```
2. 執行新錯誤分類測試：
   ```bash
   python -m pytest tests/test_error_hierarchy.py tests/test_real_flow_error_classification.py -v
   ```
3. 手動測試 CLI 前置驗證：
   ```bash
   python real_flow_cli.py --project nonexistent.mxd --text "test"
   # 預期：exit 1，輸出錯誤訊息
   ```

## 驗收標準

- [ ] `errors.py` 的錯誤類別層次清晰，基底為 `ArcGISAutomationError`。
- [ ] `real_flow_core.run_pipeline()` 對已知錯誤類別回傳 `{error_type, error_msg}` 而非 generic Exception。
- [ ] `real_flow_cli.py` 在 `--project` 路徑不存在時 exit 1 並印出明確訊息。
- [ ] `real_flow_gui_main.py` 能把 `error_type` 和 `error_msg` 顯示在 GUI 上（而非只顯示 log）。
- [ ] 所有既有測試持續綠燈。
- [ ] 新測試 `test_error_hierarchy.py`、`test_real_flow_error_classification.py`、
      `test_real_flow_cli_validation.py` 全綠。

## 範圍邊界

- **不涵蓋**：修改 `mcp_tools.py` 的錯誤分類（它只是透傳，不改邏輯）。
- **不涵蓋**：修改 LLM prompt（錯誤訊息來自 adapter/Python 層，不是 LLM 產生）。
- **不涵蓋**：修改 `gui_presets.py` 的 STEP_MARKERS（只影響進度追蹤，不影響錯誤分類）。
- **不涵蓋**：修改 `arcpy_legacy_adapter.py` / `arcpy_pro_adapter.py` 的內部錯誤處理
  （它們目前只 raise，不 catch；catch 邏輯在 core 層，這是刻意設計）。
- **不涵蓋**：修改 `arcpy_legacy_bridge_adapter.py` 的跨行程錯誤處理（那是另一個獨立問題）。
