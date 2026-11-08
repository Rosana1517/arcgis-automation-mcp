# 商用成熟度狀態矩陣

> ⏱ **時點與新鮮度聲明（2026-11-08 補，不改寫下方歷史判定）**
> 本表是 **2026-10-23 的歷史快照**，盤點基準 `1038/1039 passed`、ArcMap
> 真機紀錄、`runs.db` 等皆屬該時點。依 `AGENTS.md` **R4**，快照 >24h 即 `STALE`，
> **不可作為當期狀態判定**；當期一律以 `python verify_status.py` 重新生成，
> 並以 `ROADMAP.md`／`DECISIONS.md`／`VALIDATION_STATUS.md` 為準。
> 依 **R1／R7**，GP 響應性與真機結果是揮發性狀態，不等於代碼正確性；
> 目前真機一律 `NOT_TESTED`（`import arcpy` → `RuntimeError: NotInitialized`、
> GP 探針 ERROR），Phase 1 Gate 維持 **No-Go**。
> **後續已變更、但下表保留原判定文字**：M2 已交付 SBOM（CycloneDX）與
> pip-audit CVE 硬閘門（見下方 P2 註腳與 `DECISIONS.md` D-040）；這**不解除**
> 「不可宣稱正式商用／release-ready」（R8）。

**盤點日期**：2026-10-23（最後回歸：`1038 passed, 4 skipped, 0 failed`，Py3.9，134s；4 個 skip 為缺 pytest-benchmark 外掛，已知 Tk 初始化飄動那支本輪未觸發。**同日更新**：EXE 以含兩項新修復的現碼重建並真機重驗——詳 `deliverables/gstack/exe-rebuild-acceptance-2026-10-23.md`；兩項修復的真機示範鏈詳 `deliverables/gstack/cadastral-10km-demo-2026-10-23.md`）
**適用版本**：ArcMap 10.4.1、Python 2.7 bridge、Python 3 MCP／GUI／CLI
**本次更新依據**：`deliverables/gstack/commercialization-readiness-gap-2026-10-20.md`（含引用覆核）＋ `deliverables/gstack/vulnerability-evidence-2026-10-20.md`（E1–E12 可重現證據）

## 結論

目前狀態：**有條件可進行「付費受限試點」，不可宣稱正式商用、不可作為產品販售、不可無人陪同部署**。

自本檔 2026-10-06 版以來的 delta：工程面大幅推進（20 個 action 全部真機已證、51 個真機驗收案、單測 1038 passed），第一梯次 A1–A5 與第二梯次 B1/B2 均已執行（EXE 以現碼重建並真機通過授權／環境／GP 健檢、冒煙護欄入 tests/），**同日真機 HTTP 全鏈（plan→execute→succeeded→可開檔產出＋護欄 9 場景）亦已跑通**；**2026-10-23**：示範鏈再修掉兩個產品 bug（risk 庫內 FC 誤報、saveACopy 相對路徑污染 mxd dataSource——後者會讓使用者的圖反覆開存後 GP 全壞），EXE 隨即二次重建（冒煙轉綠、真機非 LLM 段重跑全過）、種子 mxd 補齊。**收費載體已具備，剩 EXE 全鏈的 LLM 段與乾淨安裝兩項**。商務與部署面新增證據仍為零。

**引用可信度警告**：本輪外部安全審查的 🟠 層 12 條引用僅 2 條經逐字覆核成立（其餘指向不存在或行數不夠的程式碼）。下表只收錄經覆核的條目；細節見商業化報告 §2 ⚖️ 區塊。

## 證據等級

