# Code Review / 驗收報告

> 依 `universal-code-review` Skill 之 Method 0–8 與
> `references/ACCEPTANCE_GATES.md` 判定；本報告為**倉庫／發行基準審查**
> （review repository + review release），非逐行 diff review，按風險抽樣。
> 所有結論綁定可生成證據；`UNKNOWN`／`NOT RUN` 一律不轉 `PASS`。
> 專案宣判規則見 `AGENTS.md:28-35`（R1–R8）。

## 結論

- **專案 / 版本 / commit / 變更範圍**：ArcGIS 自動化操控；審查取證基準
  `eb8ae46`（取證當時的 `origin/main`；本報告與後續獨立複核產出後 head
  已前進，見「驗證記錄」的時點聲明）；本階段變更 `55b4c1b..eb8ae46` 共 3 筆
  （D-040 `ed743ee`、D-041 `95bb65b`、D-042 `eb8ae46`），全部變更
  `7 files changed, 500 insertions(+), 8 deletions(-)`，其中**產品碼只有
  `src/arcgis_automation/file_mutex.py` 一檔**（+16/−2），其餘為測試護欄、
  決策帳本與治理文件。另引用先前的 D-037 `220beaf`、D-038 `a29e6c8`、
  D-039 `55b4c1b` 作為治理證據。
- **審查判定**：**BLOCK**（針對「正式商用／release-ready 交付」）。
  本階段 A–E 類的**工程變更本身**可在 `CONDITIONAL` 下接受合併，
  但這**不等於**發行放行，也不構成任何 production guarantee。
- **風險分級**：**HIGH**（核心驗收準則缺可生成證據；涉及授權、檔案落地、
  並發、交付安裝與法務散佈）。
- **P0 / P1 / P2 / P3（未解決）**：`0 / 1 / 5 / 3`。另 1 項 P1
  （`file_mutex` 競爭）已 `FIXED VERIFIED (unit)`，不計入未解決。
- **核心阻塞與下一步（最多三項）**：
  1. 取得可用 ArcMap 授權真機，完成 `ACCEPTANCE_EVIDENCE_MATRIX.md` A 組
     並重生成 R2 三件套（責任：授權管理員＋專案維護者）。
  2. 第二台乾淨 Windows 隔離機完成安裝→handshake→全鏈→rollback（B 組；
     責任：客戶配合）。
  3. 程式碼簽章與 transitive license 完整法務審查結案（D-1／D-2；
     責任：發行負責人＋法務／智財）。

> **判定依據**：`ACCEPTANCE_GATES.md` 第 1 條——core acceptance criterion
> 缺可驗證證據、重要安全／關鍵資料行為無法驗證時須 `BLOCK`。當期
> `VALIDATION_STATUS.md:437-448` 明確「矩陣 22/22 PASS 但第 21 項需 Pro
> runtime、第 22 項需其他平台，**Gate 維持 No-Go**」；真機 `NOT_TESTED`、
> GP `NOT_PROBED`。CI 綠燈只代表安全電池（`ci.yml:12-13` 檔頭宣告），
> 依 `AGENTS.md` R1 不得升級為真機功能已驗收。

## 八大關卡

