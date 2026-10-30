# Code Review / 驗收報告（第二輪）

## 結論

- 專案 / 版本 / commit / 變更範圍：`arcgis-automation` 0.1.0；**非 Git 追蹤狀態**（`gui-redesign/` 整目錄未納入 git，`git diff` 基線不可用，本輪以「第一輪報告所列檔案 + 本輪實際改動檔」為範圍）
- 審查判定：**PASS（限本次改動範圍）**
- 風險分級：**LOW**
- P0 / P1 / P2 / P3：**0 / 0 / 0 / 3**
- 核心阻塞與下一步（最多三項）：
  1. **無阻塞項**。第一輪 6 項發現全部 FIXED VERIFIED。
  2. 殘留 3 項 P3 進 backlog：`pyproject` 無 `[build-system]`（extras 安裝路徑未驗證）、`_read_json` 的 1MB 上限靠呼叫順序、`do_POST` 對未知路徑多讀一次 body。
  3. **審查獨立性限制**：本輪審查者與實作者為同一模型，屬自我審查。上線前建議由獨立人員做一次複核，重點看第 2 關卡（邊界）與第 6 關卡（測試是否真的會紅）。

> 宣判衛生（AGENTS.md R1/R2）：本報告所有「通過」均綁定「命令 + 原始輸出」。**ArcGIS 真機段仍為 NOT_RUN**（`import arcpy` → `RuntimeError: NotInitialized`，授權層問題，與本次改動無關），本報告不對真機可用性做任何宣稱。

## 八大關卡

| 關卡 | 狀態 | 證據 / 缺口 |
|---|---|---|
| 1 需求 | PASS | 第一輪 6 項發現逐項對應到「程式 + 測試」，見下方追蹤表；每項都有可執行的回歸測試 |
| 2 邊界 | PASS | 新增 4 案格式錯誤測試（壞 JSON／非 UTF-8／`after` 非整數／合法值不得誤擋）+ 1 案閒置連線逾時；`pytest tests/test_bridge_http_robustness.py` 5 passed |
| 3 安全 | PASS | 護欄（Host 白名單／`X-ArcGIS-Bridge`／1MB／工作區邊界）程式未改，實機重驗 403/413/400 皆如預期；`_read_json` 的「護欄必須先跑」前置條件已寫進 docstring |
| 4 效能 | PASS | 未新增熱路徑；`do_POST` 讀 body 次數不變（每請求一次）。實測開發模式橋接 1s 就緒（`/api/environment` 第 1 秒回 200） |
| 5 維護 | PASS | `http_api.py` 294→269 行（位元組進出抽成 `http_io.py` 67 行）；全專案 `.py` 均 ≤300 行（`test_file_size_limit` 綠） |
| 6 測試 | PASS | 非真機全量：**1308 passed / 3 skipped / 3 deselected**（66.63s）；`ruff check` All checks passed；`mypy` 72 files Success。**NOT RUN**：3 支 `realmachine` 測試（見未驗證範圍） |
| 7 監控 / 回滾 | N/A | 本次無部署、無遷移、無審計格式變更；`bridge_audit.log` 欄位未動 |
| 8 責任驗收 | PASS（有條件） | 條件：真機段仍 NOT_RUN、審查者=實作者。專案所有者仍需對「真機可用」另行驗收 |

## 問題清單（第一輪 6 項 — 全部 FIXED VERIFIED）

