# 驗收證據矩陣：NOT RUN 項與解除條件

> **時點與新鮮度（R4）**：取證基準 2026-11-08。狀態靠生成、不靠斷言（R3）；
> 引用超過 24h 即 `STALE`，必須重新執行 `python verify_status.py` 與各列指定
> 的真機／CI 指令才算當期證據。
> **本表不是通過證明，也不得被用來把任何一列改成 PASS**。解除只能由帶
> **R2 三件套（取證時間＋取證命令＋原始輸出）** 的取證產出，並登錄
> `DECISIONS.md`；缺任一件的宣稱依 R8 一律打回。
> 依 **R1**：GP／ArcGIS 響應性是揮發性狀態，與代碼正確性嚴格分開；
> 依 **R7**：瞬態故障只描述、不宣判「已修復」；依 **R8**：不得在
> `UNVERIFIED` 上蓋通過章。
> **當期基線**：真機 `NOT_TESTED`、GP `NOT_PROBED`、Phase 1 Gate **No-Go**
> （`VALIDATION_STATUS.md` 第四輪 22/22，但第 21 項需 Pro runtime、第 22 項
> 需其他平台，兩項本機不可測）。CI 綠燈只代表安全電池，不等於真機驗收
> （`ci.yml` 檔頭宣告）。

## 狀態字典

| 標記 | 意義 | 可否當 PASS |
|---|---|---|
| `NOT RUN` | 該驗證從未在指定環境執行過（含「只在 unit／mock 跑過」） | 否 |
| `UNVERIFIED` | 做過局部觀察，但缺可生成、可重現的完整證據 | 否 |
| `NOT_TESTED` | 真機／授權／隔離機等前置條件不成立，連驗收都沒起跑 | 否 |
| `STALE` | 曾經有證據但已逾 R4 的 24h 門檻 | 否，須重生成 |
| `PASS` | **僅**由帶 R2 三件套的當期取證產生，且登錄決策帳本 | 是（且有時效） |

> `NOT RUN` 與 `FAIL` 不可互換：沒跑不等於通過，也不等於失敗。

## A. 真機／授權（直接阻擋 Phase 1 Gate）

| # | 缺口 | 當期狀態 | 解除條件（必須可生成） | 取證命令／產出 | 責任／前置 |
|---|---|---|---|---|---|
| A-1 | ArcMap `import arcpy` → `RuntimeError: NotInitialized` | `NOT_TESTED` | 授權恢復後，`arcpy` 可初始化且版本／授權等級可列印 | 真機 `python -c "import arcpy; print(arcpy.GetInstallInfo())"` 原始輸出 + 時間戳 | 授權管理員／ArcGIS License Manager |
| A-2 | GP 探針 ERROR、`verify_status.py` 回 `GP: NOT_PROBED` | `NOT_PROBED` | `--probe-gp` 回應成功且 probe 逾時／結果數值可勾稽 | `python verify_status.py --probe-gp` 帶時間戳快照原始輸出 | 授權管理員＋專案維護者 |
| A-3 | `-m realmachine` 3 項失敗；`runs.db` 最後成功停在 2026-10-22 | `NOT_TESTED` | 真機 marker 全綠，且產出檔可開、事件鏈完整 | `"/c/Program Files/Python39/python.exe" -m pytest -m realmachine -q` 原始輸出 | 專案維護者＋可用真機 |
| A-4 | Gate 第 21 項（跨產品矩陣，需 Pro runtime）／第 22 項（單平台，需其他平台） | `NOT RUN` | 兩項各自在指定 runtime／平台重跑矩陣並全綠 | `PHASE1_VALIDATION_REPORT.md` 矩陣指令於 Pro 機器與第二平台各跑一次，附 log | 需 Pro 授權真機＋第二平台（見 `ROADMAP.md` M3 觸發門檻） |

