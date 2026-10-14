# 商用成熟度狀態矩陣

**盤點日期**：2026-10-06（最後回歸：`790 passed, 3 skipped`）  
**適用版本**：ArcMap 10.4.1、Python 2.7 bridge、Python 3 MCP／GUI／CLI

## 結論

目前狀態：**有條件可進行受控試點，不可宣稱正式商用或正式收費**。

已具備多條 ArcMap 10.4.1 真機證據、MCP stdio 證據、agent blocker 與 raw ArcPy 預設拒絕測試；仍缺乾淨客戶環境、第二台機器、顧問公司獨立安裝、試點驗收與 rollback 證據。

## 證據等級

| 項目 | 狀態 | 證據 | 限制 |
|---|---|---|---|
| ArcMap Python 2.7 bridge | ✅ 已驗證 | CSV、`.xls`、`.xlsx` 真機驗收；`.xls` 3 次成功 | 單一工作站 |
| MCP stdio | ✅ 已驗證 | initialize、tool listing、ping、health_check、workflow acceptance | 非乾淨客戶機 |
| agent governance | ✅ 已驗證 | `AGENTS.md` hash、5 類 agent node、blocker gate 測試 | 真實 LLM agent 決策尚需 endpoint |
| raw ArcPy | ✅ 預設拒絕 | 安全測試、workspace 與危險 API 阻擋 | 完整 OS sandbox 未完成 |
| EXE 封裝 | ⚠️ 部分驗證 | 隔離 GUI／CLI build、CLI help、diagnostics | 新 EXE 尚未跑 ArcMap 真工作流 |
| MCP 設定部署 | ⚠️ 部分驗證 | 設定產生器、clean-install simulation、失敗案例 | 未在乾淨 Windows 實機啟動 |
| 回歸測試 | ✅ 已驗證 | `785 passed, 3 skipped` | benchmark 依賴未安裝 |

## SPEC 未完成項目

| 優先級 | 項目 | 狀態 | 解除條件 |
|---|---|---|---|
| P0 | 原始資料／設定 hash 驗收紀錄完整化 | ⚠️ 部分 | 已提供 `verification_hash_report.py`；正式驗收仍需實際保存前後報告 |
| P1 | 乾淨環境成功啟動 | ❌ 未驗證 | 客戶或隔離 Windows 環境完成安裝、stdio handshake、ping、health_check |
| P1 | 真實 EXE ArcMap workflow | ❌ 未驗證 | 以授權 LLM 設定執行隔離 `.mxd` 的完整鏈 |
| P1 | 完整 OS sandbox／程序隔離 | ❌ 未完成 | 完成程序隔離、workspace 白名單與終止後清理的獨立驗收 |
| P2 | 安裝、維運、支援、版本管理 | ⚠️ 部分 | 完成正式 ZIP／安裝包、rollback、支援窗口與事故流程 |
| P2 | 第二台 ArcMap 10.4.1 或正式單機限制 | ❌ 未驗證 | 第二台機器驗證，或由商務文件正式限制支援範圍 |
| P2 | 顧問公司獨立安裝 | ❌ 未驗證 | 不依賴開發者完成安裝與第一條工作流 |
| P2 | 試點客戶驗收 | ❌ 未驗證 | 至少一家客戶簽署驗收紀錄 |
| P2 | 升級／rollback | ⚠️ 部分 | 已完成本機隔離快照／還原；仍需客戶部署目錄與版本升級 rollback 演練 |
| P2 | 支援與相容矩陣 | ⚠️ 部分 | 定版版本矩陣、診斷包、支援窗口、事故處理 SLA |

## 交付判定

- **現在可交付**：受控、單機、由開發者陪同的技術試點。
- **現在不可交付**：無人陪同的顧問公司部署、正式收費產品、跨機器保證。
- **不得對外宣稱**：乾淨環境可安裝、EXE 已完成 ArcMap 真機工作流、跨機器相容、正式商用成熟。
