# Code Review / 驗收報告

> 審查方法：`universal-code-review` skill（八大關卡 + 風險分級 + 證據綁定）
> 審查時間：2026-10-29 20:35–20:50（GMT+8）
> 審查者：獨立審查（與實作者分離）

## 結論

- **專案 / 版本 / 變更範圍**：`arcgis-automation` @ `9593da4`（HEAD）＋工作區未提交改動：
  - `gui-redesign/bridge/engines.py`、`service.py`（本輪啟動加速改動，+41/−20 行）
  - 新增 `gui-redesign/bridge/start_bridge_dev.bat`、`scripts/restore_arcgis_daemon.{ps1,cmd}`
  - 未追蹤：`.tmp_lm_backup/`、`.tmp_lm_orig/`（ArcGIS daemon 還原用素材）
- **審查判定**：**CONDITIONAL**
- **風險分級**：**MODERATE**
- **P0 / P1 / P2 / P3**：**0 / 0 / 1 / 5**
- **核心阻塞與下一步（最多三項）**：
  1. 無 P0／P1，不阻擋繼續開發；但 **P2-1 依賴未宣告且無鎖定檔**，阻擋「可重現交付」。
  2. ArcGIS 真機段維持 **NOT_RUN**（機器授權層問題，非程式缺陷）。
  3. SkillSpector 對本專案**結構性不適用**（見專節），其輸出不可作為放行或阻擋依據。

## 八大關卡

| 關卡 | 狀態 | 證據 / 缺口 |
|---|---|---|
| 1 需求 | UNVERIFIED | 無正式需求規格書；以 `AGENTS.md`／`DECISIONS.md`／`GUI_BACKEND_CONTRACTS.md` 為事實來源。本輪僅驗證「QGIS 開發鏈可用」與本次改動 |
| 2 邊界 | PASS（有缺口） | 工作區邊界 `is_path_within` 走 `normcase+realpath`，詞法穿越／UNC／大小寫皆正確；畸形請求實測見 FINDING-002/003 |
| 3 安全 | PASS（有缺口） | Host 白名單、`X-ArcGIS-Bridge: 1`、1MB 上限、兩段式 digest、審計日誌皆實測有效；`shell=True`／`os.system`／硬編碼密鑰 **0 命中** |
| 4 效能 | PASS | 啟動 12.29s → **1.04s**（量測見驗證記錄） |
| 5 維護 | PASS（有缺口） | 300 行硬上限守住（`service.py` 288、`engines.py` 180）；私有屬性穿透見 FINDING-006 |
| 6 測試 | PASS | `1168 passed / 4 skipped / 0 failed`（84.90s） |
| 7 監控回滾 | PASS | `bridge_audit.log` 記 digest/核准者/風險；授權失敗 exit code 2；daemon 還原含備份＋自動回滾 |
| 8 責任驗收 | CONDITIONAL | 見「交付決策」 |

## 問題清單（按 P0→P3 排序）

### FINDING-001 — P2 — 執行期依賴未宣告、無鎖定檔
- **位置**：`pyproject.toml`（`[project]` 僅有 `requires-python`，無 `dependencies`）
- **需求／預期行為**：商業交付需可重現安裝；`快速開始.md` 應能引導使用者備妥環境。
- **現況／影響**：實際使用 `openpyxl`（`arcpy_legacy_bridge_adapter.py:38`、`xy_table_prep.py:31`）與
  `mcp`（`arcmap_mcp_server/server.py:49`），兩者皆有 `try/except` 降級，但**未列入任何宣告**；
  無 `requirements.txt`、無 lock 檔。新機器無法得知要裝什麼才能啟用 Excel 匯入與 MCP 功能。
- **證據**：
  ```
  $ grep -nE "^\[project\]|^dependencies" pyproject.toml
  1:[project]
  4:requires-python = ">=3.9"
  $ ls requirements*.txt *.lock
  （無）
  ```
