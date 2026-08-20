# project_state — 當前狀態文檔

## 當前階段

**六個切片全部完成，`sh verify.sh` 全綠（38 個測試）。尚未 commit，等使用者確認。**

已完成：
- PRD.md / ARCH.md / project_state.md 建立
- 專案地基設定（git init、.gitignore、verify.sh、pre-commit hook、pyproject.toml、300 行檔案上限自動掃描測試）
- 切片 1：`src/arcgis_automation/jobs_store.py`（`JobsStore`：6 個 API），9 個測試
  - senior-dev review 修正：SQLite 連線洩漏，改用 `_transaction()` + `contextlib.closing`
- 切片 2：`src/arcgis_automation/engine_router.py`（`detect_adapter()` + `AdapterNotFoundError`），4 個測試
- 切片 3：`src/arcgis_automation/adapters/protocol.py`（`GISAdapter` Protocol）、`src/arcgis_automation/mcp_tools.py`（`MCPTools` + 4 個例外型別 + 15 分鐘 TTL），7 個測試，只靠 mock Adapter 驗證
  - 順手把 `jobs_store.record_revision` 改成回傳 `revision_id`（`confirm_commit` 需要）
- 切片 4：`src/arcgis_automation/adapters/arcpy_pro_adapter.py`（`ArcPyProAdapter`，支援 add_layer/set_symbology/set_label/export_layout），7 個測試
  - 紅燈抓到真 bug：`_apply_change` 對 `export_layout` 這種不需要 `layer` 欄位的 action，原本還是無條件先找 layer，導致 KeyError；已修成依 action 分流
- 切片 5：`src/arcgis_automation/adapters/arcpy_legacy_adapter.py`（`ArcMapLegacyAdapter`，Python 2/3 相容語法），7 個測試
  - set_symbology 統一成整包失敗＋回傳 unsupported_options 清單（跟 Pro Adapter 同一套「不能靜默降級」原則）
- 切片 6：`src/arcgis_automation/llm_client.py`（`LLMClient` Protocol，故意不含具體實作）、`src/arcgis_automation/requirement_intake.py`（`RequirementIntake`：analyze_requirement/start_new_job/translate_revision），4 個測試

## 2026-08-20：在使用者真實 ArcMap 10.3 機器上實測，抓到並修正兩個真 bug，發現一個未解決風險

這台機器裝的是 ArcMap 10.3（`C:\Python27\ArcGIS10.3\python.exe`，`arcpy.ProductInfo() = 'ArcInfo'`，授權有效）。用它實測 spec 裡標記「需要授權機器才能驗」的項目：

**已修正**：
1. **Engine Router 在純 ArcMap 機器上必然誤判為「沒有 ArcGIS」**——原本的 `detect_adapter()` 假設自己正跑在裝了對的 arcpy 的那個直譯器裡，但 ArcMap 的 arcpy 只存在於它自帶的 Python 2.7，本專案主體是 Python 3，兩者是不同進程，Python 3 天生 import 不到。改成用 subprocess 探測候選直譯器（`_discover_python_candidates()` 找 `C:\Python27\ArcGIS*\python.exe` 這類路徑），在這台真機上實測 `detect_adapter()` 現在能正確回傳 `'arcpy_legacy'`。
2. **`confirm_commit` 對已開啟的 `.mxd` 做覆蓋寫入時噴 `WindowsError: 檔案正由另一個程式使用`**——`arcpy.mapping.MapDocument()` 開著的期間會一直鎖住來源檔案，沒有先 `del mxd` 釋放就想 `os.remove()` 同一個路徑，一定失敗。已修正，並在真機上重新驗證 `confirm_commit` 能正確覆蓋原檔且檔案內容真的改變。
3. **`add_layer` 對不存在的路徑會讓整個 Python 進程卡死**（不是乾淨地丟例外）——已加上 `os.path.exists()` 前置檢查，兩個 Adapter 都補了。

**驗證成功、確認可行**：spec 裡最大的風險點——`arcpy.mapping.MapDocument()` 完全可以不開 ArcMap 視窗、純背景執行（實測 ~8 秒開啟一份範本 `.mxd`），`read_state`／`propose_change`（`export_layout` 動作，真的產出了一份有效 PDF）都在真機上跑通且行為符合 spec（`propose_change` 後原始 `.mxd` 檔案 hash 不變）。

**⚠️ 新發現、尚未解決的風險**：`add_layer` 動作即使給一個**真實存在**的 shapefile（`ArcGlobeData\continent.shp`），呼叫 `arcpy.mapping.AddLayer()` 還是在真機上卡死超過 60 秒（用 `timeout` 強制終止，程序沒有殘留、授權有釋放）。代表「檔案存不存在」不是唯一的卡死成因，`AddLayer` 這個 API 本身在某些條件下（推測跟資料框沒有既定的空間參考系統有關，但沒有再深入根查）會卡住等待一個不會出現的對話框。**這個問題還沒解決**——目前的因應方式只擋掉了「路徑不存在」這一種已知觸發條件，`add_layer` 整體還不能視為在 Legacy Adapter 上可靠。