| 項目 | 狀態 | 證據 | 限制 |
|---|---|---|---|
| ArcMap Python 2.7 bridge | ✅ 已驗證 | CSV、`.xls`、`.xlsx`、KML/KMZ、MDB 要素類真機驗收；`.accdb` 明確拒絕並說明原因 | 單一工作站 |
| 真機能力面 | ✅ 已驗證 | 20 個 action 全有真機紀錄；22 支 `tests/realmachine_*.py`（8 支 verify） | 輸出端未涵蓋中文路徑（見下） |
| MCP stdio | ✅ 已驗證 | initialize、tool listing、ping、health_check、workflow acceptance | 非乾淨客戶機 |
| 預覽隔離 | ✅ 已驗證（真機） | `realmachine_mcp_gp_isolation_verify.py` 4/4 PASS；`realmachine_kml_export_isolation_verify.py` 5 案 1 FAIL（MCP 鏈 PASS、適配器層缺口 FAIL 待修） | 適配器層直調路徑缺口仍在 |
| agent governance | ✅ 已驗證 | `AGENTS.md` hash、5 類 agent node、blocker gate 測試 | 真實 LLM agent 決策尚需 endpoint |
| raw ArcPy | ✅ 預設拒絕 | 安全測試、workspace 與危險 API 阻擋 | 完整 OS sandbox 未完成 |
| **授權載體** | ✅ **已掛載（A1，2026-10-20 真機驗證）** | `gui-redesign/bridge/license_gate.py`（157 行）掛在唯一 choke point `http_api.main()`；預設 fail closed。四路徑實證：無授權檔／偽造授權碼／無 secret → exit 2；有效授權 → 服務真起來 | 正式交付仍需部署 `license-secret.key`（A3 後客戶機無金鑰即拒啟，屬正確 fail closed），以及決定 `ARCGIS_LICENSE_REQUIRED=0` 旁路在交付版如何杜絕 |
| 回歸測試 | ✅ 已驗證 | `1018 passed, 4 skipped, 0 failed` | 4 個飄動 skip 已實證與產品碼無關（3 缺 benchmark 外掛＋1 Tk 初始化，連跑三次翻轉） |
| **HTTP 護欄迴歸測試** | ✅ **已補齊（A4，2026-10-20）** | `tests/test_bridge_http_guards.py`（257 行／11 案）：真實 `ThreadingHTTPServer`＋真實 `Handler`＋真實 `Bridge`，urllib 真打 | 僅 stub probe／MapState 與 `orchestrator.submit`；護欄邏輯本身零改動 |
| EXE 封裝 | 🔶 **已重建、全鏈未竟（B1/B2＋全鏈驗證，2026-10-21；二次重建 2026-10-23）** | 兩顆 EXE 以現碼重建（落後來源 59→0，時間戳 2026-10-21 19:59）；真機跑通授權驗證→環境偵測→**GP 健康檢查通過**（史上首次）。重建當場修掉 `--add-data` 漏列 8 個 worker 模組與 frozen secret 缺口；`tests/test_dist_exe_smoke.py` 8 案把關（經獨立 QA 逆向驗證）。**同日真機 HTTP 全鏈補強**：兩段式 plan→execute 真跑成功（run `f5a118fa…`/`fea85c59…` 均 succeeded、5 事件鏈完整），產出以 Py2.7 獨立複驗為合法緩衝多邊形，護欄 9 場景（403/400/danger/重放）逐項真實觸發，審計可勾稽。**2026-10-23 二次重建**（含全鏈 LLM 段跑通，見 §LLM 列）：示範鏈修掉的 risk v1.1 與 saveACopy 相對路徑污染、以及下午新修的 `disk_available_layers` 恆空與 cp950 emoji 崩潰共四個 bug 都已進 bundle；新 EXE 真機全鏈（授權→環境→GP 健檢→LLM 分析→規劃→預覽→人工批准→提交→Py2.7 複核圖層確落 mxd）**ALL GREEN、exit 0**。**2026-10-23 傍晚收口**：`.env` 的 `LLM_MODEL` 已切為 `agnes-2.5-flash`（同日實證可用），並以「exe 同目錄 .env 零配置」部署態探針複驗（讀 repo `.env` 直打 200／3.8s／可解析 JSON 2 步）；GUI EXE 雙擊啟動已驗（程序起、mainloop 存活 8s 不崩）——冒煙測試此前只覆蓋 CLI 啟動，此為補齊 | 隔離第二台機器乾淨安裝未做（需客戶配合）；LLM 金鑰依使用者要求僅以程序環境變數注入、未落盤 |
| **真機 HTTP 全鏈** | ✅ **已驗證（2026-10-21 22:08–22:11 真機）** | 真實 HTTP（非 mock）：`/api/plan`→digest＋risk info→`/api/execute`→`succeeded`（5 事件鏈）→Py2.7 複驗產出（2 多邊形、BUFF_DIST/ORIG_FID、面積>0）；digest gate 錯 digest→400、重放→400；審計 plan↔execute 同 digest 勾稽。詳 `deliverables/gstack/full-flow-verification-2026-10-21.md` | 經 GUI EXE 的 LLM 段仍 NOT_RUN（外部通道故障） |
| **LLM 規劃段（EXE 全鏈）** | ✅ **已跑通（2026-10-23 下午，換模型後）** | `agnes-2.0-flash` 自 10-21 起故障（500/429，10-23 復探仍 500）；使用者提供之測試檔有兩個較新模型 **`agnes-2.5-flash`／`agnes-3.0-flash` 皆可用**（探針實證：200＋可解析 JSON）。以 2.5-flash 跑 EXE 全鏈：LLM 分析→規劃 1 步→預覽→人工批准→提交 `{'success': True, 'revision_id': 9}`→**ALL GREEN exit 0**→Py2.7 獨立複核圖層確落 mxd。途中修掉兩個阻擋 bug（`disk_available_layers` 恆空、cp950 emoji 崩潰），詳 `deliverables/gstack/exe-rebuild-acceptance-2026-10-23.md` §5 | `.env` 已切 `agnes-2.5-flash`（2026-10-23 傍晚）並經部署態探針實證；LLM 金鑰依使用者要求僅以程序環境變數注入、未落盤 |
| **金鑰外洩指示** | ✅ **已移除（A2，2026-10-20）** | `build_exe.ps1:11,134-135` 改為「在目標機器上手動建立自己的 .env」＋明寫「不要複製開發機的 .env」；`generate_mcp_config.py` 重寫（allowlist＋敏感鍵名雙重過濾），18 案斷言金鑰絕不落進產出 config | `.env` 仍未進版控追蹤（正確），明文 `LLM_API_KEY` 只存在於開發機 |
| token 預設放行 | ✅ **已修（A5，2026-10-20）** | `workflow_server.py:61-84`：未設 token 只信本機迴環（非迴環 503），有設定時缺／錯 header 401；`main():270-271` 非迴環又無 token 直接拒絕 listen | 交付時 token 如何安全送達客戶仍未設計 |
| 環境開關 | ✅ **硬寫密鑰已移除（A3，2026-10-20）** | `licensing.py:97-125` `get_secret()` 無任何 fallback，兩種模式都只認外部 secret；`_ENV_SECRET_PATH` 大小寫筆誤一併修正 | `.env:4 ARCGIS_TEST_MODE=1` 現已無任何 `.py` 讀取，事實失效（可留可刪） |
| MCP 設定部署 | ⚠️ 部分驗證 | 設定產生器、`test_clean_install_simulation_passes`（假 python.exe 位元組＋tmp_path） | 未在乾淨 Windows 實機啟動 |
| 回歸測試 | ✅ 已驗證 | `1039 passed, 4 skipped, 0 failed` | 4 個飄動 skip 已實證與產品碼無關（3 缺 benchmark 外掛＋1 Tk 初始化，連跑三次翻轉） |
| 非 ASCII 路徑 | ⚠️ 未驗證 | 22 支真機腳本工作區走 `.tmp` 8.3 ASCII 短路徑——**被迫設計**（Py2.7 對非 ASCII 路徑會寫壞 dataSource） | 客戶中文安裝路徑的輸出端未驗證 |

