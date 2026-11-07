# ROADMAP — 方向單一真相

> 本檔是**方向的唯一真相來源**。根目錄有 ~47 份 `.md`，方向與風險散落各處
> （例如 Python 2.7 EOL 風險同時出現在 `ARCH.md` 與 `PRD.md`），新接手者難以
> 一眼看出「現在在哪、下一步去哪」。本檔只收斂**方向、里程碑門檻、待決決策**，
> 細節一律指向既有文件，不複製內容、不重寫已有結論。
>
> 遵守 `AGENTS.md` 宣判衛生：本檔**不宣稱**任何未取證的狀態；所有「已完成 /
> 已驗證」一律以既有證據文件為準（見各里程碑的「證據」欄）。狀態快照以
> `verify_status.py` 當場生成為準，逾 24h 標 STALE（R4）。

---

## 1. 定位（鎖定，不因臨時建議更動）

來源：`ARCH.md` §2–§4。

- **形態**：Python 套件 + CLI/GUI + MCP stdio server。**本機單機、Windows 專屬、
  非網頁、非 SaaS、非多人協作**。
- **運行位置**：使用者自有 Windows 機器（已裝 ArcGIS Pro 或 ArcMap）。
- **資料流向趨勢**：**對外呼叫最小化**——雲端資料路徑 token 化（§39）、Ollama
  Local Only zero-outbound（§67）。
- **授權**：離線機器碼綁定，不維運後端。

> 這三點直接決定本專案**不採納**哪些外部方案，見 §5 非目標。

---

## 2. 現況（受限試點，非正式商用）

來源：`COMMERCIAL_READINESS_STATUS.md`（盤點日 2026-10-23）。

- **現在可交付**：付費受限試點——單機、客戶自有 ArcMap 10.4.1、開發商陪同部署。
- **現在不可交付／不可宣稱**：乾淨環境可安裝、EXE 已完成 ArcMap 真機全鏈、跨機器
  相容、程式碼簽章、SBOM/CVE 管理、正式商用成熟。

---

## 3. 里程碑

### M1 — 受限試點收尾（進行中）

目標：把 `COMMERCIAL_READINESS_STATUS.md` 的 P0 收尾、P1 推進到可試點驗收。

| 項目 | 狀態（以證據文件為準） | 解除條件 | 證據 / 追蹤 |
|---|---|---|---|
| 授權載體 / token fail-closed / 金鑰外洩指示移除 | 證據文件標為已完成（A1–A5） | — | `COMMERCIAL_READINESS_STATUS.md` |
| EXE 全鏈（含乾淨機驗收） | 部分；隔離機未做 | 第二台乾淨 Windows 完成安裝→handshake→全鏈 | 同上 P0/P1 |
| 適配器層預覽隔離缺口 | 未修 | `arcpy_legacy_adapter.py` 只依 action 判別重定向 | `specs/` |
| 非 ASCII 路徑輸出端 | 未驗證 | Py2.7 可用短徑/編碼方案後於中文工作區重跑真機 | KF-013 |

> M1 的「完成」只能由真機取證宣判（R1/R2），本 ROADMAP 不替它蓋章。

### M2 — 治理軌道（本輪啟動）

目標：補 `OSS_COMPONENTS.md` 自列缺口「無 lockfile / SBOM / CVE / native inventory」。
這條是**商用成熟度的硬門檻**，且全部只在 dev/CI 跑、不進產品，不違反 §1 定位。