- **建議最小修復**：`pyproject.toml` 補 `[project.optional-dependencies]`（`excel = ["openpyxl"]`、
  `mcp = ["mcp"]`），並在 `快速開始.md` 標明哪個功能需要哪個 extra。
- **應補測試**：文件與 `pyproject` 一致性檢查（可加進既有 `tests/` 的設定類測試）。
- **狀態**：OPEN

### FINDING-002 — P3 — 非數字 `Content-Length` / `after` 造成連線重置而非 400
- **位置**：`gui-redesign/bridge/http_api.py:113`（`_read_json`）、`:170`（`after = int(...)`）
- **需求／預期行為**：`http_api.py` docstring 自述「4xx 穩定送達」（B-2 的目標）。
- **現況／影響**：`_guard_request` 用 `try/except ValueError` 把非數字長度當 0 放行，但
  `_read_json` 再 `int()` 一次就拋 `ValueError`，未捕捉 → 連線被重置、日誌留 traceback。
  同樣的 `int(qs.get("after"))` 在 `/api/runs/<rid>/events?after=abc` 上重現。
- **證據**（實測，服務存活，僅該請求失敗）：
  ```
  GET /api/runs/abc/events?after=notanumber   -> HTTP 000, curl exit 52（連線重置）
  POST /api/plan  Content-Length: abc          -> HTTP 000, curl exit 52
  GET /api/environment（對照）                  -> HTTP 200
  日誌：http_api.py:113 ValueError: invalid literal for int() with base 10: 'abc'
  ```
- **建議最小修復**：`_read_json` 內改 `try: length = int(...) except (TypeError, ValueError): raise BadRequest`，
  由呼叫端回 400；`after` 用同樣方式夾成 400。
- **應補測試**：`tests/test_bridge_http_guards.py` 加兩案（非數字 Content-Length、非數字 after）斷言 400。
- **狀態**：OPEN

### FINDING-003 — P3 — Handler 無 socket timeout，宣告長度不送 body 可佔用執行緒
- **位置**：`gui-redesign/bridge/http_api.py:46`（`class Handler`，未設 `timeout`）
- **需求／預期行為**：本機 GUI 服務不應被單一連線長期佔住。
- **現況／影響**：`ThreadingHTTPServer` 每連線一執行緒，`rfile.read(length)` 無截止時間。
  宣告 `Content-Length: 3` 但不送 body，請求可長期懸掛（實測 6s 無回應，未自行結束）。
  影響限本機（服務綁 `127.0.0.1`），且需先過自訂頭檢查。
- **證據**：
  ```
  CL=-5  -> 立即關閉         CL=0 -> HTTP 200
  CL=3   -> TIMEOUT 6.01s（連線卡住）
  ```
- **建議最小修復**：`Handler` 加 `timeout = 30`（`BaseHTTPRequestHandler` 原生支援）。
- **應補測試**：可加一個「宣告 body 但不送，30s 後被關閉」的慢測試（標 `slow`）。
- **狀態**：OPEN

### FINDING-004 — P3 — `backend` 欄位語義易誤讀（無效 QGIS 根仍回 `qgis`）
- **位置**：`gui-redesign/bridge/engines.py`（`build_primary_orchestrator` 回傳的 profile）
- **現況／影響**：`ARCGIS_BRIDGE_ENGINE=qgis` ＋ `ARCGIS_QGIS_ROOT=Z:\no_such_qgis` 時
  `Bridge()` 不報錯、`profile.backend` 仍為 `qgis`。真實健康狀態要看
  `engines.qgis.available`（此時正確為 `false`）。`backend` 是「編排器家族」不是「可用性」，
  名稱容易讓下游誤判。
- **證據**：
  ```
  $ ARCGIS_BRIDGE_ENGINE=qgis ARCGIS_QGIS_ROOT="Z:\no_such_qgis" python -c "... Bridge()"
  NO RAISE; backend = qgis
  ```
  安全性未受影響：`resolve_engine()` 在 plan 階段仍會因 qgis 不可用而明確報錯（既有測試覆蓋）。
