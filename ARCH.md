# ARCH — 架構決策文檔

## 1. 積木清單（本專案勾選）

### 入口層
- [x] 展示積木：CLI（`real_flow_cli.py`）＋ 網頁測控台（`gui-redesign/`）；原 tkinter GUI 已移除（D-ROADMAP-01）
- [x] MCP server：`arcmap_mcp_server`（stdio、10 tools、`ping`、`health_check` 已驗證；ArcMap 10.4.1 export、CSV staging 與 `.xls` worker 工作流已真機驗證；Pro、乾淨部署與完整 EXE workflow 仍未驗證）
- [ ] 排程積木：不需要

### 守門+調度層
- [x] 身份積木：**2026-08-25 新增**——離線機器碼綁定授權驗證（不是多使用者協作，每台機器仍是單機單使用者；授權以公司為單位採購，可對應多台機器）
- [x] 邏輯積木：Engine Router（環境偵測）+ MCP action-guard 分派邏輯

### 工具箱層
- [x] 連線積木：雲端多模態 LLM API（GPT-4V/Claude 二選一）、arcpy（Pro/Legacy 兩種）
- [ ] 爬蟲積木：不需要
- [x] AI 積木：需求分析、圖面解析、續改指令翻譯，皆走雲端多模態 LLM
- [ ] 通知積木：不需要
- [x] 記憶積木：SQLite（`~/.arcgis-automation/jobs.db`，**2026-08-25 新增寫入前自動備份**），ArcGIS 專案檔留在使用者工作目錄
- [ ] 檔案積木：預覽圖存暫存目錄，覆蓋式不累積

### 地基層（必選）
- [x] 版本控制積木：Git + `verify.sh` 質量閘門
- [x] 部署積木：v1 本機安裝執行，批量安裝包留待之後

## 2. 形態與邊界

- **形態**：Python 套件 + CLI/GUI + MCP stdio server，不是網頁或 SaaS；ArcMap 操作仍在本機完成。
- **運行位置**：本機（使用者的 Windows 機器，需已安裝 ArcGIS Pro 或 ArcMap）
- **定位**：v1 驗證核心流程可行性，非完整商業化產品

## 3. 邊界問題答案

- **用戶範圍**：每台機器單機單使用者，無併發需求；**2026-08-25 補充**：授權以公司為單位採購，可安裝在多台機器上，機器之間不互通、不共用狀態，仍是「多台各自獨立的單機單使用者」而非多人協作
- **數據歸屬**：Job 資料存本機 SQLite；ArcGIS 專案檔留在使用者自己的工作目錄，不搬進系統儲存區
- **認證和權限**：**2026-08-25 新增**——離線機器碼綁定授權驗證，啟動時檢查授權碼是否對應本機機器碼，不通過拒絕執行任何 ArcGIS 操作；不做線上驗證（不需要維運後端），代價是不能遠端撤銷或動態調整授權數量；不做多使用者角色權限（跟多人協作一樣，v1 範圍外）
- **支付**：不適用（授權碼如何產生/銷售是商業流程，不是這支程式的範圍）
- **隱私合規**：需求輸入（含範例圖）會送到雲端 LLM API，若圖面含敏感資訊需使用者自行評估（已在先前架構討論中明確告知）
- **性能上限**：v1 不追求速度，正確性優先；`propose_change`/`confirm_commit` 屬於秒級操作可接受
- **成本上限**：雲端 LLM API 按 token 計費，v1 無用量上限，之後視實際使用量評估
- **安全底線**：`confirm_commit` 前必須有對應且未過期的 `propose_change` 結果（action-guard），不允許 AI 繞過預覽直接寫入
- **可用性**：**2026-08-25 更新**——`jobs.db` 寫入前自動備份，損毀可從備份還原；Legacy Adapter 的 `.mxd` 寫入中途失敗會還原原檔（Pro Adapter 的 `os.replace()` 已是原子寫入）。仍不做完整災難復原（例如備份本身也可能損毀），只補最基本的「不會整組資料憑空消失」保障
- **第三方依賴**：雲端 LLM API（掛了會導致需求分析/續改翻譯功能不可用，ArcGIS 操作本身不受影響）、ArcGIS Pro / ArcMap（掛了對應 Adapter 不可用）
- **上線平台**：Windows（ArcGIS Pro / ArcMap 皆為 Windows 專屬）
- **維護方式**：目前為個人/團隊內部使用，非正式商業維護 SLA

## 4. 技術棧（鎖定，不因臨時建議就換）