## SPEC 未完成項目

| 優先級 | 項目 | 狀態 | 解除條件 |
|---|---|---|---|
| P0 | 授權載體 | ✅ 已完成（A1＋A3） | 已掛 `license_gate` 於 `http_api.main()`，預設 fail closed，四路徑真機實證通過；A3 已移除硬寫密鑰後門，客戶機無 `license-secret.key` 即拒啟（正確行為） |
| P0 | HTTP 護欄迴歸測試 | ✅ 已完成（A4） | `tests/test_bridge_http_guards.py` 11 案：403/400/200 配對全綠，真實 HTTP 層（非 mock） |
| P0 | 移除金鑰複製指示 | ✅ 已完成（A2） | `build_exe.ps1:134-135` 改為「在客戶機建立自己的 .env」並明寫不可複製；`generate_mcp_config.py` 敏感鍵攔截 18 案 |
| P0 | token fail-closed | ✅ 已完成（A5） | 未設 `ARCGIS_API_TOKEN` 時非迴環 503／本機迴環才放行；非迴環 listen 直接拒啟 |
| P0 | EXE 重建與真機驗收 | 🔶 部分完成（B1/B2＋全鏈驗證；2026-10-23 二次重建） | 已以現碼重建（落後 59→0）且真機通過授權／環境／GP 健檢；冒煙護欄 8 案入 tests/。**同日真機 HTTP 全鏈已跑通**（plan→execute→succeeded→Py2.7 複驗產出、護欄 9 場景、審計勾稽）。**2026-10-23**：示範鏈修掉的兩個產品 bug（risk v1.1、saveACopy 相對路徑污染）＋下午全鏈試跑新修的兩個（disk_available_layers 恆空、cp950 emoji 崩潰）都進 bundle，EXE 已再度重建（冒煙 8 passed、真機全鏈含 LLM 段 ALL GREEN exit 0、Py2.7 複核圖層確落 mxd），種子 mxd 補齊。**2026-10-23 傍晚收口**：`.env` 已切 `agnes-2.5-flash` 並經部署態探針實證（同目錄 .env 零配置路徑 200／可解析 JSON）；GUI EXE 啟動已驗（mainloop 存活不崩）。**遺留**：僅隔離機驗收未做（需客戶配合） |
| P1 | 乾淨環境成功啟動 | ❌ 未驗證 | 客戶或隔離 Windows 環境完成安裝、stdio handshake、ping、health_check |
| P1 | 真實 EXE ArcMap workflow | ❌ 未驗證 | 以授權 LLM 設定執行隔離 `.mxd` 的完整鏈 |
| P1 | 完整 OS sandbox／程序隔離 | ❌ 未完成 | 完成程序隔離、workspace 白名單與終止後清理的獨立驗收 |
| P1 | 適配器層預覽隔離缺口 | ❌ 未修 | `arcpy_legacy_adapter.py:117-119` 改為只依 action 判別即重定向（真機 5 案 1 FAIL 已定性） |
| P2 | 安裝、維運、支援、版本管理 | ⚠️ 部分 | 完成正式 ZIP／安裝包、rollback、支援窗口與事故流程 |
| P2 | 第二台 ArcMap 10.4.1 或正式單機限制 | ❌ 未驗證 | 第二台機器驗證，或由商務文件正式限制支援範圍 |
| P2 | 顧問公司獨立安裝 | ❌ 未驗證 | 不依賴開發者完成安裝與第一條工作流 |
| P2 | 試點客戶驗收 | ❌ 未驗證 | 至少一家客戶簽署驗收紀錄 |
| P2 | 升級／rollback | ⚠️ 部分 | 已完成本機隔離快照／還原（`test_deployment_snapshot.py` tmp_path round-trip）；仍需客戶部署目錄與版本升級 rollback 演練 |
| P2 | 非 ASCII 路徑輸出端 | ❌ 未驗證 | 先有 Py2.7 可用的短徑或編碼方案，再於中文工作區重跑真機腳本 |
| P2 | 支援與相容矩陣 | ⚠️ 部分 | 定版版本矩陣、診斷包、支援窗口、事故處理 SLA |
| P2 | 程式碼簽章／SBOM | ❌ 未開始 | `build_exe.ps1` 0 處 `signtool`；SBOM 與 CVE 管理從未開始 |