### FINDING-001 — P2 — 選用依賴未宣告，客戶裝不到也不知道缺什麼
- 位置：`pyproject.toml`、`快速開始.md`
- 現況：原 `[project]` 只有 name/version/requires-python，無 `dependencies`／`optional-dependencies`；`openpyxl`、`mcp` 是延遲 import，文件也未提。
- 修復：新增 `[project.optional-dependencies]`：`excel=["openpyxl"]`、`mcp=["mcp"]`、`console=["pywebview"]`、`dev=["pytest","ruff","mypy"]`，並顯式宣告 `dependencies = []`（核心零依賴）與「ArcPy 不經 pip」的理由。
- **本輪補漏**：第一輪漏了 `gui-redesign/bridge/run_console_gui.py:66` 的 `import webview`（套件名 `pywebview`），本輪由新測試掃出來，已補 `console` extra。
- 文件：`快速開始.md` 新增「第三步之三：選用功能與額外套件」，四列對照表（extra／套件／什麼功能／沒裝的症狀）。
- 證據：`tests/test_optional_extras.py` 8 passed（含「解析器必須真的解析到已知 extra」的反空轉守門）。
- 狀態：**FIXED VERIFIED**

### FINDING-002 — P3 — 格式錯誤裸拋 ValueError → 連線被重置
- 位置：`gui-redesign/bridge/http_api.py`（原 113、170 行）
- 現況：`int(Content-Length)`、`int(after)` 與 `json.loads` 的例外冒到 `handle_one_request`，伺服器直接關連線；客戶端只看到 RST（WinError 10054）。
- 修復：`do_POST` 改為「請求體只讀一次 + 單點 `except (TypeError, ValueError)` → 400 `{"error":"invalid JSON body"}`」；`after` 加 try/except → 400 `{"error":"after 必須是整數"}`。
- 證據（實機，`ARCGIS_BRIDGE_ENGINE=qgis` 真橋接）：
  - `POST /api/plan` body `{not json` → `HTTP/1.0 400` + `{"error": "invalid JSON body"}`
  - `GET /api/runs/x/events?after=abc` → `400` + `{"error": "after 必須是整數"}`
  - `GET /api/runs/no-such/events?after=3` → `200` + `{"events": []}`（合法值未被誤擋）
  - `POST /api/plan` 缺自定義頭 → `403`（護欄未鬆動）
- 測試：`tests/test_bridge_http_robustness.py::TestMalformedInput`（4 案）
- 狀態：**FIXED VERIFIED**

### FINDING-003 — P3 — Handler 無 socket 逾時，半開連線永不回收
- 位置：`gui-redesign/bridge/http_api.py:53`
- 修復：`Handler.timeout = 30`，並註明 `handle_one_request` 會把 `socket.timeout` 轉成 `close_connection`，只影響半開連線。
- 證據：`tests/test_bridge_http_robustness.py::TestConnectionTimeout::test_idle_connection_is_closed` — 送完整請求行但標頭永不結束，把 timeout 暫時改成 0.5s，斷言伺服器在 5s 內自行收線（實測 <1s）。
- 狀態：**FIXED VERIFIED**

### FINDING-004 — P3 — `backend` 欄位語義不清（易被讀成健康狀態）
- 位置：`gui-redesign/bridge/engines.py:environment_snapshot`
- 修復：docstring 增「欄位語義」段：`available` 是唯一權威健康旗標；`backend` 只描述引擎家族，不代表健康。
- 測試（3 案，`tests/test_bridge_qgis_engine.py`）：QGIS 不可用 → `engines.qgis.available is False`；arcmap 不可用時 `backend` 仍為 `"arcmap"`（不得沿用主編排器的 `qgis`）；不存在的安裝根 → `probe_qgis` 回 `available=False` + `error` 且不拋例外。
- 狀態：**FIXED VERIFIED**

### FINDING-005 — P3 — AGENTS.md 宣稱存在 raw ArcPy 開關，實際沒有
- 位置：`AGENTS.md:7`
- 證據：全專案 `ARCMAP_ALLOW_RAW_ARCPY` 只出現在 `arcmap_mcp_server/diagnostics.py:59`（讀值回顯為 `raw_arcpy_enabled` 欄位）與 `.tmp/` 探針；`src/` 無任何 gate。
- 修復：改為「本專案不提供任意 ArcPy 執行入口；`ARCMAP_ALLOW_RAW_ARCPY` 僅是診斷回報欄位…不得當成可用的開關」。
- 狀態：**FIXED VERIFIED**