| 項目 | 狀態 | 下一步 |
|---|---|---|
| CI（安全電池上雲） | ✅ `.github/workflows/ci.yml`（Windows/Py3.9）；ruff/mypy/pytest **全阻擋**（經 PR #1 CI run 取證綠後，由呼叫 `scripts/precommit_gate.py` 單一 gate 擔綱） | — |
| CVE inventory | ✅ `dependency-audit.yml` 的 pip-audit **已轉硬閘門**（2026-11-05）：任何未記名 CVE 即擋。flask 已升 3.1.3（PYSEC-2026-2151 的 fix）並移除該豁免；僅餘 pytest 8.4.2 記名豁免（fix 9.0.3） | ⚠️ **Py3.9 版本天花板**：fix 9.0.3 與所有 pytest 9.x 都要求 Py≥3.10，基準環境裝不了，豁免無法靠升級移除；須待 M3 升 Python 基準後再處理（另案以 dependabot ignore 阻擋重開） |
| SBOM | ✅ 本輪新增（CycloneDX artifact） | 納入交付物清單，供客戶稽核引用 |
| 相依更新 | ✅ 本輪新增 `.github/dependabot.yml` | 更新 PR 須過 CI 才合併；Py3.9 基準下 mypy ≥1.20／pytest ≥9 不相容，另案以 dependabot ignore 擋大版本升級 |
| lockfile / 精確 pin | ✅ **已接入 CI 安裝（本機＋當期 CI run 取證，見下節 R2 三件套）**：`requirements-dev.txt` 已對齊開發機綠底實測；`requirements.lock`（Py3.9）與 `arcmap_mcp_server/requirements.lock`（Py3.13）由**本機 Windows** 以 pip-compile 產出（2026-11-05）；`requirements-ci.lock`（Py3.9，`excel` + dev pins）亦已產出；2026-11-06 `ci.yml` 兩個 job 安裝已改為 `-r requirements-ci.lock`，三份 lock 檔頭已標明誰在用／Python 基準／產出指令 | ✅ **當期 CI run 已取證**：CI `42228098878`（headSha `4c7fb2a`）的 lint-fast／safe-battery 兩 job 全綠，log 逐字證明 `-r requirements-ci.lock` 真的被消費、ubuntu／Py3.12 也裝得起 `excel` 的 transitive；Dependency Audit `42228343676` 以 `workflow_dispatch` 在同一 headSha 補跑成功（`No known vulnerabilities found, 2 ignored`）。後續 head `06b293b` 的 PR #18 已有 **5 條 checks 全 `SUCCESS`（含 `pip-audit + SBOM`）**：base 改指 `main` 後，push 會觸發 `pull_request` 事件，audit 從此自動掛上 checks。⚠️ **邊界**：pip-audit 掃「已安裝環境」而非 lock 檔本身；合併前逐次 commit 的最新 checks 以 PR #18 為準，**2026-11-07 #18 已以 merge commit 併入 main（`f5d32d7`），合併後改以 main 的 push run `42336129970`／`42336129987` 為準（兩者皆 `success`，見下節）**，本表不追蹤。另案：`dependency-audit.yml` 的 `paths` 未含 lock 檔 |
| native-binary inventory | ✅ 2026-11-05 實測：MCP SDK transitive 38 個 wheel／59 個 native 檔，集中於 5 個 wheel，完整清單見 `OSS_COMPONENTS.md` | MCP SDK 本體 MIT 已實證（見 `OSS_COMPONENTS.md` 取證段）；補 38 個 transitive wheel 的 license review；EXE 打包 `--add-data` 白名單持續把關 |

> 2026-11-06：`flask`／`psutil` 已補進 `pyproject.toml` 的 `dev` extra（精確 pin 仍在
> `requirements-dev.txt`）。`tests/test_optional_extras.py` 原本只掃三個產品根目錄，
> 根目錄腳本是其盲區；本輪已把根目錄單層 `*.py` 納入掃描，並加一條「護欄自身」
> 測試釘死 `flask`／`psutil` 的 import 必須被看見（紅、綠兩向皆經負向驗證）。
> 盲區結案；但這只保證「宣告有沒有寫」，不代表根目錄腳本已在 CI 被執行或驗證過。

### lockfile 接入 CI 的取證（2026-11-06，R2 三件套）

本節對應上面 `lockfile / 精確 pin` 的 ✅。**缺下列任一件，該 ✅ 即無效（R8）**。

- **取證時間**：`2026-11-06 21:38:27 +0800`（快照生成）／`21:39:59 +0800`（定向測試）；
  另 `21:30:22` 跨平台 wheel 預檢、`21:34:07` 兩份 lock 集合比對、`21:36:27`
  excel transitive 查核，取證已寫進 commits `26bea3e`／`5887eb5`。
- **取證命令**：
  - `PYTHONIOENCODING=utf-8 "C:\Program Files\Python39\python.exe" verify_status.py`
  - `PYTHONIOENCODING=utf-8 "C:\Program Files\Python39\python.exe" -m pytest tests/test_optional_extras.py -q`
  - 快照內部實跑：`C:\Program Files\Python39\python.exe -m pytest -m not realmachine and not gp and not dist_smoke -q -p no:cacheprovider`
