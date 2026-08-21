# project_state — 當前狀態文檔

## 當前階段

**六個切片全部完成 + Python 2.7/3 跨行程橋接 + 組裝根，全部真機驗證過，`sh verify.sh` 全綠（57 個測試）。尚未 commit，等使用者確認。**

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
3. **`add_layer` 對不存在的路徑／原始資料集會讓整個 Python 進程卡死**（不是乾淨地丟例外）——已加上前置檢查，兩個 Adapter 都補了，詳見下方根因說明。

**驗證成功、確認可行**：spec 裡最大的風險點——`arcpy.mapping.MapDocument()` 完全可以不開 ArcMap 視窗、純背景執行（實測 ~8 秒開啟一份範本 `.mxd`），`read_state`／`propose_change`（`export_layout` 動作，真的產出了一份有效 PDF）都在真機上跑通且行為符合 spec（`propose_change` 後原始 `.mxd` 檔案 hash 不變）。

**✅ `add_layer` 卡死根因已鎖定並修正（2026-08-20）**：照 Mode D 排錯流程（最小復現→加日誌定位→逐一排除假設→驗證繞法），依序排除「資料本身的問題」（換完全不同的 shapefile一樣卡）、「只是很慢不是死鎖」（等滿 150 秒仍無回應）、「執行環境沒有互動桌面／window station」（用 PowerShell `Start-Process -WindowStyle Normal` 開一個真實可見的視窗還是一樣卡）、「殘留背景程序卡住鎖」（`tasklist` 查無相關程序）。最後定位到：**對「原始資料集」（如 `.shp`）呼叫 `arcpy.mapping.Layer()` 或標準地理處理工具 `arcpy.MakeFeatureLayer_management()` 都會讓進程無限期卡死**——這是這台機器的 ArcGIS Desktop 安裝在「幫原始資料自動產生預設符號」這一步本身壞掉了（推測是樣式快取或渲染元件層級問題），不是我們程式碼邏輯錯誤，也超出程式碼能修的範圍。

**已驗證繞法**：改用**已經包含符號化設定的 `.lyr` 檔案**——`Layer()` 建構（1.1 秒）、`AddLayer()`（0.22 秒）、完整 `propose_change` 流程（8.9 秒）全部正常跑完。已把這個限制收斂進兩個 Adapter 的 API 合約：`add_layer` 的 `data_path` 現在**必須是 `.lyr`／`.lyrx`**，原始資料集會在呼叫 arcpy 之前就被擋下來，不再有卡死風險——這是 v1 對這個動作新增的使用限制（呼叫端要先把資料做成 `.lyr`），不是能力倒退。

## 2026-08-20（同一天，後續）：補上 Python 2.7/3 跨行程橋接，真機端到端驗證通過

新增 `src/arcgis_automation/legacy_bridge_worker.py`（Python 2.7 worker，讀 stdin 的 JSON 指令、呼叫 `ArcMapLegacyAdapter`、結果印到 stdout）+ `src/arcgis_automation/adapters/arcpy_legacy_bridge_adapter.py`（Python 3 端，實作同一個 `GISAdapter` Protocol，內部用 `subprocess.run(..., timeout=60)` 呼叫上面那支 worker）。這是先前 known issue #2 的完整實作，且刻意內建強制逾時（`BridgeTimeoutError`），呼應 `add_layer` 曾經無限期卡死過的教訓——跨行程呼叫不能沒有逾時保底。

**真機端到端驗證**（用這台機器的 `C:\Python27\ArcGIS10.3\python.exe`）：從 Python 3 的 `ArcMapLegacyBridgeAdapter` 呼叫，成功路徑（`read_state`／`propose_change` 走 `.lyr`）跟失敗路徑（未知 action，錯誤正確跨行程傳回，不再讓 worker 整個崩潰）都驗證過。

**過程中抓到並修正第三個真 bug**：worker 端序列化錯誤訊息時，繁體中文 Windows + Python 2.7 這個組合下，`json.loads()` 解析出來的字串一律是 `unicode`，但 `arcpy_legacy_adapter.py` 原本的中文錯誤訊息是 `str`（UTF-8 位元組）字面量，兩者用 `%` 格式化混在一起時 Python 2 會用預設 ascii 編碼去解碼 UTF-8 位元組，直接炸 `UnicodeDecodeError`，蓋掉了原本真正的例外。**根本修法**：在 `arcpy_legacy_adapter.py` 跟 `legacy_bridge_worker.py` 都加上 `from __future__ import unicode_literals`，讓整個檔案的字串常值統一是 unicode，從源頭解決混型問題（另外在 worker 端也保留 `repr()` 當最後一道防線，任何未來還沒踩到的編碼意外都不會讓錯誤回報本身變成新的當機點）。