| 層 | 選型 | 理由 |
|---|---|---|
| 執行環境 | Python 3.9+（ArcPy Pro Adapter）／Python 2.7（ArcMap Legacy Adapter，受限於 arcpy.mapping） | Legacy Adapter 綁定 ArcMap 內建直譯器，無法統一版本 |
| 資料庫 | SQLite | 單機輕量，不依賴額外服務，符合「不依賴複雜環境」目標 |
| 對外介面 | CLI/GUI + MCP stdio | CLI/GUI 提供人員操作；MCP server 提供 AI client 整合。MCP handshake 已驗證，完整 `.mxd` 工作流與乾淨安裝仍未完成 |
| LLM | 雲端多模態 API（GPT-4V 或 Claude，實作時二選一鎖定） | v1 明確排除 Ollama，避免額外 GPU/環境依賴 |
| 測試 | pytest | Python 生態標準選擇 |
| Lint/型別 | ruff + mypy（Python 3 部分；Python 2.7 的 Legacy Adapter 檔案排除在 mypy 掃描外） | 快速、標準 |
| 授權驗證 | 離線機器碼綁定（標準庫 `hashlib` + Windows 機器識別碼，不新增第三方套件） | 不需要維運伺服器，符合 v1「本機執行、零第三方依賴」的既有定位；代價是換機器要重新核發授權碼、無法遠端撤銷 |

## 5. 目錄結構和分層邏輯

```
ArcGIS自動化操控/
├── PRD.md
├── ARCH.md
├── project_state.md
├── arcgis-automation-v1-spec.md   ← 6 個 child issue 的詳細規格（既有檔案）
├── .env                            ← 真實 LLM API Key，不進 Git
├── .env.example                    ← 只寫變數名
├── .gitignore                      ← 含 .env、jobs.db、__pycache__ 等
├── verify.sh                       ← 質量閘門：lint → 型別 → 測試
├── pyproject.toml
├── src/
│   └── arcgis_automation/
│       ├── __init__.py
│       ├── jobs_store.py           ← Child Issue #1
│       ├── engine_router.py        ← Child Issue #2
│       ├── mcp_tools.py            ← Child Issue #3（MCP 工具 + dispatch）
│       ├── adapters/
│       │   ├── protocol.py         ← Child Issue #3（GISAdapter Protocol）
│       │   ├── arcpy_pro_adapter.py       ← Child Issue #4（Python 3）
│       │   └── arcpy_legacy_adapter.py    ← Child Issue #5（Python 2.7，獨立執行）
│       └── requirement_intake.py   ← Child Issue #6
└── tests/
    ├── test_jobs_store.py
    ├── test_engine_router.py
    ├── test_mcp_tools.py
    ├── test_arcpy_pro_adapter.py
    ├── test_arcpy_legacy_adapter.py
    └── test_requirement_intake.py
```

**分層原則**：`jobs_store.py` 只管持久化，不知道 arcpy 或 LLM 的存在；`mcp_tools.py` 只管 action-guard 流程與 dispatch，不直接呼叫 arcpy；實際的 arcpy 呼叫全部收斂在 `adapters/` 底下，且都透過 `protocol.py` 定義的介面對外一致。

⚠️ **已知文件落差**：上面這棵樹是 v1 剛開工時畫的，沒有跟著後續切片更新——實際上還有 `composition_root.py`、`llm_client.py`、`llm_clients/openai_compatible_client.py`、`legacy_bridge_worker.py`、`adapters/arcpy_legacy_bridge_adapter.py`、專案根目錄的 `real_flow_cli.py`/`real_flow_gui.py`/`real_flow_core.py` 等檔案沒畫進去。這是既有落差，不是這次新增的問題，之後有空要補畫整棵樹；這裡只補上 2026-08-25 這輪新決策會新增的檔案：

```
src/arcgis_automation/
├── licensing.py        ← 新增：離線機器碼綁定授權驗證
└── jobs_store.py        ← 既有檔案，這輪加寫入前備份方法，不是新檔案

tests/
├── test_licensing.py    ← 新增
└── test_jobs_store.py   ← 既有檔案，補備份/還原的測試案例
```

**原始資料集支援（`.shp`/`.kml`）尚未確定要新增哪些檔案**——這取決於技術驗證（spike）的結果：如果 `KMLToLayer` 這條路徑可行，可能只需要在既有 Adapter 的 `add_layer` 裡加一段轉換邏輯；如果需要更複雜的「先轉暫存 `.lyr` 再走現有流程」，可能會新增一支獨立的轉換模組。驗證完才補進這棵樹，不要在還沒驗證可行性之前就先畫架構圖騙自己已經想清楚了。

## 6. 核心模組劃分

| 模組 | 職責 | 邊界 |
|---|---|---|
| `jobs_store` | Job/Session 持久化（SQLite） | 不呼叫 arcpy、不呼叫 LLM |
| `engine_router` | 偵測機器環境，回傳 adapter_used | 只讀環境，不寫任何狀態 |
| `mcp_tools` | action-guard 流程、依 adapter_used dispatch | 不知道 arcpy 的具體 API，只認 `GISAdapter` Protocol |
| `adapters.protocol` | 定義 `GISAdapter` 介面 | 純介面定義，無實作 |
| `adapters.arcpy_pro_adapter` / `arcpy_legacy_adapter` | 實作 Protocol，呼叫真正的 arcpy | 各自獨立，互不匯入對方 |
| `requirement_intake` | 需求輸入、LLM 呼叫、job 建立/續改指令翻譯 | 呼叫 `jobs_store`、`engine_router`、`mcp_tools`，不直接碰 arcpy |
| `licensing`（新） | 啟動時驗證離線授權碼是否對應本機機器碼 | 純本機驗證，不呼叫網路；不知道 arcpy/LLM/jobs_store 的存在，是最早被呼叫、跟其他模組完全解耦的一道門檻 |