- **原始輸出**（逐字摘錄，完整快照見 `.tmp/status_snapshot_20261106_213951.md`）：
  ```
  **生成时间**：2026-11-06 21:38:27（GMT+8）
    - **实际 deselected：9**（pytest 摘要行报的数字，不是本工具推算的）
  - 全量（安全电池）：**0 failed / 1560 passed / 4 skipped / 9 deselected**
    - 🟢 确定性失败：0（不含已知 flaky）
  - 结果：**0 failed / 6 passed**        ← EXE 新鲜度护栏
    - **GP 引擎**：`NOT_PROBED`
  .........                                                                [100%]
  9 passed in 2.69s                     ← tests/test_optional_extras.py
  [written] .tmp\status_snapshot_20261106_213951.md
  ```
  快照 JSON 另驗：`exclusion_effective = True`、`deselected = 9`、
  `deterministic_failures = []`、`failed_ids_parse_failed = False`、
  `flaky_tokens = []`。
- **邊界（R1/R7/R8）**：`deselected = 9 ≠ 0` 證明 marker 排除生效；
  `tests/test_optional_extras.py` 9 項全綠。GP 引擎刻意 `NOT_PROBED`，**不得**
  據此宣稱真機／ArcGIS 已驗收；EXE guard 6 passed 只代表 EXE 與源碼同步。
  **本節只含本機取證**：換成 lock 後 GitHub Actions 是否安裝成功、
  `lint-fast`（ubuntu／Py3.12）是否綠，另由下一節的當期 CI run 結案；
  `26bea3e` 的 wheel 預檢只證明套件可下載，不足以代替 CI run。

### 當期 CI run 的 R2 三件套（2026-11-06 21:45–21:48 +0800）

對應上面 `lockfile / 精確 pin` 的 ✅ 由「本機」升級為「本機＋當期 CI run」。
**取證時兩支 run 的 `headSha` 皆為 `4c7fb2a2516197fa697750dc7396d2c9a394d3a9`**
（＝當時的 `HEAD`＝遠端分支 head）。**本節是時點取證，不追蹤後續 commit**：
之後的 docs-only commit 若改變 head，被取證的 `ci.yml`／lock／測試碼並未變動；
合併前最新 commit 的 checks 組成與結果，一律以 PR #18 的 `gh pr checks` 為準（#18 已於 2026-11-07 合併；合併後的 main 層級取證見下一節）。

- **取證時間**：CI `42228098878`（`push`）21:45:39 → 21:48:38 +0800；
  Dependency Audit `42228343676`（`workflow_dispatch`）21:47:29 → 21:48:11 +0800。
- **取證命令**：
  ```
  gh run view 42228098878 --log
  gh run view 42228343676 --log
  gh run view 42228098878 --json headSha,event,conclusion,jobs
  gh run view 42228343676 --json headSha,event,conclusion,jobs
  gh pr view 18 --json baseRefName,mergeable,statusCheckRollup
  ```
  原始 log：`.tmp/ci_run_42228098878.log`（626 行）／
  `.tmp/audit_run_42228343676.log`（534 行）；`.tmp/` 受 `.gitignore` 忽略。
- **原始輸出**（`[job]` 前綴僅標示所屬 job，後方為 log 內容欄逐字摘錄）：
  ```
  [快速 lint（先行燈）]   cache-dependency-path: requirements-ci.lock
  [快速 lint（先行燈）] python -m pip install -r requirements-ci.lock
  [快速 lint（先行燈）] Collecting et-xmlfile==2.0.0 (from -r requirements-ci.lock (line 27))
  [快速 lint（先行燈）] Collecting openpyxl==3.1.5 (from -r requirements-ci.lock (line 52))
  [快速 lint（先行燈）] All checks passed!
  [安全電池] python -m pip install -r requirements-ci.lock
  [安全電池] python -m pip install -e . --no-deps
  [安全電池] 排除 marker：realmachine, gp, dist_smoke
  [安全電池] Success: no issues found in 91 source files
  [安全電池] 1558 passed, 6 skipped, 9 deselected in 70.08s (0:01:10)
  [安全電池] == pre-commit gate: ALL GREEN ==
  [pip-audit + SBOM] No known vulnerabilities found, 2 ignored
  [pip-audit + SBOM] cyclonedx-py environment --output-format JSON --output-file sbom.cyclonedx.json
  [pip-audit + SBOM] Finished uploading artifact content to blob storage!
  ```
- **PR #18 checks**：`快速 lint（先行燈）`／`安全電池（Windows / Py3.9）` 兩條 `SUCCESS`；
  `baseRefName = main`、`mergeable = MERGEABLE`、`mergeStateStatus = CLEAN`。