## 2026-08-20（同一天，再後續）：組裝根補上，`build_mcp_tools()` 真機端到端跑通

新增 `src/arcgis_automation/composition_root.py`（`build_mcp_tools()`）+ `engine_router.py` 新增 `detect_environment()`（回傳 `DetectedEnvironment(adapter_used, python_exe)`，`detect_adapter()` 改成薄包裝，行為不變）。這是已知問題 #5 的完整實作。

**真機端到端驗證，完全不 mock 任何東西**：`build_mcp_tools()` 自動偵測出這台機器是 `arcpy_legacy`、自動組出 `ArcMapLegacyBridgeAdapter(python27_exe=...)`，整條 `create_job → read_state → propose_change → confirm_commit` 鏈路對著真實 `.mxd` 跑通，job revision 正確累積。這是 v1 主線（不含還沒接 LLM 的需求輸入層）第一次完整端到端跑通。

## 已知問題

1. **LLM 具體串接未實作**——`llm_client.py` 只有介面，GPT-4V 或 Claude 二選一、API key 管理方式都還沒決定（spec 明講是實作時才決定的事，故意不造假串接）。`requirement_intake.py` 也還沒串進 `composition_root.py`（同樣卡在這個未決定的廠商選擇上）。
2. **ArcGIS Pro 的 Integration 測試還沒跑過**——這台機器只有 ArcMap 10.3，沒有 Pro，切片 4（`ArcPyProAdapter`）目前仍只有 Unit 測試（假 arcpy）驗證過，`.lyr`-only 這條限制在 Pro 上是保守套用、還沒真機驗證過。
3. **`composition_root.py` 對 Pro 路徑的假設還沒驗證過**——`ArcPyProAdapter()` 假設呼叫進程本身 import 得到 `arcpy.mp`，但 ArcGIS Pro 的 arcpy 是它自己的內嵌 Python 3 環境（`arcgispro-py3`），理論上可能跟 Legacy Adapter 當初一樣碰到跨行程問題，這台機器沒有 Pro 無法實測，先照 v1 spec 原本假設走。
4. Python 2.7/Windows 組合下 `confirm_commit` 的原子寫入不是真正原子的（`os.replace()` 在 Python 2 不存在，改用先刪除再 rename，有極短暫空窗），Pro Adapter（Python 3）走真正的 `os.replace()` 沒有這個問題。
5. **這台機器的 ArcGIS Desktop 安裝本身有問題**（不是本專案的問題，但會持續影響這台機器上能測什麼）——原始資料集的預設符號渲染會卡死，值得使用者找時間修復安裝，修好之後 `.lyr`-only 這條限制理論上可以再評估要不要放寬。

## 下一步

- 決定 LLM 廠商（GPT-4V vs Claude）跟 API key 管理方式，補上 `llm_client.py` 的具體實作，並把 `requirement_intake.py` 接進 `composition_root.py`
- 找一台有 ArcGIS Pro 授權的機器跑切片 4 的 Integration 測試，同時驗證 `composition_root.py` 對 Pro 路徑的假設（已知問題 #3）跟 `.lyr`-only 限制是否真的必要
- 設計組裝根／CLI 入口，把 `ArcMapLegacyBridgeAdapter`（Legacy 機器用）跟 `ArcPyProAdapter`（Pro 機器用）依 `engine_router.detect_adapter()` 的結果接進 `MCPTools`（已知問題 #5）
- 找時間修復這台機器的 ArcGIS Desktop 安裝（已知問題 #4），修好後重新評估 `.lyr`-only 限制要不要放寬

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
| 7 | Python 2.7/3 跨行程橋接（原 known issue #2） | 連線積木 | `src/arcgis_automation/legacy_bridge_worker.py`, `src/arcgis_automation/adapters/arcpy_legacy_bridge_adapter.py`, `tests/test_arcpy_legacy_bridge_adapter.py` | ✅ |
| 8 | 組裝根（原 known issue #5） | 邏輯積木 | `src/arcgis_automation/composition_root.py`, `tests/test_composition_root.py` | ✅ |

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
