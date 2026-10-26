# 商業發行檢查表

**更新日期**：2026-10-23（對齊 `COMMERCIAL_READINESS_STATUS.md` 同日版本；同日 EXE 以含兩項新修復的現碼二次重建並真機重驗非 LLM 段，詳 `deliverables/gstack/exe-rebuild-acceptance-2026-10-23.md`）
**判定基準**：`deliverables/gstack/commercialization-readiness-gap-2026-10-20.md`

## 發行門檻（Gate）

| 項目 | 狀態 | 依據 |
|---|---|---|
| Perpetual offline license / device transfer / key rotation | PARTIAL | `licensing.py` HMAC 簽發／驗證俱有；A3 已移除硬寫 `_DEFAULT_SECRET_HEX`（無 secret 來源即拒），但 transfer／rotation 未證，交付版如何杜絕 `ARCGIS_LICENSE_REQUIRED=0` 旁路待設計 |
| **授權載體掛載** | ✅ **已解除（A1，2026-10-20）** | `gui-redesign/bridge/license_gate.py` 掛在唯一 choke point `http_api.main()`，預設 fail closed；真機四路徑實證（無檔／偽造碼／無 secret → exit 2；有效 → 服務起來）。**遺留**：正式交付需部署 `license-secret.key`，否則客戶機 verify 必拒啟（A3 後為正確 fail closed） |
| Signed update / offline update / key rotation | NOT_TESTED | — |
| SBOM / CVE / native inventory / notices | NOT_STARTED | — |
| EULA / Privacy / Support / Upgrade policy | PARTIAL | 草案存在，未定稿 |
| Windows code signing readiness | NOT_TESTED | `build_exe.ps1` 0 處 `signtool` |
| diagnostic repro manifest | NOT_STARTED | — |
| writable-path / platform matrix / commercial regression | NOT_TESTED | — |
| independent review | NOT_STARTED | — |
| **EXE 現碼重建與真機驗收** | 🔶 **部分解除（B1/B2＋全鏈驗證，2026-10-21；二次重建 2026-10-23）** | 兩顆已以現碼重建（落後 59→0）；真機通過授權驗證→環境偵測→GP 健康檢查（史上首次）；重建當場修掉 `--add-data` 漏列 8 個 worker 模組與 frozen secret 缺口；`tests/test_dist_exe_smoke.py` 8 案把關（經獨立 QA 逆向驗證）。**同日真機 HTTP 全鏈**：plan→execute→succeeded（5 事件鏈）、產出 Py2.7 獨立複驗為合法緩衝多邊形、護欄 9 場景逐項觸發（`deliverables/gstack/full-flow-verification-2026-10-21.md`）。**2026-10-23 二度重建**：四個產品 bug（risk v1.1、saveACopy 相對路徑污染、disk_available_layers 恆空、cp950 emoji 崩潰）全部進 bundle；冒煙 8 passed；**真機全鏈含 LLM 段 ALL GREEN exit 0**（以 `agnes-2.5-flash`；分析→規劃→預覽→人工批准→提交 revision 9→Py2.7 複核圖層確落 mxd），種子 mxd 補齊（`exe-rebuild-acceptance-2026-10-23.md`）。**2026-10-23 傍晚收口**：`.env` 已切 `agnes-2.5-flash`，部署態探針（exe 同目錄 .env 零配置）實證 200／可解析 JSON；GUI EXE 雙擊啟動已驗（mainloop 存活不崩）。**遺留**：隔離機未驗（需客戶配合） |
| **HTTP 護欄迴歸測試** | ✅ **已解除（A4，2026-10-20）** | `tests/test_bridge_http_guards.py` 257 行／11 案：真實 `ThreadingHTTPServer`＋真實 `Bridge`，urllib 真打 HTTP（403/400/413/200 配對全綠） |
| **金鑰外洩指示** | ✅ **已解除（A2，2026-10-20）** | `build_exe.ps1:11,134-135` 改為「在目標機器上手動建立自己的 .env」並明寫不可複製；`generate_mcp_config.py` allowlist＋敏感鍵名雙重過濾，18 案斷言金鑰絕不落進 config |
| API token fail-closed | ✅ **已解除（A5，2026-10-20）** | `workflow_server.py`：未設 token 只信迴環（非迴環 503）、非迴環 listen 直接拒啟；8 案單測 |
| 乾淨環境安裝 | NOT_VERIFIED | 僅 `tmp_path` 單元模擬（`test_clean_install_simulation_passes`） |
| rollback（客戶形態） | NOT_VERIFIED | 僅本機 snapshot round-trip（`test_deployment_snapshot.py`） |
| 非 ASCII 路徑輸出端 | NOT_VERIFIED | 22 支真機腳本走 8.3 ASCII（Py2.7 被迫設計） |

## 結論

**不可宣稱 commercial release ready。**

原本四個 BLOCKER 中三個已於 2026-10-20 解除（HTTP 護欄迴歸測試 A4、金鑰外洩指示 A2、連同 token fail-closed A5；授權載體 A1 稍早完成）。第四個「EXE 重建與真機驗收」已大幅推進（2026-10-21：以現碼重建、真機通過授權／環境／GP 健檢、冒煙護欄入 tests/，且同日真機 HTTP 全鏈 plan→execute→succeeded→可開檔產出跑通、護欄 9 場景逐項觸發）；**2026-10-23 又二度重建並把 LLM 段跑通**——當日修掉四個產品 bug（risk 庫內 FC 誤升 danger；saveACopy 到暫存目錄污染 mxd dataSource；`disk_available_layers` 恆空導致 LLM 規劃 0 步驟空轉；cp950 主控台遇 emoji 崩潰匯總段），換用使用者提供測試檔裡的 `agnes-2.5-flash` 後，EXE 全鏈 ALL GREEN exit 0（分析→規劃→預覽→人工批准→提交→Py2.7 獨立複核圖層確落 mxd）。**2026-10-23 傍晚**：`.env` 模型已切 2.5-flash（部署態探針：同目錄 .env 零配置直打 200／3.8s／可解析 JSON 2 步）、GUI EXE 啟動已驗。**遺留**：僅隔離機驗收——需隔離機器配合。乾淨環境安裝、rollback 演練、試點簽署仍需客戶配合，非單純工程工時。

**注意**：外部安全審查的 🟠 層引用經覆核僅 2/12 成立，故本表未採信其未經覆核的條目；引用覆核詳見商業化報告 §2 ⚖️ 區塊。