- **邊界（R1／R7／R8）**：
  1. CI `1558 passed / 6 skipped / 9 deselected` 與本機
     `1560 passed / 4 skipped / 9 deselected` 總數同為 1564，差異是 CI runner
     平台多 skip 2 項；**不得**寫成「數字一致」，也不得當成失敗。
  2. **時點限定**：在 `4c7fb2a` 取證當下，audit 只以 `workflow_dispatch` 補跑、
     **不在 `statusCheckRollup` 上**；retarget base 到 `main` 這個動作本身不會觸發
     `dependency-audit.yml`，但**之後任一 push 會對 open PR 觸發 `pull_request`
     同步事件**。實測：head `06b293b` 的 push 同時產生 CI／Dependency Audit 的
     `pull_request` run（`42235772260`／`42235772438`），PR #18 `gh pr checks`
     變成 5 條全 pass（含 `pip-audit + SBOM`）。故「audit 不掛 checks」
     **只適用於 `4c7fb2a`，不是永久結論**；最新 checks 一律以 PR #18 為準。
  3. pip-audit 掃的是 Py3.12 裝 `.[excel,mcp]` 後的「已安裝環境」，不是
     `requirements-ci.lock` 檔；audit 綠燈不等於 lock 已被稽核。
  4. GP `NOT_PROBED`、真機 `NOT_TESTED`、EXE guard 只代表 EXE 與源碼同步。

### 合併後的 main 層級取證（2026-11-07，R2 三件套）

本節對應「只開不合併」狀態結束後的現況；**前面兩節的 `4c7fb2a`／`06b293b`
取證均為歷史時點，依 R2 保留逐字，不因合併而改寫**。

- **取證時間**：`2026-11-07T03:55:12Z～03:57:45Z`（UTC）
  ＝ `11:55:12～11:57:45 +0800`。
- **取證命令**：`gh run view 42336129970 / 42336129987 --json ...`／`--log`；
  `gh pr list --state all --limit 8 --json number,state,title`。
- **原始輸出**（逐字摘錄，完整見 `DECISIONS.md` D-035 附錄）：
  ```
  headSha d2ede03f452cc5d4352ecc406b93de6e52e608d2
  CI 42336129970 / audit 42336129987 conclusion 皆 success
  No known vulnerabilities found, 2 ignored
  Finished uploading artifact content to blob storage!
  Node.js 20 is deprecated 出現次數：0
  ```
- **合併結果**：#18 `MERGED`（`f5d32d7` 11:38:01）、#17 `MERGED`
  （`2e154cb` 11:47:29）、#20 `MERGED`（`d2ede03` 11:55:10）；
  #2／#3／#4 `CLOSED` 未合併；OPEN 只剩 #19（後續處置見下段與 D-036）。
  **本節綁定 `d2ede03` 這個時點**；之後 head 漂移時，最新 checks 依 R3
  重新生成，不回填本節（詳 `DECISIONS.md` D-035 附錄）。
- **⚠️ #19 假綠燈 → 已處置（D-036，2026-11-07）**：#19 `mypy 1.20.2` 的
  5 條 checks 全 pass，但 CI log 逐字是
  `Collecting mypy==1.19.1 (from -r requirements-ci.lock (line 48))`——
  PR 改 `requirements-dev.txt`、CI 吃 `requirements-ci.lock`，lock 沒同步，
  安全電池**沒測到升級本身**。**不得把 #19 的全綠當成 mypy 1.20.2 已在
  Py3.9 驗過**（R8）。處置：**關閉 #19 但不合併**，另加
  `tests/test_dev_pin_lock_consistency.py` 把 dev pin ↔ ci lock 的一致性
  釘成機械護欄（含 pyproject `dev` extra 名稱、`ci.yml` 真的吃 lock、
  兩條「護欄自身」測試）；不放大 dependabot ignore 到 semver-minor，
  以免 M3 升基準後連合理升級一起擋。R2 三件套（含紅綠負向驗證）見
  `DECISIONS.md` D-036 附錄。**護欄只證明宣告一致**，不證明 CI 裝到新版、
  不證明 Py3.9 可裝、不證明 pip-audit 掃過 lock 本身；Dependabot 下次
  排程仍可能重開同類 PR，但會在安全電池轉紅（已知限制）。
- **邊界**：GP `NOT_PROBED`、真機 `NOT_TESTED`、EXE guard 只代表同步；
  pip-audit 不掃 lock 本身。**不得據此宣稱 release-ready**。

### M3 — v2：放棄 ArcMap，改走 ArcGIS Pro / Python 3（最大結構性風險）

來源：`ARCH.md` §12、`PRD.md` §8.6。**這是目前唯一的存亡級風險，必須有明確里程碑，
不能只散在兩份文件的警告框裡。**

