# ARCH — 架構決策文檔

## 1. 積木清單（本專案勾選）

### 入口層
- [x] 展示積木：CLI / MCP client（接在 Claude Desktop、Claude Code 這類既有 MCP client 上，v1 不自建前端）
- [ ] 排程積木：不需要

### 守門+調度層
- [ ] 身份積木：v1 單機單使用者，跳過
- [x] 邏輯積木：Engine Router（環境偵測）+ MCP action-guard 分派邏輯

### 工具箱層
- [x] 連線積木：雲端多模態 LLM API（GPT-4V/Claude 二選一）、arcpy（Pro/Legacy 兩種）
- [ ] 爬蟲積木：不需要
- [x] AI 積木：需求分析、圖面解析、續改指令翻譯，皆走雲端多模態 LLM
- [ ] 通知積木：不需要
- [x] 記憶積木：SQLite（`~/.arcgis-automation/jobs.db`），ArcGIS 專案檔留在使用者工作目錄
- [ ] 檔案積木：預覽圖存暫存目錄，覆蓋式不累積

### 地基層（必選）
- [x] 版本控制積木：Git + `verify.sh` 質量閘門
- [x] 部署積木：v1 本機安裝執行，批量安裝包留待之後

## 2. 形態與邊界

- **形態**：Python 套件 + MCP Server（stdio），不是網頁或桌面 App
- **運行位置**：本機（使用者的 Windows 機器，需已安裝 ArcGIS Pro 或 ArcMap）
- **定位**：v1 驗證核心流程可行性，非完整商業化產品

## 3. 邊界問題答案

- **用戶範圍**：v1 單機單使用者，無併發需求
- **數據歸屬**：Job 資料存本機 SQLite；ArcGIS 專案檔留在使用者自己的工作目錄，不搬進系統儲存區
- **認證和權限**：v1 不做
- **支付**：不適用
- **隱私合規**：需求輸入（含範例圖）會送到雲端 LLM API，若圖面含敏感資訊需使用者自行評估（已在先前架構討論中明確告知）
- **性能上限**：v1 不追求速度，正確性優先；`propose_change`/`confirm_commit` 屬於秒級操作可接受
- **成本上限**：雲端 LLM API 按 token 計費，v1 無用量上限，之後視實際使用量評估
- **安全底線**：`confirm_commit` 前必須有對應且未過期的 `propose_change` 結果（action-guard），不允許 AI 繞過預覽直接寫入
- **可用性**：v1 不做備份/容錯，`jobs.db` 損毀需使用者自行處理（風險已知，v1 可接受）
- **第三方依賴**：雲端 LLM API（掛了會導致需求分析/續改翻譯功能不可用，ArcGIS 操作本身不受影響）、ArcGIS Pro / ArcMap（掛了對應 Adapter 不可用）
- **上線平台**：Windows（ArcGIS Pro / ArcMap 皆為 Windows 專屬）
- **維護方式**：目前為個人/團隊內部使用，非正式商業維護 SLA

## 4. 技術棧（鎖定，不因臨時建議就換）

| 層 | 選型 | 理由 |
|---|---|---|
| 執行環境 | Python 3.9+（ArcPy Pro Adapter）／Python 2.7（ArcMap Legacy Adapter，受限於 arcpy.mapping） | Legacy Adapter 綁定 ArcMap 內建直譯器，無法統一版本 |
| 資料庫 | SQLite | 單機輕量，不依賴額外服務，符合「不依賴複雜環境」目標 |
| 對外介面 | MCP（Model Context Protocol，stdio transport） | 直接接 Claude Desktop/Claude Code，不需自建前端 |
| LLM | 雲端多模態 API（GPT-4V 或 Claude，實作時二選一鎖定） | v1 明確排除 Ollama，避免額外 GPU/環境依賴 |
| 測試 | pytest | Python 生態標準選擇 |
| Lint/型別 | ruff + mypy（Python 3 部分；Python 2.7 的 Legacy Adapter 檔案排除在 mypy 掃描外） | 快速、標準 |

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

## 6. 核心模組劃分

| 模組 | 職責 | 邊界 |
|---|---|---|
| `jobs_store` | Job/Session 持久化（SQLite） | 不呼叫 arcpy、不呼叫 LLM |
| `engine_router` | 偵測機器環境，回傳 adapter_used | 只讀環境，不寫任何狀態 |
| `mcp_tools` | action-guard 流程、依 adapter_used dispatch | 不知道 arcpy 的具體 API，只認 `GISAdapter` Protocol |
| `adapters.protocol` | 定義 `GISAdapter` 介面 | 純介面定義，無實作 |
| `adapters.arcpy_pro_adapter` / `arcpy_legacy_adapter` | 實作 Protocol，呼叫真正的 arcpy | 各自獨立，互不匯入對方 |
| `requirement_intake` | 需求輸入、LLM 呼叫、job 建立/續改指令翻譯 | 呼叫 `jobs_store`、`engine_router`、`mcp_tools`，不直接碰 arcpy |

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
- 掃描範圍含 `src/` 與 `tests/` 底下所有 `.py`，寫成自動化測試釘住（見 `tests/test_file_size_limit.py`）