> **📌 P2 列的後續狀態（2026-11-08 補註，不改上方 2026-10-23 判定）**：
> 上列「SBOM 與 CVE 管理從未開始」在當期已過時——M2 的
> `.github/workflows/dependency-audit.yml` 已產出 CycloneDX SBOM 與
> pip-audit CVE 硬閘門；head `55b4c1b` 的 run `42373389919` 原始輸出
> `No known vulnerabilities found, 2 ignored`（豁免 `PYSEC-2026-1845`），
> SBOM artifact `13574841680`（11137 bytes）。**但「程式碼簽章」至今仍
> 0 處 `signtool`、未做任何簽章**；把 P2 整列改成 ✅ 會是錯誤的擴大宣判
> （R8）。此處只註記 delta，**其餘所有「❌ 未驗證／未開始」判定維持原樣、
> 未重新取證**。

## 交付判定

- **現在可交付**：付費受限試點——單機、客戶自有 ArcMap 10.4.1、開發商陪同部署，收費主體為「部署服務＋驗收」。
- **現在不可交付**：無人陪同的顧問公司部署、正式收費產品、跨機器保證、盒子式販售。
- **不得對外宣稱**：乾淨環境可安裝、EXE 已完成 ArcMap 真機工作流、跨機器相容、已具程式碼簽章、已具 SBOM 與 CVE 管理、可離線更新或金鑰輪換、正式商用成熟。

> **📌 2026-11-08 註**：上列「已具 SBOM 與 CVE 管理」已由 M2 產出可生成
> 證據（見上方 P2 註腳），但「已具程式碼簽章」仍不成立；且 SBOM／CVE
> 到位**不等於**可對外宣稱正式商用、release-ready 或跨機器相容——
> 依 R8，缺真機與隔離機證據者一律維持 `NOT_TESTED`／`No-Go`。
> 其餘禁止宣稱項目維持原樣。
