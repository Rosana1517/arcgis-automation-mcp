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

## 已知問題

1. **LLM 具體串接未實作**——`llm_client.py` 只有介面，GPT-4V 或 Claude 二選一、API key 管理方式都還沒決定（spec 明講是實作時才決定的事，故意不造假串接）。要接的時候寫一個實作 `LLMClient` Protocol 的具體類別插進去即可，`requirement_intake.py` 不用改。
2. **Python 2.7/3 跨行程橋接未實作**——`ArcMapLegacyAdapter` 實際部署時要跑在 ArcMap 內建的 Python 2.7，跟 `MCPTools`（Python 3）不同直譯器，兩者之間需要 subprocess/JSON 這類跨行程橋接，這座橋原本六個 child issue 都沒涵蓋到，需要另開一個 issue 補上。
3. **Integration 測試尚未跑過**——所有測試目前都是 Unit 測試（用假的 arcpy/LLM），spec 裡標記「需要授權機器」的 Integration 測試（真正對著 ArcGIS Pro 的 `.aprx`、真正對著 ArcMap 10.3/10.4.1 的 `.mxd`）都還沒跑，需要在真實環境驗證。
4. Python 2.7/Windows 組合下 `confirm_commit` 的原子寫入不是真正原子的（`os.replace()` 在 Python 2 不存在，改用先刪除再 rename，有極短暫空窗），Pro Adapter（Python 3）走真正的 `os.replace()` 沒有這個問題。

## 下一步

- 找一台有 ArcGIS Pro 授權的機器跑切片 4 的 Integration 測試
- 找 ArcMap 10.3/10.4.1 機器跑切片 5 的 Integration 測試，同時驗證 spec 裡最大的風險點：`arcpy.mapping.MapDocument()` 能不能真的不開視窗跑
- 決定 LLM 廠商（GPT-4V vs Claude）跟 API key 管理方式，補上 `llm_client.py` 的具體實作
- 補上 Python 2.7/3 跨行程橋接的設計（已知問題 #2）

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