| 關卡 | 狀態 | 證據 / 缺口 |
|---|---|---|
| 1 需求 | **UNVERIFIED** | 需求／驗收文件齊備（`ROADMAP.md:41-52`、`COMMERCIAL_RELEASE_CHECKLIST.md:6-25`），但 A–D 組核心驗收準則無當期可生成證據；依 Skill Method 0.3 需求對齊不得標 PASS |
| 2 邊界 | **UNVERIFIED** | 本階段 `file_mutex.py:113-131` 的 `PermissionError` 競爭有 5 項護欄＋紅綠負向驗證（D-041）→ 該**單點** PASS；但 C-1 適配器預覽隔離、C-2 非 ASCII 路徑、C-3 真實雙行程 sharing violation 皆 `NOT RUN` / `UNVERIFIED` |
| 3 安全 | **UNVERIFIED** | workspace 邊界真機 4/4 屬 2026-10-15 時點（R4 已 `STALE`）；`COMMERCIAL_RELEASE_CHECKLIST.md:12-18` 的 signed update／key rotation／diagnostic repro manifest 皆 `NOT_TESTED`／`NOT_STARTED`；`build_exe.ps1` 0 處 `signtool` |
| 4 效能 | **UNVERIFIED** | 無當期 profiling／latency／memory 數據；GP 長時作業（歷史 probe 實測 ~16s）未於當期重測。不捏造指標，也不因本階段無效能敏感變更而標 N/A（整體發行審查下此關卡仍適用） |
| 5 維護 | **PASS** | 治理護欄皆有當期證據：hook 納管 4 項（`D-039`）、工具綁定 4 項（`D-038`）、dev pin↔ci lock 5 項（`D-036`）、runtime lock 4 項（`D-037`）、鎖競爭 5 項（`D-041`），各附紅綠負向驗證；CI log `All checks passed!`／`Success: no issues found in 91 source files` |
| 6 測試 | **UNVERIFIED** | 安全電池本機 `1582 passed / 4 skipped / 9 deselected`、CI `1580 passed / 6 skipped / 9 deselected`，**僅代表代碼正確性**；`realmachine`／`gp`／`dist_smoke` 與隔離機、跨平台驗收皆 `NOT RUN`。依 `ACCEPTANCE_GATES.md`「Skipped tests must be recorded as NOT RUN, not PASS」 |
| 7 監控回滾 | **UNVERIFIED** | 客戶形態 rollback `NOT_VERIFIED`（僅本機 snapshot round-trip）、key rotation／offline update `NOT_TESTED`、diagnostic repro manifest `NOT_STARTED` |
| 8 責任驗收 | **UNVERIFIED** | 缺人工核准、法務簽核、隔離機簽署；`ACCEPTANCE_EVIDENCE_MATRIX.md` 明訂本表與本報告只提供證據條件，不代替人工核准 |

> 關卡 5 的 `PASS` 僅指**本階段治理與維護面**，不得據以推論整體發行可放行。

## 問題清單（按 P0→P3 排序）

### FINDING-001 — P1 — Phase 1 Gate No-Go：真機／授權／隔離機驗收缺可生成證據
- 位置：`VALIDATION_STATUS.md:437-448`、`ROADMAP.md:48-52`、`ACCEPTANCE_EVIDENCE_MATRIX.md` A／B 組。
- 預期：真機 marker 全綠、GP 可探測、Gate 第 21／22 項於指定 runtime 與平台通過。
- 現況／影響：歷史真機紀錄為 `import arcpy` → `RuntimeError: NotInitialized`
  （ArcGIS 自帶 Python 環境）；2026-11-08 獨立複核以 **Py3.9 基準直譯器**
  實跑得 `ModuleNotFoundError: No module named 'arcpy'`，屬環境差異，兩者
  皆不支持解除 A-1。GP 探針 ERROR、`verify_status.py` 回 `NOT_PROBED`；
  `-m realmachine` 3 失敗；`runs.db` 最後成功停在 2026-10-22。
  **發行阻塞**，任何 release-ready 宣稱皆無依據。
- 證據：D-042 R2 快照 `GP NOT_PROBED`；`COMMERCIAL_READINESS_STATUS.md:3-13`
  時點聲明；`AGENTS.md` R1／R8。
- 最小修復：依 A／B 組逐列取得可生成證據（命令已寫在矩陣），逐項登錄
  `DECISIONS.md`；不得以 CI 綠燈或 unit 替代。
- 驗證：`python verify_status.py --probe-gp` ＋ `-m pytest -m realmachine -q` ＋
  隔離機全鏈 log，各附 R2 三件套。
- 狀態：**OPEN**。

### FINDING-002 — P2 — 適配器層預覽隔離缺口未修
- 位置：`ROADMAP.md:49`（`arcpy_legacy_adapter.py` 只依 action 判別重定向）；
  歷史 `COMMERCIAL_READINESS_STATUS.md:34`（MCP 鏈 PASS、適配器層 1 FAIL）。
- 預期／現況：propose 應零副作用；適配器直調鏈於真機仍有落地案例。
- 影響：核准閘「先提議再提交」在該鏈可被繞過，產物提前落碟。
- 證據／最小修復：需真機重跑兩支 isolation verify 腳本；修復後補護欄。
- 狀態：**OPEN / UNVERIFIED**（真機 `NOT_TESTED`）。