### FINDING-006 — P3 — HTTP 層直接讀 orchestrator 私有 `_run_store`
- 位置：`gui-redesign/bridge/http_api.py:171` → `gui-redesign/bridge/service.py:replay_events`
- 修復：新增 `Bridge.replay_events(run_id, after=0)`（業務層是唯一碰 RunStore 的地方，符合 `GUI_BACKEND_CONTRACTS.md §3`）；HTTP 層改呼叫它。
- 證據：`/api/runs/no-such/events?after=3` → 200 空事件流（未知 run 不拋例外，`RunStore.replay_events` 本來就回空清單）。
- 狀態：**FIXED VERIFIED**

## 本輪新發現（皆 P3，不阻塞）

### R2-FINDING-001 — P3 — `pyproject.toml` 無 `[build-system]`／套件發現設定
- 位置：`pyproject.toml`
- 影響：`[project.optional-dependencies]` 目前是「metadata + 文件契約」，`pip install ".[excel]"` 這種 extras 安裝路徑**未驗證**（缺 build backend 與 packages 設定，setuptools 自動發現可能報錯）。文件刻意避開此路徑，改寫成 `pip install openpyxl`。
- 建議：若要正式支援 extras，補 `[build-system]` + `[tool.setuptools] packages`；否則在 `pyproject.toml` 加一行註明「extras 供文件與工具讀取，安裝請直接 pip install 套件名」。
- 狀態：**OPEN**（本輪只記錄，未改）

### R2-FINDING-002 — P3 — `_read_json` 的 1MB 上限靠呼叫順序保證
- 位置：`gui-redesign/bridge/http_io.py:_read_json`
- 影響：上限由 `_guard_request(post=True)` 負責；`_read_json` 只信任 `Content-Length` 照讀。目前兩個入口都先跑護欄（且有 4 支護欄測試釘住），但**沒有機械護欄阻止未來新增端點時把 `_read_json` 放在護欄之前**。
- 現況處置：已在 docstring 寫明前置條件。
- 建議：若要多一層保險，在 `_read_json` 內加 `if length > MAX_BODY_BYTES: raise ValueError`（需把常數搬到 `http_io.py`）。
- 狀態：**OPEN**

### R2-FINDING-003 — P3 — `do_POST` 對未知路徑也會解析 body（行為變化備查）
- 位置：`gui-redesign/bridge/http_api.py:157-160`
- 差異：修正前未知 POST 路徑不讀 body 直接 404；現在先讀 body 再 404。body 受 1MB 護欄約束，無安全影響，屬語義變化，記錄備查。
- 狀態：**ACCEPTED（不改）**

## 驗證記錄