- **風險**：Python 2.7 已於 2020 EOL；ArcMap 10.x 綁 Py2.7。Esri 一旦停服/停維，
  Legacy 路徑**斷裂且無替代**。
- **觸發門檻（任一成立即啟動 M3）**：
  1. Esri 公告停止支援 ArcMap；或
  2. ArcMap 授權伺服器正式停服；或
  3. 試點客戶要求 ArcGIS Pro 支援。
- **遷移步驟**：取代 `_LEGACY_PYTHON_GLOBS` 的 Py2.7 路徑→改用 `arcgispro-py3`→
  刪除 `arcpy_legacy_*` adapter 與 bridge worker→所有 arcpy 呼叫走 Pro adapter。
- **前置缺口**：Pro adapter 目前**無真機證據**（`OSS_COMPONENTS.md`：Pro 未安裝，
  維持 UNKNOWN/DEFER）。啟動 M3 前必須先取得一台有 Pro 授權的真機。

---

## 4. 已決並執行的決策

### D-ROADMAP-01：GUI 二選一 — ✅ 已完成（2026-11-04，碼已移除）

**決議**：以**網頁測控台為唯一正式介面**；tkinter 桌面 GUI 全數移除。

落地過程：
- 第一輪（2026-11-03，PR #1）：文件先行、棄用標註（`DeprecationWarning` + 視窗標題 + 啟動器橫幅）。
- 第二輪（2026-11-04，本輪）：**全刪**——移除 16 支 root tkinter 檔（`real_flow_gui.py`／
  `real_flow_gui_main.py`／`gui_*.py`）與 `src/arcgis_automation/gui_presets.py`，連帶刪除
  9 支純 tkinter 測試（含 `test_gui_redlines.py`——其所守的 tkinter GUI 已不存在）。
  `build_exe.ps1` 不再打包 GUI exe；`validate_packaging_manifest.py` 的 `expected`、
  `test_dist_exe_smoke.py` 的入口閉包皆移除 GUI 引用；`啟動 ArcGIS 自動化操控.bat`／
  `run_full_flow.bat` 改為導向網頁測控台；`快速開始.md` 移除 tkinter 入口與分頁操作說明。

> `src/arcgis_automation/workflow/service.py`（GUI-agnostic 服務層）**保留**——續由網頁
> 測控台橋接層與其他呼叫端（`visible_qgis_project`、各測試）使用，介面與部署模型不變。

> 歷史／設計文件（`GUI_BACKEND_CONTRACTS.md`、`GUI_*`、`deliverables/*`、`project_state.md`、
> `specs/*`）為有日期的記錄，刻意不改寫；當前狀態以本 ROADMAP、`快速開始.md`、`ARCH.md`、
> `CURRENT_ARCHITECTURE.md` 為準。

> 設計系統紀律可借鏡 shadcn-ui 的 **token 化**，但**不引進 React/SaaS 技術棧**（違反 §1 非 SaaS 定位）。

---

## 5. 非目標（明確不做，並說明理由）

- **不做 SaaS / 多租戶 / 線上訂閱帳號**（open-saas 樣板不適用）——違反 §1「單機、
  離線授權、不做多人協作」。
- **不為了『用上 API』而納入 public-apis 類的公開雲端 API**（geocoding/basemap 等）
  ——會破壞 §1 的 zero-outbound 與資料最小化承諾，且可能把客戶 GIS 敏感資料送出。
  唯一可評估方向是**可離線 / 可自架**的服務，非公開雲端 API。
- **不做線上授權伺服器**（維持離線機器碼，見 `PRD.md`）。
- **不做多輪對話式追問澄清**（見 `PRD.md` §8）。

---

## 6. 文件地圖（索引，不複製內容）

| 想知道 | 看這份 |
|---|---|
| 架構決策 / 技術棧鎖定 | `ARCH.md` |
| 產品需求 / 使用者流程 | `PRD.md` |
| 商用成熟度 / 交付判定 | `COMMERCIAL_READINESS_STATUS.md`、`COMMERCIAL_RELEASE_CHECKLIST.md` |
| 當前代碼正確性狀態 | `STATUS_SNAPSHOT_*.md`（以 `verify_status.py` 生成為準） |
| OSS 元件 / 授權 / 治理缺口 | `OSS_COMPONENTS.md`、`THIRD_PARTY_LICENSES.md` |
| 已知失敗 / 教訓 | `KNOWN_FAILURES.md` |
| agent 執行規範 / 宣判衛生 | `AGENTS.md` |
| 規格切片 | `specs/` |
