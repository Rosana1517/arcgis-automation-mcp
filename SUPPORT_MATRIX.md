# 支援與相容性矩陣

## 已驗證

| 項目 | 狀態 | 證據 |
|---|---|---|
| Windows + ArcGIS Desktop 10.4.1 + Python 2.7 | ✅ | MCP `health_check` 回報 ArcInfo、10.4.1、licensed |
| Python 3 MCP runtime | ✅ | `.venv-mcp` stdio handshake、10 tools（含 `run_workflow`）、`ping`、`health_check` |
| ArcMap `.mxd` export PDF | ✅ | 隔離測試副本真機成功 3 次 |
| 中文 MXD/CSV + ASCII staging | ✅ | `propose_change → confirm_commit` 真機成功，revision 1 |
| raw ArcPy 預設安全策略 | ✅ | 預設拒絕、workspace root、危險 API、timeout 測試 |

## 未驗證或受限

| 項目 | 狀態 | 交付限制 |
|---|---|---|
| `.xls` | ✅ ArcMap worker 已驗證 | 使用原生 ArcMap 10.4.1 `.xls` 讀取，workspace-relative workaround 完成 3 次 `read_state → add_xy_table`；不依賴 Excel COM／LibreOffice |
| ArcGIS Pro / `.aprx` 真機 | ⏸ 未驗證 | 只有 unit test，不能承諾 Pro 生產支援 |
| 第二台 ArcMap 10.4.1 | ⏸ 未驗證 | 目前只有一台授權正常的驗證機器 |
| 乾淨安裝與正式 EXE | ⚠️ 部分驗證 | 隔離 GUI／CLI build、CLI help、ArcMap 10.4.1 diagnostics 已通過；仍需無開發環境客戶帳號實際安裝與完整 workflow |
| 多工／併發 | ❌ 不支援 | v1 限定單機、單使用者、單工作流執行 |

## 設定檔的生效範圍（兩個入口不一樣）

| 設定來源 | CLI／EXE | 網頁測控台（橋接 8765） |
|---|---|---|
| `.env` 的 `LLM_*` 鍵 | ✅ | ✅ |
| `.env` 的 `ARCGIS_*` 鍵（工作區／預覽／逾時／staging） | ✅ | ❌ 刻意不讀 |
| `workspace_root.txt` | ✅ | ❌ 刻意不讀 |
| `qgis_root.txt` | ✅ | ❌ 刻意不讀 |
| OS 環境變數 | ✅ | ✅（子行程繼承） |
| `ARCGIS_LICENSE_*`（授權開關與金鑰路徑） | ⚠️ 技術上可由 `.env` 設定，但建議用 OS 環境變數 | ❌ 明確拒絕（安全開關） |

**為什麼橋接只吃 `LLM_`：** 橋接自己擁有工作區與預覽目錄的佈局權
（`stage_workspace()` 會把 `ARCGIS_WORKSPACE_ROOT` 反向覆寫成它自己的
`gui-redesign\bridge\workspace`）。若它同時吃 `.env` 的 `ARCGIS_PREVIEW_DIR`，
那個路徑幾乎必然落在橋接政策根之外 → 組裝階段拋 `PreviewDirOutsideWorkspaceError`
→ 變成「照文件填 `.env` 反而起不來」。

**授權閘門為何拒絕 `.env`：** `ARCGIS_LICENSE_REQUIRED` 等三個鍵不得由產品內部
的檔案關掉——`.env` 會隨產品一起發出，橋接啟動時會明確拒絕並印出被忽略的鍵名。
CLI 端目前維持既有語義（不擋），避免改變已交付的部署行為。

`.env.example` 本身已按「兩個入口都生效」與「僅 CLI／EXE 生效」分段，可直接對照。

## 升級與 rollback

本機可使用 `deployment_snapshot.py` 建立版本快照並還原到隔離目錄；工具預設拒絕覆寫，正式客戶環境仍須由部署人員依備份政策執行並完成驗收。跨機器升級、客戶環境 rollback 尚未驗證。