## 已知問題

1. **LLM 具體串接未實作**——`llm_client.py` 只有介面，GPT-4V 或 Claude 二選一、API key 管理方式都還沒決定（spec 明講是實作時才決定的事，故意不造假串接）。
2. **Python 2.7/3 跨行程橋接未實作**——`ArcMapLegacyAdapter` 實際部署時要跑在 Python 2.7，跟 `MCPTools`（Python 3）不同直譯器，需要 subprocess/JSON 橋接，且**這座橋必須內建逾時機制**（見上面新發現的風險，`add_layer` 可能無限期卡住，跨行程呼叫不能沒有 timeout）。
3. **`add_layer` 在 Legacy Adapter 上有未解的卡死風險**（上面新發現，2026-08-20）——已知會在「路徑不存在」時卡死並已修正防呆，但即使路徑存在也還是卡死過一次，根因未查清楚，v1 如果要用 `add_layer`，必須先在生產環境的呼叫層包上 process-level timeout（不能只靠 Python 內的例外處理，因為問題本身就是「卡住不回應」不是「丟例外」）。
4. **ArcGIS Pro 的 Integration 測試還沒跑過**——這台機器只有 ArcMap 10.3，沒有 Pro，切片 4（`ArcPyProAdapter`）目前仍只有 Unit 測試（假 arcpy）驗證過，`add_layer` 的同款卡死風險在 Pro 上是否存在也還不知道（已對稱補了同款 `os.path.exists` 防呆，但沒有真機驗證過）。
5. Python 2.7/Windows 組合下 `confirm_commit` 的原子寫入不是真正原子的（`os.replace()` 在 Python 2 不存在，改用先刪除再 rename，有極短暫空窗），Pro Adapter（Python 3）走真正的 `os.replace()` 沒有這個問題。

## 下一步

- **優先**：查清楚 `add_layer` 卡死的真正根因（懷疑跟資料框空間參考系統有關），或者先不管根因、直接在跨行程橋接層加上強制 timeout 當保底（已知問題 #2、#3 一起解）
- 找一台有 ArcGIS Pro 授權的機器跑切片 4 的 Integration 測試，同時驗證 `add_layer` 在 Pro 上會不會有一樣的卡死問題
- 決定 LLM 廠商（GPT-4V vs Claude）跟 API key 管理方式，補上 `llm_client.py` 的具體實作
- 補上 Python 2.7/3 跨行程橋接的設計（已知問題 #2），設計時把 timeout 機制當成一開始就要有的必要條件，不是事後補丁

---

## 切片計劃（全部，對應 arcgis-automation-v1-spec.md 六個 child issue）

| # | 切片 | 涉及積木 | 涉及檔案 | 狀態 |
|---|---|---|---|---|
| 1 | Job/Session 資料模型 | 記憶積木 | `src/arcgis_automation/jobs_store.py`, `tests/test_jobs_store.py` | ✅ |
| 2 | Engine Router | 邏輯積木 | `src/arcgis_automation/engine_router.py`, `tests/test_engine_router.py` | ✅ |
| 3 | MCP action-guard 介面 + Adapter Protocol | 邏輯積木 | `src/arcgis_automation/mcp_tools.py`, `src/arcgis_automation/adapters/protocol.py`, `tests/test_mcp_tools.py` | ✅ |
| 4 | ArcPy Adapter（Pro） | 連線積木 | `src/arcgis_automation/adapters/arcpy_pro_adapter.py`, `tests/test_arcpy_pro_adapter.py` | ✅ |
| 5 | Legacy ArcMap Adapter | 連線積木 | `src/arcgis_automation/adapters/arcpy_legacy_adapter.py`, `tests/test_arcpy_legacy_adapter.py` | ✅ |
| 6 | 需求輸入層 | AI 積木 | `src/arcgis_automation/requirement_intake.py`, `tests/test_requirement_intake.py` | ✅ |

---

## 每次開新對話，第一條訊息這樣說：

```
先讀項目根目錄的 PRD.md、ARCH.md、project_state.md，了解當前狀態，然後我們來做「具體任務」
```

## 每個切片完成後，按順序執行：

1. 手動跑一遍，對照 PRD 驗收清單逐條檢查
2. 跑 lint（ruff），修掉代碼規範問題
3. 跑型別檢查（mypy）
4. 跑測試（pytest）
5. 更新本文件（三件事）
6. git commit，寫清楚這次提交做了什麼