> **2026-11-08 獨立複核實跑（D-044，唯讀、帶逾時保護）**：以 Py3.9 基準
> 直譯器跑 `import arcpy` 得 `ModuleNotFoundError: No module named 'arcpy'`
> （A-1 的 `RuntimeError: NotInitialized` 是 ArcGIS 自帶 Python 的歷史紀錄，
> 兩者屬環境差異）；`--probe-gp` 以 60s timeout 包住 → `TIMED OUT`；
> `-m pytest -m realmachine --collect-only -q` → `3/1595 tests collected
> (1592 deselected)`，**只收集未執行**。三者皆非成功輸出，A-1／A-2／A-3
> 狀態全數維持不變（R1／R7／R8；collect-only 不算執行通過）。
>
> A-4 未解除前，**Gate 維持 No-Go**；unit／mock 全綠不得升級為
> `real_machine` 判定（`VALIDATION_STATUS.md` §3、`AGENTS.md` R1）。

### A 組補充：QGIS 引擎實跑不是 A 組證據（D-045／D-046，2026-11-08）

本輪把「不需要 Esri 授權的另一條引擎」真的跑通；兩條執行核心依 R1
**各自獨立取證**，不得互相代換，更不得拿來改 A 組任何一列的狀態。

| 路徑 | 可生成證據（取證命令） | 原始輸出（逐字節錄） |
|---|---|---|
| D-045 headless `qgis_process` | `run_bridge.py` → `GET /api/environment` → `POST /api/plan` → `POST /api/execute` → `GET /api/runs`（完整命令見 `DECISIONS.md` D-045） | `engines.qgis.available=true`／`QGIS 3.44.15-Solothurn 'Solothurn' (44b4ef05178)`／`evidence=real_machine`；plan `risk.level=info`；run `7c51dc9e-7c68-4798-ab6e-651a5ffcd7bb` `status=succeeded`／`runtime_id=qgis`／`RunFinished`；輸入 `Point(1)` 2 records → 輸出 **`Polygon(5)` 2 records**、五件側檔；`GET /` 200／120176 bytes |
| D-046 可見模式 `visible_qgis` | `QgisVisibleSession` 以 `--code` 載入 driver（可原樣重貼的 here-doc 見 `DECISIONS.md` D-046） | `STARTED pid=17364 elapsed=12.61s`；`EnumWindows` `hwnd=3409194`／`無標題專案 — QGIS` → `*QGIS 可見模式 — ao87ws_h — QGIS`；`ping` `qgis_version=3.44.15-Solothurn`／`async_algorithm=true`；`native:reprojectlayer` 與 `native:buffer` 皆 `ok=true`、`project_layers` 逐層增長；輸出 `Polygon(5)` 2 records；`close()` `{"ok":true,"shutdown":true,"closed_by":"graceful"}`、`WINDOWS_AFTER_CLOSE=[]` |

- **A-1／A-2／A-3／A-4 狀態全數不變**：`NOT_TESTED`／`NOT_PROBED`／
  `NOT RUN`。ArcMap/GP 真機連起跑都沒有，Phase 1 Gate **No-Go**、
  `REVIEW_REPORT.md` 的 `BLOCK` 不變。
- 授權根因是 vendor daemon `ARCGIS` 因 `Invalid license key
  (inconsistent authentication code)` → `No features to serve, exiting`
  → `exit 27`；`ArcGIS License Manager` 服務 Running **不等於**有授權。
  這是外部合法授權問題，不是可以靠 QGIS 成功繞過的產品缺陷
  （`gp_health_check.py` 檔頭早有同一結論）。
- 展示視窗刻意保留供目視（pid 15456、`*QGIS 可見模式 — j90igwv8 — QGIS`），
  其狀態與關閉方式見 `DECISIONS.md` D-046；**不是孤兒行程**。
- 兩節皆為 2026-11-08 14:16–14:34 的時點證據，>24h 即 `STALE`（R4）。