## 7. 數據模型設計

詳見 `arcgis-automation-v1-spec.md` Child Issue #1（`jobs`、`revisions`、`pending_changes` 三張表的完整 schema）。

## 8. 服務端 vs 客戶端邊界

不適用（無前後端分離架構，全部是本機執行的 Python 程式）。

## 9. 狀態管理方案

Job 狀態全部落在 SQLite（`jobs`、`revisions`、`pending_changes`），沒有記憶體內狀態需要跨呼叫共享——每次 MCP 工具呼叫都是無狀態函式，狀態透過 `job_id` 從資料庫讀寫。

## 10. API 設計（MCP 工具）

| 工具 | 用途 | 請求/回應格式 |
|---|---|---|
| `read_state(job_id)` | 讀取專案目前狀態 | 見 spec Child Issue #3 |
| `propose_change(job_id, change_spec)` | 產生預覽、不寫入 | 回傳 `{preview_path, diff_summary, change_token}` |
| `confirm_commit(job_id, change_token)` | 確認寫入 | 回傳 `{success, revision_id}` |

## 11. 檔案上限規則

- 單一檔案不超過 300 行，快到上限就拆出獨立檔案
- 掃描範圍為**整個專案根目錄下所有 `.py`**（`tests/test_file_size_limit.py` 以 `PROJECT_ROOT.rglob("*.py")` 機械化釘住）——刻意含根目錄與 `arcmap_mcp_server/`，避免「漏掃根目錄」類事故
- 具名排除集合（`EXCLUDED_DIR_NAMES`）：`venv`、`.venv*`、`__pycache__`、`.tmp`——排除者皆為非產品碼（虛擬環境、位元組碼快取、gitignore 的暫存腳本）；**未列進排除集合的 `.py` 一律受 300 行上限約束**，不因所在目錄而變相豁免（D-016：收窄掃描範圍＝放寬品質護欄）
- 超限檔不豁免、不移除測試：依 Migration Plan 排拆檔（D-014/D-016），先保持公開 API 與回歸測試

## 12. Deployment Notes

### 授權相依

| 功能 | 所需 ArcGIS 授權層級 | 備註 |
|------|---------------------|------|
| `polygon_to_point`（`FeatureToPoint`） | **ArcInfo（Advanced）** | 僅 Advanced 授權才可用；低授權機器會拋 ERROR 000865 |
| `buffer`、`clip`、`intersection` | ArcEditor / ArcInfo | 10.x 版本：Standard 以上 |
| 其他 GP action（`add_layer`、`kml_export`、`add_xy_table`、版面元素等） | ArcGIS Desktop（Any） | 無需 Advanced 授權 |

> **遷移注意事項**：若部署到無 ArcInfo 授權的機器，`polygon_to_point` 必須停用或換成替代方案（例如手動計算幾何質心）。

### 支援環境

| 環境 | Python 2.7 路徑 | 授權狀態 | 驗證日期 |
|------|----------------|----------|----------|
| ArcMap 10.4（正式授權） | `C:\Python27\ArcGIS10.4\python.exe` | ✅ Available（ArcInfo） | 2026-09-18 |

`engine_router.detect_environment()` 會自動偵測可用的 Python 2.7 路徑，優先選 10.4（授權正常）。

### Python 版本限制

- Worker 端：**Python 2.7**（ArcMap 自帶，`C:\Python27\ArcGIS*\python.exe`）
- 控制端：**Python 3.9+**（本機開發環境）
- Bridge adapter 負責兩者之間的 JSON 序列化通訊（UTF-8 編碼）

### Python 2.7 EOL 風險與遷移方案

> **警告**：Python 2.7 已於 2020 年 1 月 1 日結束官方支援（EOL）。
> ArcMap 10.x 綁定 Python 2.7，未來 Esri 若停止維護 ArcMap 或升級依賴，
> 此路徑將斷裂，無替代方案。

**現有緩解措施**：
- `arcpy_adapter_utils.py` 保持 Python 2/3 雙相容（無 f-string、用 `%` 格式化）。
- Bridge adapter 以 subprocess 隔離，不混用 Python 2/3 程式碼。
- 測試涵蓋 Python 2 語法檢查（`.py` 檔案不含 `f"` / `f'`）。

**遷移路徑（v2 規劃）**：
1. 目標平台：ArcGIS Pro（Python 3.8+），放棄 ArcMap。
2. 逐步取代 `_LEGACY_PYTHON_GLOBS` 中的 Python 2.7 路徑，改用 Pro 的 `arcgispro-py3` 環境。
3. 刪除 `arcpy_legacy_*` 相關 adapter 與 bridge worker，所有 arcpy 呼叫改走 Pro adapter。
4. 時間表：待 ArcMap 授權伺服器正式停服或 Esri 公告停止支援後啟動，預估 v2.0。
