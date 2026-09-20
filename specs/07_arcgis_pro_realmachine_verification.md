# SPEC 07 — ArcGIS Pro 真機驗證作業

## 目標

建立一支可攜的 Pro 真機驗證腳本，在有 ArcGIS Pro 授權的機器上執行時，
能端到端驗證 `ArcPyProAdapter`（read_state / propose_change / confirm_commit）
實際打到 `arcpy.mp` 且行為正確。本機開發機沒有 Pro 授權，所以這支腳本
目前無法自行執行；驗證目標是「只要 Pro 機器到位，可以立刻跑」。

## 現況與缺口

### 現況

- `tests/test_arcpy_pro_adapter.py` 與 `tests/test_arcpy_pro_adapter_add_layer_formats.py`
  用假 arcpy module 做 unit test（全部已通過），**只驗證了 dispatch 與流程邏輯，
  沒驗證過任何一個 Pro 的 arcpy.mp 真實行為**。
- `arcpy_pro_adapter.py` 第 5-8 行已明記：「⚠️ 已知限制：本檔案的邏輯只能用注入的假
  arcpy module 做 Unit 測試（本機沒有 ArcGIS Pro 授權）」——承認這裡缺真機證據。
- `arcpy_adapter_utils.ensure_pro_aprx_path()` 第 130-135 行也明記：「本機沒有
  ArcGIS Pro 授權可驗證，這個假設尚未在真機上實測過」。
- `composition_root.py` 第 7-12 行有已知限制註解：Pro 走 in-process 的假設
  「等 Pro 機器時要重新檢查這個假設成不成立」。
- 對照 ArcMap 已有 `realmachine_check_bridge.py`（跨行程橋接器真機檢查），
  **Pro 沒有對應的對稱腳本**。

### 缺口

1. **完全缺乏 Pro 真機驗證入口**：任何 Pro 相關的 bug（arcpy.mp 的自動儲存、
   saveACopy 的行為、listLayouts() 的空 list、spatialReference 物件形狀等）
   都只能在 unit test 裡靠 mock 來猜，無法確認。
2. **不知道 in-process 假設是否成立**：Pro 的 `arcpy.mp` 需要自己的 Python
   環境（`arcgispro-py3`），而本專案的主體是用 Python 3.9，兩者是同一直譯器
   還是不一樣，目前未知。若用不同的直譯器，in-process import 會失敗，
   需要改成 bridge 模式。
3. **`ensure_pro_aprx_path` 的空白專案自動建立行為未驗證**：Pro 的
   `ArcGISProject("NEW")` 是否能正常生成空白專案、能否順利 `saveACopy`，
   未確認。

## 設計決策

### 決定 1：驗證腳本定位

**新建 `realmachine_check_pro.py`，放在專案根目錄（與 `realmachine_check_bridge.py`
並列），風格一致**。

理由：
- 沿用現有命名慣例與放置位置，方便使用者一眼找到。
- 同樣不加 `test_` 前綴（避免被 pytest 收集到，因為它會在 import 時真的 import
  arcpy.mp，可能因授權缺失而炸掉）。
- 執行方式一致：直接 `python realmachine_check_pro.py`。

### 決定 2：驗證內容

仿照 `realmachine_check_bridge.py`，但至少涵蓋以下五個動作：

1. **環境偵測**：`engine_router.detect_environment()` 在 Pro 機器上要回傳
   `ADAPTER_ARCPY_PRO` + 正確的 python_exe。
2. **read_state**：對一個空的 `.aprx`（或現存的測試 .aprx）跑 `read_state()`，
   驗證回傳格式（`layers`、`layouts`、`supported_actions`、`spatial_reference`、
   `layer_spatial_references`）。
3. **add_layer（.lyrx）**：讀入一個現存的 `.lyrx` 檔案，驗證 `propose_change` +
   `confirm_commit` 流程。
4. **export_layout**：在含版面的 .aprx 上匯出 PNG，確認輸出檔案存在。
5. **空白專案自動建立**：把一個不存在的 `.aprx` 路徑餵進 `read_state()`，
   驗證 `ensure_pro_aprx_path` 自動建出一份空白專案（這個動作特別重要，
   因為它是後續所有操作的基礎）。

### 決定 3：授權與路徑偵測

- 用 `engine_router.detect_environment()` 找 python.exe，若回傳的 `adapter_used`
  不是 `ADAPTER_ARCPY_PRO`，直接 exit 1 並印出「這台機器沒有可用的 ArcGIS Pro，
  請確認 Pro 已安裝且授權有效」的提示。