### ⚠️ 先讀這段：rollback 會讓審計軌跡倒退，不只是程式碼倒退

審計紀錄有**兩套、在兩個地方**，而且**都不在版本快照裡**：

**A. 家目錄（MCP／core 路徑）** — `%USERPROFILE%\.arcgis-automation\`

| 檔案 | 內容 | 現況 |
|---|---|---|
| `jobs.db` | job／revision／pending_change 紀錄 | 寫入前自動快照（`jobs_store._backup_before_write`），另有 `restore_from_backup()` |
| `jobs.db.bak` | 上一份自動備份 | 隨 `jobs.db` 產生 |
| `workflows\` | 工作流定義 | 目前為空；若日後 GUI 存這裡，需納入備份 |

`jobs.db` 的位置可用環境變數 `ARCGIS_JOBS_DB` 改掉——**改過就要備份實際位置**。

**B. 安裝目錄內（橋接／網頁控制台）** — `<安裝目錄>\gui-redesign\bridge\`

| 檔案 | 內容 | 被 `.gitignore` 排除 |
|---|---|---|
| `runs.db` | **橋接審計本體**（`/api/runs` 的執行歷史） | `.gitignore:5`（`*.db`） |
| `bridge_audit.log` | plan／execute 稽核日誌（digest、核准者、風險等級） | `.gitignore:90` |
| `workspace\` | 執行產物（輸出 shp／png、範本 `templates.json`） | `.gitignore:88` |
| `run_specs.json` | 每次執行的規格側表 | `.gitignore:93` |
| `labels.json` | 每次執行的標籤側表 | `.gitignore:97` |

**因此：**
- `git pull`／版控式升級**不會**刪掉它們（安全）；
- `deployment_snapshot.py restore`、整目錄覆蓋式重裝、任何「清乾淨再裝」的流程**會**帶走它們，而且**快照裡沒有，救不回來**；
- **升級前手動備份 A＋B；rollback 後手動放回。**

> `bridge\` 目錄另有一個 `runs2.db`（2026-10-17 的殘留檔，全專案 0 處引用）。
> 備份它無害，但**不要把它當成要還原的對象**。

### 步驟

1. 關閉 GUI、CLI、MCP client 與 ArcMap worker。
2. 產生診斷包。
3. **手動備份 A（家目錄）＋ B（橋接目錄）**，另加 `.mxd`、`.env`、`workspace_root.txt`、`qgis_root.txt` 與目前版本目錄。
4. 安裝新版本到新的目錄，不覆寫舊版本。
5. 執行 `doctor`、MCP `ping`、`health_check`，再用測試副本跑第一條工作流。
6. 失敗時關閉新版本，恢復舊版本目錄與備份（含 A＋B）；不得直接刪除客戶原始資料。
7. **rollback 後驗證兩處審計都還在**：`GET /api/runs` 應看得到 rollback 前的執行歷史（＝ `runs.db` 放回了）；MCP／core 的 job 歷史應可查（＝ `jobs.db` 放回了）。**只看一處不算通過。**

### 橋接審計本體（`runs.db`）的復原

橋接在**每個行程第一次寫入前**會把 `runs.db` 快照成 `runs.db.bak`（走 SQLite backup API，含 WAL 內容）。主檔損毀時：

```python
from arcgis_automation.run_store import RunStoreRepository
RunStoreRepository(r"gui-redesign\bridge\runs.db").restore_from_backup()   # True=已還原
```

還原前會先驗證備份「讀得出來且含 `runs`／`run_events` 兩張表」；驗不過就回 `False` 且**不覆蓋現場**。注意粒度：備份是**本行程開工前**的狀態，本行程新增的 run 不在裡面。

## 支援窗口要求

每次回報至少附上：版本號、Windows/ArcGIS 版本、doctor 結果、診斷 ZIP、失敗工作流名稱與隔離測試資料位置。不得附上 API key、授權碼或原始客戶資料。