### FINDING-003 — P2 — 非 ASCII 路徑輸出端未驗證
- 位置：`ROADMAP.md:50`、`COMMERCIAL_RELEASE_CHECKLIST.md:25`、KF-013。
- 預期／現況：中文工作區真機輸出應成功；現有 22 支真機腳本走 8.3 ASCII
  短徑，輸出端未涵蓋中文路徑。
- 影響：本專案根目錄即含中文，交付到中文環境時風險未量化。
- 最小修復／驗證：Py2.7 短徑或編碼方案定案後，於中文工作區重跑真機案例。
- 狀態：**OPEN / NOT_VERIFIED**。

### FINDING-004 — P2 — KF-029：中文表頭編碼與 derived CSV 覆寫
- 位置：`KNOWN_FAILURES.md:53`（2026-11-08 複核註記）、
  `arcmap_mcp_server/xy_table_prep.py`。
- 預期／現況：ArcMap Text Driver 中文表頭可用；現僅 ASCII 欄名 5/5 通過，
  cp950 vs UTF-8 與靜默覆寫兩項如實記為取捨。
- 影響：中文表頭 `.xlsx` 的 XY 轉換可能失效或覆寫既有衍生檔。
- 最小修復／驗證：跨鏈編碼裁決＋中文表頭真機案例。
- 狀態：**OPEN P2 / UNVERIFIED**。

### FINDING-005 — P2 — 程式碼簽章與 transitive license 完整法務審查未結
- 位置：`COMMERCIAL_RELEASE_CHECKLIST.md:13,15`、`OSS_COMPONENTS.md`
  （D-040 transitive metadata 盤點章節）。
- 預期／現況：交付 EXE 具簽章、38 個 transitive wheel 逐一核對 LICENSE 本文
  與 SPDX 正規化；現 `build_exe.ps1` 0 處 `signtool`，D-040 只盤點 48 個
  METADATA **宣告文字**（0 缺），未做法務審查。
- 影響：不得對外宣稱已具程式碼簽章或已完成 OSS 法務審查。
- 最小修復／驗證：`signtool sign/verify` 輸出＋逐套件對照表＋法務簽核。
- 狀態：**OPEN / UNVERIFIED**（M2 的 SBOM／CVE 有 CI 取證，但不解除本項）。

### FINDING-006 — P2 — `file_mutex` 真實雙行程 sharing violation 未重現
- 位置：`src/arcgis_automation/file_mutex.py:113-131`、
  `tests/test_file_mutex_permission_race.py`、`DECISIONS.md` D-041 覆蓋邊界。
- 預期／現況：兩行程並發不再 crash；D-041 以 **mock `os.open`** 驗證
  `except (FileExistsError, PermissionError)`，未重現真實 WinError 5 競爭。
- 影響：CI 歷史案例 `42223102575` 的 `1 failed / 1557 passed` 是否已在真實
  並發下消除，仍缺當期證據。
- 最小修復／驗證：雙行程並發腳本＋當期 CI 的
  `test_same_runtime_serialized_cross_process` 重生成。
- 狀態：**NOT RUN**（unit 已 `FIXED VERIFIED`，見 FINDING-009）。

### FINDING-007 — P3 — pre-commit atexit `PermissionError` 環境雜訊
- 位置：`KNOWN_FAILURES.md:55`、D-042 快照與 E 類 commit hook 輸出。
- 現況：`exit code = 0`、`== pre-commit gate: ALL GREEN ==`，traceback 為
  `pytest-of-Tong\pytest-2700` 暫存目錄清理。
- 處置：依 R7 **只描述、不宣判已修**；不登 `FLAKY_REGISTRY.txt`（R5）；
  與 D-041 的 `O_EXCL` race 無關。
- 狀態：**OPEN（環境雜訊，追蹤但不阻塞）**。

### FINDING-008 — P3 — 文件時點殘留
- 位置：`KNOWN_FAILURES.md:44-56` 複核章節（KF-011 的 `OPEN P1`、
  `DECISIONS.md:11` D-007 `OPEN`）、`COMMERCIAL_READINESS_STATUS.md:3-13`
  （2026-10-23 快照已標 `STALE`）。
- 現況：規範與實作已一致、決策實質已落地，但歷史欄位未回填；
  本輪刻意保留原判定文字，不竄改（R3／R8）。