- 不寫死 Pro 路徑（`C:\Program Files\ArcGIS\Pro\...`），完全依賴 `detect_environment()`。
- `.aprx` 測試素材：優先用 `%TEMP%\test_project.aprx`（若存在），否則退回 repo
  內附的 `test_project.aprx`；若都沒有，則讓 `ensure_pro_aprx_path` 自動建立
  一個（用 `tempfile.mktemp(suffix=".aprx")`）。

### 決定 4：輸出格式

跟 `realmachine_check_bridge.py` 一樣，用 json.dumps 印到 stdout，每步結果包
在 `{step, status, detail}` 物件裡，方便後續解析或手動檢查。

## 影響檔案

| 檔案 | 變更 |
|------|------|
| （新）`realmachine_check_pro.py` | 主驗證腳本，端到端測試 Pro adapter |
| `tests/` 其他測試 | 無（此為真機腳本，不影響 unit test） |

若真機驗證發現 bug：
| 檔案 | 可能的修補方向 |
|------|--------------|
| `src/arcgis_automation/adapters/arcpy_pro_adapter.py` | read_state / propose_change / confirm_commit 的 arcpy.mp 呼叫 |
| `src/arcgis_automation/adapters/arcpy_adapter_utils.py` | ensure_pro_aprx_path 的空白專案建立行為 |
| `src/arcgis_automation/composition_root.py` | in-process vs bridge 的決策（若 Pro 的 arcpy 跟主體 Python 不同環境） |
| `src/arcgis_automation/engine_router.py` | Pro python.exe 的 glob 或 registry 偵測 |

## 測試計畫

### 前置檢查（不觸發 arcpy）

```bash
python realmachine_check_pro.py --dry-run
```

只跑環境偵測，印出找到的 python_exe 與 adapter，不 import arcpy.mp。
若 `adapter_used != ADAPTER_ARCPY_PRO`，exit 1。

### 正式驗證

```bash
python realmachine_check_pro.py
```

完整跑五個驗證動作，每步印 JSON 結果。exit code：全部通過 0，任一失敗 1。

### 手動復現（若有問題）

遇到失敗時，把對應步驟拆解成獨立 Python 指令在 Pro Python 裡跑：
```python
# 在 arcgispro-py3 環境下
import arcpy.mp
p = arcpy.mp.ArcGISProject(r"C:\path\to\test.aprx")
print(p.listMaps()[0].listLayers())
```

## 本機驗證步驟

本機沒有 Pro 授權，無法跑完整驗證，但可做以下檢查：

1. **確認腳本能 import 不炸**：
   ```bash
   python -c "import realmachine_check_pro"  # 應 exit 0，但 detect_environment 回傳非 PRO 時應 exit 1
   ```
2. **確認 `detect_environment` 在 Pro 機器上能找到 python.exe**：
   用 `--dry-run` 或單獨執行路由偵測部分。
3. **mock 層確認**：確認 `tests/test_arcpy_pro_adapter.py` 持續全綠（代表
   unit test 沒被破壞）。

## 驗收標準

- [ ] `realmachine_check_pro.py` 能在有 Pro 授權的機器上順利執行（end-to-end）。
- [ ] 環境偵測回傳的 `adapter_used == ADAPTER_ARCPY_PRO`。
- [ ] `read_state()` 回傳的 dict 包含所有預期欄位，格式正確。
- [ ] `add_layer` 流程（propose_change + confirm_commit）能把圖層載入 .aprx。
- [ ] `export_layout` 輸出 PNG 檔案且非空。
- [ ] 空白專案自動建立（`ensure_pro_aprx_path`）在 Pro 真機上產生合法的 .aprx。
- [ ] 腳本 exit code 0。
- [ ] 若任何步驟失敗，stderr 印出足夠的診斷訊息（錯誤類型 + 原始 traceback）。

## 範圍邊界

- **不涵蓋**：Pro 的 bridge 模式（若發現 in-process 假設不成立，另行處理，見 SPEC 11 的「架構債」）。
- **不涵蓋**：MCP server 的 Pro 端（`arcmap_mcp_server` 目前只支援 Legacy，Pro 端是未來擴充）。
- **不涵蓋**：Pro 的 GP tool 驗證（buffer/clip/intersection 等）——這些是另一份独立的驗證。
- **不涵蓋**：修改 `composition_root.py` 的 in-process 假設（先驗證再決定是否改）。
- **不涵蓋**：修改 `engine_router.py` 的 Pro 偵測 glob（除非真機跑出錯才改）。