| 檢查項目 | 命令 | 結果 | 重要輸出 / 原因 |
|---|---|---|---|
| 非真機全量測試 | `"C:\Program Files\Python39\python.exe" -m pytest tests/ arcmap_mcp_server/tests -q -m "not realmachine"` | **PASS** | `1308 passed, 3 skipped, 3 deselected, 3 warnings in 66.63s` |
| 全量測試（含真機標記） | 同上，去掉 `-m` | **3 FAILED**（環境） | 3 支全為 `realmachine`：`test_realmachine_scripts_wired` 2 案、`test_runner_error_reporting` 1 案 |
| 真機失敗根因取證 | `C:\Python27\ArcGIS10.4\python.exe -c "import arcpy; print(arcpy.ProductInfo())"` | **確認環境故障** | `RuntimeError: NotInitialized`（`arcpy/geoprocessing/_base.py:563`）；驗收腳本自述 `"arcpy 不可用（… -c 'import arcpy' 失敗）"` |
| 靜態檢查 | `python -m ruff check <9 個改動檔>` | **PASS** | `All checks passed!` |
| 型別檢查 | `python -m mypy` | **PASS** | `Success: no issues found in 72 source files` |
| 檔案行數上限 | `pytest tests/test_file_size_limit.py`（含在全量內） | **PASS** | 最大 `service.py` 293 行；`http_api.py` 269、`conftest.py` 131、`test_bridge_qgis_engine.py` 296 |
| 橋接實機冒煙 | `ARCGIS_BRIDGE_ENGINE=qgis <py3.13> gui-redesign/bridge/run_bridge.py` | **PASS** | 1s 就緒；`/api/environment` 回 `engines.arcmap.available=false`、`engines.qgis.available=true`（root `D:\安裝位置`，`QGIS 4.2.3-Belém do Pará`）；`/api/plan` 回 digest；`/api/runs` 50 筆；`/api/diagnostics` 正常 |
| 護欄實機複驗 | `curl` 對 8765（見 FINDING-002 證據） | **PASS** | 400 / 400 / 200 / 403 全部如預期 |
| 埠釋放 | `netstat -ano \| grep :8765` | **PASS** | 僅 TIME_WAIT，無 LISTENING（無孤兒行程） |
| ArcGIS 真機驗收 | `tests/realmachine_*.py` | **NOT RUN** | ArcPy 授權層 `NotInitialized`，與本次改動無關 |

## 需求追蹤

| 發現 ID | 對應程式 | 對應測試 | 結論 |
|---|---|---|---|
| FINDING-001 (P2) | `pyproject.toml`、`快速開始.md` | `tests/test_optional_extras.py`（8 案） | FIXED VERIFIED |
| FINDING-002 (P3) | `http_api.py:139-142,157-160` | `tests/test_bridge_http_robustness.py::TestMalformedInput`（4 案） | FIXED VERIFIED |
| FINDING-003 (P3) | `http_api.py:53` | `test_bridge_http_robustness.py::TestConnectionTimeout`（1 案） | FIXED VERIFIED |
| FINDING-004 (P3) | `engines.py:environment_snapshot` | `test_bridge_qgis_engine.py`（3 案） | FIXED VERIFIED |
| FINDING-005 (P3) | `AGENTS.md:7` | 文件類，以 grep 取證（無 gate 程式碼） | FIXED VERIFIED |
| FINDING-006 (P3) | `service.py:Bridge.replay_events` | `test_bridge_http_robustness.py::test_numeric_after_still_returns_200` + 既有 `/api/runs` 測試 | FIXED VERIFIED |

## 未驗證範圍、限制與風險接受

- **ArcGIS 真機段 NOT_RUN**：`import arcpy` 仍 `RuntimeError: NotInitialized`（授權層，10-26 起）。所有涉及 ArcMap 的驗收（含 3 支 `realmachine` 測試）不構成本次改動的回歸，但也不構成「真機可用」的證據。
- **審查者＝實作者**：本次為自我審查，缺少獨立視角。建議上線前由他人複核第 2／6 關卡。
- **`pip install .[excel]` 未驗證**（R2-FINDING-001）。
- **第一輪報告的盲區已補一項**：`pywebview` 未宣告依賴是原報告漏報，本輪由新測試掃出。這說明「靠人工盤點依賴」會漏，機械掃描才有覆蓋。
- 測試環境噪音：`pytest` 結束時 `atexit` 對 `pytest-of-Tong` 目錄的 `PermissionError`，與本專案程式無關，全量跑都會出現。

## 交付決策與責任

- 阻擋交付的事項：**無**（P0/P1/P2 = 0）。
- 可延期的事項：R2-FINDING-001／002（P3，建議 owner：後續維護者）、R2-FINDING-003（已接受，不需處理）。
- 人工核准需求：ArcGIS 真機可用性驗收需在授權恢復後另行執行 `tests/realmachine_*.py` 並留三件套（時間／命令／原始輸出）；在那之前任何「真機已可用」的宣稱都應被打回（AGENTS.md R2/R8）。