- 最小修復：另案由文件維護者依複核註記更新狀態欄。
- 狀態：**OPEN（文件維護，不阻塞代碼）**。

### FINDING-009 — P1（已修，不計入未解決）— `file_mutex.try_create` Windows `O_EXCL` 競爭
- 位置：`src/arcgis_automation/file_mutex.py:131`（原 `:113-123` 只 catch
  `FileExistsError`）；呼叫鏈 `runtime_lane.py:177-191`、
  `workspace_lock.py:129-140` 只處理「回 False」。
- 預期／現況：兩行程 `O_EXCL` 競爭應回 False；原會拋 `PermissionError`
  冒泡讓子行程 crash（CI `42223102575`：`1 failed / 1557 passed`）。
- 最小修復：`except (FileExistsError, PermissionError)`；不改上層迴圈、
  不停 lint、不登 flaky、不吞其他 `OSError`。
- 驗證：新增 5 項護欄；正向 `5 passed in 0.17s`、既有
  `tests/test_workspace_lock.py` `7 passed`；負向退回舊版
  `1 failed, 4 passed`＋`E PermissionError: [Errno 13] Access denied`；
  還原後 `diff -q = 0`、`5 passed`。EXE 不需重建（`file_mutex.py` 不在
  66 個 bundled sources 內，R6 反證）。
- 狀態：**FIXED VERIFIED (unit)**；真機並發見 FINDING-006。

## 驗證記錄

| 檢查項目 | 命令 | 結果 | 重要輸出 / 原因 |
|---|---|---|---|
| 本機 R2 快照（D-042） | `PATH="/c/Program Files/Python39:$PATH" PYTHONIOENCODING=utf-8 python verify_status.py` | **PASS**（僅代碼正確性） | 2026-11-08 13:19:45 GMT+8；`0 failed / 1582 passed / 4 skipped / 9 deselected`；EXE 新鮮度 `0 failed / 6 passed`；GP `NOT_PROBED`；`.tmp/status_snapshot_20261108_132120.{md,json}` |
| pre-commit hook 實跑（不跳 hook） | `PATH="/c/Program Files/Python39:$PATH" PYTHONIOENCODING=utf-8 git commit -F .git_commit_msg.txt` | **PASS** | `Success: no issues found in 91 source files`；`1582 passed, 4 skipped, 9 deselected in 87.24s (0:01:27)`；`== pre-commit gate: ALL GREEN ==`；commit `eb8ae46` |
| CI 安全電池（Windows/Py3.9） | `git push origin main` → `gh run view 42450638095 --log` | **PASS**（僅代碼正確性） | `conclusion=success`、headSha `eb8ae46`；`1580 passed, 6 skipped, 9 deselected in 70.63s`；`== pre-commit gate: ALL GREEN ==`；`All checks passed!`；`Success: no issues found in 91 source files`；log 逐字 `Collecting mypy==1.19.1 (from -r requirements-ci.lock (line 48))` 證明 ci lock 真被消費 |
| Dependency Audit（paths 不含本次檔案，補跑） | `gh workflow run dependency-audit.yml --ref main` → `gh run view 42450637953 --log` | **PASS**（掃已安裝環境） | `conclusion=success`；`No known vulnerabilities found, 2 ignored`（`--ignore-vuln PYSEC-2026-1845`）；`cyclonedx-py environment --output-format JSON --output-file sbom.cyclonedx.json`；`Artifact ID is 13605318151`、`11137 bytes` |
| D-041 紅綠負向驗證 | `"/c/Program Files/Python39/python.exe" -m pytest -q tests/test_file_mutex_permission_race.py -p no:cacheprovider`（＋暫改 `except`→還原→`diff -q`） | **PASS** | 正向 `5 passed in 0.17s`；負向 `1 failed, 4 passed in 0.34s`；還原 `diff -q = 0`、`5 passed` |
| D-038／D-039 護欄自證 | 見 `DECISIONS.md` D-038 附錄、D-039 | **PASS** | 工具綁定 4 項、hook 納管 4 項，各附負向驗證（缺模組 fail-closed 回 2；模板塞第二份 gate → `1 failed, 3 passed`） |
| 獨立複核：安全電池＋快照（D-044） | `PATH="/c/Program Files/Python39:$PATH" PYTHONIOENCODING=utf-8 python scripts/precommit_gate.py`；同 PATH 跑 `python verify_status.py` | **PASS**（僅代碼正確性） | 2026-11-08 13:44:09／13:45:54；`1582 passed, 4 skipped, 9 deselected in 76.89s`、`ALL GREEN`、`deselected：9`、GP `NOT_PROBED`、EXE `0 failed / 6 passed`；exit 0 |
| 獨立複核：`import arcpy`（D-044） | `"/c/Program Files/Python39/python.exe" -c "import arcpy; print(arcpy.GetInstallInfo())"` | **FAIL（環境）** | 13:48:15；`ModuleNotFoundError: No module named 'arcpy'`；exit 1。非歷史紀錄的 `RuntimeError: NotInitialized`，屬 Py3.9 vs ArcGIS 自帶 Python 差異 |
| 獨立複核：GP probe（D-044） | Python `subprocess.run(..., timeout=60)` 包 `verify_status.py --probe-gp` | **TIMED OUT** | 13:48:43→13:49:43；`TIMED OUT after 60s (subprocess.TimeoutExpired)`；partial stdout／stderr 皆空。依 R7 只描述、不宣判 |
| 真機 marker／GP 探針（完整執行） | `-m pytest -m realmachine -q`；`--probe-gp` 完整跑 | **NOT RUN** | 獨立複核僅做到 `--collect-only -q`（13:49:58：`3/1595 tests collected (1592 deselected) in 3.16s`）；collect 不算執行通過，完整鏈會驅動可能卡死的 GP 引擎（R1／R7） |
| 隔離機／跨平台／Pro runtime | `ACCEPTANCE_EVIDENCE_MATRIX.md` A-4／B／D-5 | **NOT RUN** | 需第二台乾淨 Windows、Pro 授權真機與其他平台；Gate 維持 No-Go |
| 程式碼簽章／法務 review | `signtool verify`；逐套件 LICENSE 對照 | **NOT RUN** | `build_exe.ps1` 0 處 `signtool`；D-040 僅 METADATA 宣告文字盤點 |