- **建議最小修復**：`environment_snapshot` 已用 `arcpy_available` 把關 arcmap；對 qgis 亦
  以 `available` 為唯一權威，並在 `backend` 旁補註「family, not health」。
- **應補測試**：斷言無效 QGIS 根時 `engines.qgis.available is False`（可能已存在）。
- **狀態**：OPEN

### FINDING-005 — P3 — `ARCMAP_ALLOW_RAW_ARCPY` 與 AGENTS.md 敘述漂移
- **位置**：`arcmap_mcp_server/diagnostics.py:59`（唯一讀取點）
- **現況**：`AGENTS.md` 寫「只有明確授權的測試環境可開啟 raw execution」，讀起來像存在一個閘門；
  實際上該變數**只被 diagnostics 回報**，無任何強制點——因為專案根本沒有暴露任意執行的工具
  （`tests/test_arcmap_mcp_server_server.py:219` 斷言 `server` 沒有 `execute_raw_arcpy`）。
  結論是「沒有風險面，但文件暗示了一個不存在的開關」。
- **建議最小修復**：`AGENTS.md` 該句改為「本專案不提供任意 ArcPy 執行入口；
  `ARCMAP_ALLOW_RAW_ARCPY` 僅作為診斷回報欄位」。
- **狀態**：OPEN

### FINDING-006 — P3 — HTTP 層直接取用私有屬性
- **位置**：`gui-redesign/bridge/http_api.py:171`（`self.bridge.orchestrator._run_store`）
- **現況／影響**：跨越 `Bridge` 封裝邊界取 `_run_store`；`GUI_BACKEND_CONTRACTS.md §3`
  要求只有 service 層碰 RunStore。目前可用但重構時易斷。
- **建議最小修復**：`Bridge` 增 `replay_events(rid, after)` 方法，路由層只呼叫公開介面。
- **狀態**：OPEN

## SkillSpector（NVIDIA）安全掃描

**安裝**：`uv tool install git+https://github.com/NVIDIA/skillspector.git` → `skillspector 2.12.0`（成功）。

**結構性限制（實測）**：此工具掃的是 **AI agent skill 套件**，要求 `SKILL.md`：

| 目標 | 結果 |
|---|---|
| 專案根（無 `SKILL.md`） | `Warning: Skill discovery was incomplete; continuing with a bounded scan and reporting partial coverage`，40s 內無結論 |
| `src/`（無 `SKILL.md`） | **完全無輸出** |
| `.tmp/oil-ui-skill/`（真 skill） | 可掃，但 17 個分析器有 **11 個 `degraded`** |

**對 `.tmp/oil-ui-skill` 的結果**：`risk_score=100`、`recommendation=DO_NOT_INSTALL`、152 筆發現
（1 CRITICAL / 42 HIGH / 109 MEDIUM）。**人工核實後判定為低信號，不予採用**：

- **131/152（86%）落在 `tests/`**，`tests/test_shoot.py` 一個檔就佔 105 筆——測試碼用
  `subprocess`／暫存檔本來就會命中，屬典型誤報。
- **唯一 CRITICAL**（`scripts/check_update.py:111`「憑證或環境變數流向網路」）經讀碼核實為
  **誤報**：該處是 `urllib.request.Request(API + "/api/store/versions", headers={"User-Agent": ...})`，
  送的是常數 URL 與固定 User-Agent，**不涉及任何憑證或環境變數**。
- HIGH 類「MCP Least Privilege」是「宣告的 `allowed-tools` 未涵蓋實際能力」，屬**中繼資料完整性**，非漏洞。
- 11/17 分析器 `degraded` 表示覆蓋不完整，分數 100 不宜當作結論。