## B. 隔離機／交付形態

| # | 缺口 | 當期狀態 | 解除條件 | 取證命令／產出 | 責任／前置 |
|---|---|---|---|---|---|
| B-1 | 第二台乾淨 Windows：安裝→handshake→全鏈 | `NOT RUN` | 隔離機完成整鏈且每步 log 留存 | 隔離機 `handshake`＋全鏈 log、EXE 版本／指紋、`netstat -ano` 確認無雙傾聽者 | 客戶提供隔離機 |
| B-2 | 乾淨環境安裝 | `NOT_VERIFIED` | 從交付物（exe＋`license.key`＋`license-secret.key`）在無開發工具機器安裝成功 | 安裝錄檔／log＋`ARCGIS_WORKSPACE_ROOT` fail-closed 實測 | 客戶配合 |
| B-3 | 客戶形態 rollback | `NOT_VERIFIED` | 於隔離機做一次升級→回退→資料可讀演練 | snapshot round-trip 原始輸出＋回退後 `jobs.db`／`runs.db` 一致性檢查 | 客戶配合 |
| B-4 | 非 ASCII 路徑輸出端 | `NOT_VERIFIED` | Py2.7 短徑／編碼方案定案後，於中文工作區重跑真機輸出 | 中文工作區 `realmachine` 案例 log、產出檔名與內容驗收 | 專案維護者（KF-013） |

## C. 產品缺口（需真機，不得以本輪 unit 修復結案）

| # | 缺口 | 當期狀態 | 解除條件 | 取證命令／產出 | 責任／前置 |
|---|---|---|---|---|---|
| C-1 | 適配器層預覽隔離（`arcpy_legacy_adapter.py` 只依 action 判別重定向） | `UNVERIFIED` | MCP 鏈與適配器直調鏈在同案例皆無副作用 | `realmachine_mcp_gp_isolation_verify.py`／`realmachine_kml_export_isolation_verify.py` 於真機重跑 raw log | 可用真機 |
| C-2 | KF-029：中文表頭 cp950 vs UTF-8、derived CSV 覆寫 | `OPEN P2 / UNVERIFIED` | ArcMap Text Driver 中文表頭案例通過，覆寫取捨經裁決並落測試 | `realmachine_xlsx_acceptance.py` 增中文表頭案例之真機輸出 | 可用真機＋跨鏈行為裁決 |
| C-3 | `file_mutex.try_create` 真實 Windows 雙行程 sharing violation | `NOT RUN` | 兩行程並發實測不再 crash，且 `test_same_runtime_serialized_cross_process` 於當期 CI 重生成全綠 | 雙行程並發腳本 log＋`gh run view` 該案例輸出 | 專案維護者；D-041 只修 unit |

> D-041 的 `tests/test_file_mutex_permission_race.py` 以 **mock `os.open`** 驗證，
> 明確不重現真實 sharing violation；不得據此把 C-3 寫成 RESOLVED
> （見 `DECISIONS.md` D-041「覆蓋邊界」）。

## D. 商用／法務／發行