> **數字口徑**：本機 `1582+4+9 = 1595`、CI `1580+6+9 = 1595`，收集總數一致；
> CI 多 2 個 skip 屬平台差異。`deselected = 9`（非 0）證明
> `realmachine`／`gp`／`dist_smoke` 排除生效，**不是**全綠的替代品。
> **CI 取證 head 為 `eb8ae46`，即本報告產出時的取證基準**；本報告所屬 commit
> 共變動 **2 份檔案**（新增本檔、`DECISIONS.md` 追加 D-043），兩者皆非
> `src/`／`tests/`，不改變被審查的產品碼，故安全電池結果可沿用，但依 R4
> 仍屬**時點結論**，最新 head 的 checks 一律以重新生成結果為準，不回填循環。

### 獨立複核（D-044，2026-11-08 13:43–13:54 GMT+8）

由一名**未看過本報告產製過程**的獨立複核員唯讀執行：重現安全電池與狀態
快照、以逾時保護實際嘗試 `import arcpy`／`--probe-gp`／`realmachine`
collect-only、逐字核對 11 條報告宣稱與兩筆 CI run log。結論：`BLOCK`
**維持成立**，未發現「把 `UNKNOWN` 寫成 `PASS`」或「該 `PASS` 卻標
`UNVERIFIED`」；親跑真機反而更支持 `NOT_TESTED`／`NOT_PROBED`——
`ModuleNotFoundError`、`TIMED OUT`、collect-only 三項都不是成功證據
（R1／R7／R8）。複核同時指出 3 處文字與 git 事實的落差，已於本版修正：
① 審查基準改標為「取證當時的 `origin/main`」；② 時點段改為「2 份檔案
變動」；③ FINDING-001 與矩陣 A-1 補註 arcpy 錯誤訊息的環境差異。
複核員全程唯讀（`git status` 仍乾淨），其取證見 `DECISIONS.md` D-044。

## 需求追蹤（A–E 類處置）