**結論**：SkillSpector 對本專案**不適用**（目標型態不符），且在本專案唯一可掃的 skill 上
給出高誤報率結果。**不以它作為放行或阻擋依據**；本報告的安全結論改以人工讀碼＋實測為準。

## 驗證記錄

| 檢查項目 | 命令 | 結果 | 重要輸出 |
|---|---|---|---|
| 完整測試套件 | `C:\Program Files\Python39\python.exe -m pytest tests/ --ignore=tests/test_realmachine_scripts_wired.py -q` | **PASS** | `1168 passed, 4 skipped, 0 failed in 84.90s` |
| 啟動耗時（dev） | 起 `run_bridge.py` 並輪詢 8765 | **PASS** | `READY in 1.04s`；`/api/environment` 0.05s |
| 啟動耗時（預設） | 同上，不設 `ARCGIS_BRIDGE_ENGINE` | PASS | `8.78s`，仍正確降級 `backend=qgis` |
| 端到端 GP | plan→execute→輪詢→`ogrinfo -so` | **PASS** | `succeeded`／`runtime=qgis`／`Geometry: Polygon`／`Feature Count: 2` |
| 行數上限 | `tests/test_file_size_limit.py` | **PASS** | `service.py` 288、`engines.py` 180 |
| 危險呼叫掃描 | `grep -rn "shell=True\|os.system\|os.popen\|eval(\|exec("` | PASS | 僅 `runner_template.py:78` 的 `exec(compile(...))`（內部組裝的程式碼，非使用者輸入） |
| 硬編碼密鑰 | `grep -rniE "(api[_-]?key|secret|password|token)\s*=\s*['\"][A-Za-z0-9_-]{16,}"` | PASS | 0 命中 |
| 服務綁定位址 | 讀 `http_api.main()` | **PASS** | `ThreadingHTTPServer(("127.0.0.1", PORT), Handler)` — 僅迴環 |
| 畸形請求 | 見 FINDING-002/003 | FAIL（P3） | 連線重置／懸掛 |
| SkillSpector | `skillspector scan ... --no-llm` | **NOT APPLICABLE** | 見專節 |
| ArcGIS 真機段 | `tests/realmachine_*.py` | **NOT RUN** | 機器授權層 `NotLicensed`，與本次改動無關 |

## 未驗證範圍、限制與風險接受

- **ArcGIS 真機 GP 全鏈**：NOT RUN。`arcpy` 在 import 期即 `NotInitialized`（`CheckProduct` 回
  `NotLicensed`），屬機器授權狀態，非程式缺陷。ArcGIS 段程式碼僅有單元／整合層證據。
- **需求對齊**：無正式需求文件，關卡 1 判 UNVERIFIED；本輪只審查本次改動與可觀測行為。
- **已記錄並接受的限制**：`workspace_paths.py` 自述「Py2.7 的 `realpath` 不解析
  symlink／junction，邊界檢查對 reparse point 為 best-effort」，並給出威脅模型
  （能建 symlink 者已具備等效寫入權限）。**接受**，不列為缺陷。
- **LLM 相關路徑**：未驗證（需外部 API 通道）。

## 交付決策與責任

- **阻擋交付的事項**：
  1. **FINDING-001（P2）** 依賴未宣告、無鎖定檔 → 交付前必須補 `optional-dependencies` 與安裝說明。
  2. **ArcGIS 真機驗證 NOT_RUN** → `AGENTS.md` 的證據等級要求下，ArcGIS 段不得宣稱完成。
- **可延期的事項**：FINDING-002～006（皆 P3，本機服務、無資料外洩面），建議排入下一輪；
  FINDING-003 修復成本最低（一行 `timeout`），建議優先。
- **人工核准需求**：本次改動（啟動加速）已由專案所有者要求並經端到端回歸；正式交付仍需
  專案所有者對「ArcGIS 段 NOT_RUN」明確簽核。
- **責任**：本報告僅覆蓋上列範圍與命令；未執行項不得視為通過。生產驗收責任仍在專案所有者。