| # | 缺口 | 當期狀態 | 解除條件 | 取證命令／產出 | 責任／前置 |
|---|---|---|---|---|---|
| D-1 | Windows 程式碼簽章 | `NOT_TESTED` | 交付 EXE 完成簽章且驗證通過 | `signtool sign`／`signtool verify` 原始輸出；當期 `build_exe.ps1` 仍 0 處 `signtool` | 發行負責人＋憑證 |
| D-2 | transitive license 完整 review | `UNVERIFIED` | 38 個 transitive wheel 逐一核對 LICENSE **本文**、SPDX 正規化、商業散佈相容性 | 逐套件對照表＋法務簽核；`OSS_COMPONENTS.md` D-040 只盤點 48 個 METADATA **宣告文字** | 法務／智財 |
| D-3 | signed update／offline update／key rotation | `NOT_TESTED` | 三條流程於隔離機演練並留存 log | 演練 log＋回滾驗證 | 發行負責人 |
| D-4 | EULA／Privacy／Support／Upgrade policy 定稿 | `PARTIAL` | 四份文件定稿並經法務簽核 | 定稿版本 hash＋簽核紀錄 | 法務／產品 |
| D-5 | platform matrix／commercial regression／diagnostic repro manifest | `NOT_TESTED` | 跨平台矩陣與商用回歸案例於目標平台實際執行 | 各平台 log＋manifest 檔 | 專案維護者＋第二平台 |
| D-6 | SBOM／CVE 邊界 | 有 CI 證據，**但不等於法務結案** | D-2 完成；且 `pip-audit` 掃的是「已安裝環境」不是 lock 本身，lock transitive 仍靠 dependabot | `dependency-audit.yml` run log、`No known vulnerabilities found, 2 ignored`、CycloneDX artifact | 專案維護者＋法務 |

> **M2 已交付、但不得擴大宣判**：SBOM（CycloneDX）與 pip-audit 硬閘門有
> 當期 CI 取證（見 `DECISIONS.md` D-040），`COMMERCIAL_READINESS_STATUS.md`
> 的 P2 列已補註；**這不解除**「不可宣稱正式商用／release-ready」（R8），
> 也不把 D-1 的簽章缺口一併改成 ✅。

## E. 只描述、不宣判（不列入解除清單）

| # | 項目 | 處置 |
|---|---|---|
| E-1 | pre-commit gate 尾端 `PermissionError: [WinError 5] ... pytest-of-Tong` atexit 警告 | 多次實證 `exit code = 0`、`ALL GREEN`；屬 pytest 暫存目錄清理雜訊。**依 R7 只描述**，不寫「已修」，不登 `FLAKY_REGISTRY.txt`（R5）；與 D-041 的 `O_EXCL` race 無關 |
| E-2 | `build`／`dist`／`node_modules` 不在 `test_file_size_limit.py` 排除集合 | `ARCH.md:143-144` 與測試逐字一致，KF-011 的 `OPEN P1` 為時點殘留；排除取捨標 `UNVERIFIED（待裁）`，不回填歷史欄位 |
| E-3 | `DECISIONS.md:11` D-007 狀態 `OPEN` | 2026-10-08 決策帳本時點殘留；本輪不改歷史決策，另案覆核 |
| E-4 | `COMMERCIAL_READINESS_STATUS.md` 盤點日期 2026-10-23 | 已補時點聲明並標 `STALE`；保留原表格判定文字，不竄改（D-040） |

## R2 三件套模板（解除任一列時必填）

```
取證時間：YYYY-MM-DD HH:MM:SS（GMT+8）
取證命令：<可原樣重貼的完整命令，含直譯器路徑／環境變數>
原始輸出：<逐字貼出，含 passed/failed/deselected、exit code、GP 狀態>
```

## 禁止事項（對應 `universal-code-review` Gate 與 `AGENTS.md`）

- 不得以 CI 綠燈、unit 全綠、health 200、`license.key` 存在、EXE 新鮮度
  護欄綠燈，替代 A～C 的真機取證。
- 不得以 **QGIS 引擎實跑成功**（D-045 的 headless `qgis_process` 全鏈、
  D-046 的可見模式視窗，或兩者的幾何產出）替代 ArcMap/GP 真機取證；
  兩者是不同的引擎家族，依 R1 結果不可互換。
- 不得為了讓 Gate 轉綠而改測試、停用 lint、登 flaky、降覆蓋或竄改輸出。
- 不得把 `UNKNOWN`／`NOT RUN` 寫成 `PASS`（`ACCEPTANCE_GATES.md`）。
- 解除結論必須由專案／產品負責人簽核；本表與 `REVIEW_REPORT.md` 只提供
  證據條件，不代替人工核准。