| 需求 / 類別 | 對應產出 | 對應測試 / 證據 | 結論 |
|---|---|---|---|
| A：hook 納管 | `.githooks/pre-commit`(100755)、`scripts/install_hooks.py` | `tests/test_precommit_hook_is_managed.py` 4 項＋負向驗證；`git hook run pre-commit` | **DONE**（不保證每台機器跑過安裝器） |
| B：交付同步＋CI／audit 重生成 | push `220beaf`／`a29e6c8`／`55b4c1b`／`ed743ee`／`95bb65b`／`eb8ae46` | CI `42373384055`＋`42450638095`；audit `42373389919`＋`42450637953`，皆 success | **DONE**（時點證據） |
| C：M2 治理未結項裁定 | `OSS_COMPONENTS.md`、`COMMERCIAL_READINESS_STATUS.md`、`DECISIONS.md` D-040 | Flask／psutil `BSD-3-Clause`；48 個 dist metadata 0 缺；Py3.11.9 venv vs Py3.13 lock 邊界 | **PARTIAL**：法務／SPDX／散佈相容性仍 `UNVERIFIED` |
| D：`file_mutex` Windows race | `file_mutex.py:131`、`tests/test_file_mutex_permission_race.py` | 5 項護欄＋紅綠負向驗證；R2 `1582 passed` | **DONE (unit)**；真機並發 `NOT RUN` |
| E：真機／商用缺口 NOT RUN | `ACCEPTANCE_EVIDENCE_MATRIX.md`、`DECISIONS.md` D-042 | R2 快照 `1582 / 4 / 9`、GP `NOT_PROBED` | **DONE**（證據條件清單，非通過證明） |
| 發行驗收（Gate） | `VALIDATION_STATUS.md:437-448` | 矩陣 22/22 但 21／22 本機不可測 | **BLOCK／No-Go** |

## 未驗證範圍、限制與風險接受

- 完整清單與逐列解除條件見 `ACCEPTANCE_EVIDENCE_MATRIX.md`（A 真機／授權、
  B 隔離機／交付、C 需真機的產品缺口、D 商用／法務／發行、E 只描述不宣判）。
- 本報告**未**執行：真機 arcpy／GP、EXE 於隔離機全鏈、跨平台與 Pro runtime
  矩陣、效能 profiling、程式碼簽章、OSS LICENSE 本文與法務相容性審查、
  客戶形態 rollback、key rotation／offline update 演練。
- `pip-audit` 掃的是**已安裝環境**，不是 lock 檔本身；lock 的 transitive 由
  dependabot 守。三份 lock 的純文字護欄只比頂層 pin，不證明可安裝。
- `KNOWN_FAILURES.md:44-56` 的複核裁定（KF-011 時點殘留、KF-002 當期不復現、
  KF-029 維持 OPEN P2、D-007 不改歷史、atexit 只描述）沿用，不回填歷史欄位。
- 依 R4，本報告所有時點證據 >24h 即 `STALE`，須重新生成；依 R8，缺
  R2 三件套或過期的宣稱一律打回。

## 交付決策與責任

- **阻擋交付的事項**：FINDING-001（P1）為唯一硬阻塞——Phase 1 Gate
  **No-Go**、真機 `NOT_TESTED`、GP `NOT_PROBED`；加上 FINDING-002～006
  的關鍵驗收類別 `NOT RUN`，構成 `ACCEPTANCE_GATES.md` 第 1 條的
  `BLOCK` 條件。**不得對外宣稱 release-ready、正式商用、乾淨環境可安裝、
  已具程式碼簽章、跨機器相容**。
- **可延期的事項與責任人**：
  - FINDING-002／003／004／006 → 專案維護者，前置為可用 ArcMap 授權真機。
  - FINDING-005 → 發行負責人（簽章＋憑證）與法務／智財（license 本文、
    SPDX 正規化、散佈相容性）。
  - FINDING-007／008 → 專案維護者，環境雜訊與文件時點殘留，追蹤但不阻塞。
- **人工核准需求**：解除任一 A～D 列、或把 Gate 從 No-Go 改判，必須由
  專案／產品負責人依 R2 三件套簽核並登錄 `DECISIONS.md`；本報告與
  `ACCEPTANCE_EVIDENCE_MATRIX.md` 只提供證據條件，**不代替人工核准**。
  Reviewer 為獨立審查角色，不對 production 行為提供保證。
