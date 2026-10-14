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

## 升級與 rollback

本機可使用 `deployment_snapshot.py` 建立版本快照並還原到隔離目錄；工具預設拒絕覆寫，正式客戶環境仍須由部署人員依備份政策執行並完成驗收。跨機器升級、客戶環境 rollback 尚未驗證。

1. 關閉 GUI、CLI、MCP client 與 ArcMap worker。
2. 產生診斷包，並備份 `.mxd`、`.env`、`jobs.db` 與目前版本目錄。
3. 安裝新版本到新的目錄，不覆寫舊版本。
4. 執行 `doctor`、MCP `ping`、`health_check`，再用測試副本跑第一條工作流。
5. 失敗時關閉新版本，恢復舊版本目錄與備份；不得直接刪除客戶原始資料。

## 支援窗口要求

每次回報至少附上：版本號、Windows/ArcGIS 版本、doctor 結果、診斷 ZIP、失敗工作流名稱與隔離測試資料位置。不得附上 API key、授權碼或原始客戶資料。
