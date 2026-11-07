# ArcGIS 自動化專案 Agent 規範

## 執行原則

- 所有正式工作流必須先通過 `read_state`、預覽與人工確認，才能寫入 ArcMap 專案。
- 不得把 mock、文件或單元測試結果當成 ArcMap 真機成功。
- 本專案不提供任意 ArcPy 執行入口；`ARCMAP_ALLOW_RAW_ARCPY` 僅是診斷回報欄位（`arcmap_mcp_server/diagnostics.py` 讀取後回顯），不開啟任何執行通道，不得當成可用的開關。
- 所有輸入與輸出路徑必須限制在工作區，禁止路徑穿越與未確認覆寫。
- agent 發現 blocker 時，工作流不得進入 `confirm_commit`。
- 每次 agent 執行必須留下規範 hash、角色、結果與阻擋原因。

## 必要角色

- `code_review`：檢查工作流結構、可維護性與錯誤處理。
- `security_audit`：檢查任意執行、路徑、覆寫與資料外洩風險。
- `data_quality_check`：檢查輸入資料、欄位、座標系統與輸出契約。
- `workflow_validation`：檢查 DAG、依賴、批次與失敗恢復。
- `test_generation`：產生邊界、錯誤與真機驗證案例。

## 證據等級

`real_machine` 高於 `integration`，`integration` 高於 `unit`，`unit` 高於 `mock`，`documentation` 不得單獨宣稱功能完成。

## 宣判卫生铁律（VERDICT HYGIENE）

為防止「很多沒解決卻顯示解決」的過斷言復發，下列八條為**硬規則**，任何狀態宣稱都必須遵守：

- **R1 機器運行時狀態 ≠ 代碼正確性**：GP / ArcGIS 響應性是揮發性的（曾反覆卡死→自癒），代碼正確性才可復現。兩者嚴格分開報告。
- **R2 三件套取證**：每條「通過 / 解決」結論必須綁定 `取證時間 + 取證命令 + 原始輸出`；缺任一即視為無效宣稱。
- **R3 狀態靠生成、不靠斷言**：統一用 `python verify_status.py [--probe-gp]` 產出**帶時間戳**的狀態快照；口頭「全綠」不被接受。
- **R4 新鮮度過期**：任何狀態快照 > 24h 自動標 `STALE`；review / CI 必須重生成。
- **R5 Flaky 隔離**：已知 flaky 入 `tests/FLAKY_REGISTRY.txt`，**不計入「全綠」**，單列跟蹤並記錄 flake 率。
- **R6 EXE 護欄常識**：`dist_exe_smoke` 在改 src 後變紅是**預期行為**（護欄要求 EXE 不落後源碼），重建即可，**不是回歸**；禁止用 `touch` 改 EXE 時間戳繞過。
- **R7 瞬態故障只描述、不宣判**：GP 卡死只能記「as of HH:MM 卡死，依賴機器層恢復（ArcMap GUI / 重啟 License Manager / Repair）」，**禁止**寫「已修復 / 已解決 / 自愈」。
- **R8 審查門**：任何狀態宣稱缺 R2 三件套或過期（R4），review 必須打回，不得在「未驗證」上蓋通過章。

## 測試全集（單一命令）

「全集」只有一條命令，就是**不帶路徑**的 `pytest`：

```
"C:\Program Files\Python39\python.exe" -m pytest -q
```

不帶路徑是硬要求：`pyproject.toml` 的 `testpaths` 同時含 `tests` 與
`arcmap_mcp_server/tests`，寫成 `pytest tests/` 只收前者。2026-10-29 實測全集
**1415** 項、`pytest tests/` **1291** 項——那 124 項巢狀測試曾長期不在狀態快照裡。

三個變體（都是全集減去某些 marker，差額必須可數）：

| 用途 | 命令 | 排除 |
|---|---|---|
| 狀態快照（安全電池） | `python verify_status.py` | `realmachine` / `gp` / `dist_smoke` |
| commit 前 | `python scripts/precommit_gate.py` | 同上 ＋ `FLAKY_REGISTRY.txt` |
| 真機 / EXE | `pytest -m realmachine -q`、`pytest -m dist_smoke -q` | 反向只跑被排除的 |

> **工具版本由直譯器決定，不由 PATH（D-038）**：`precommit_gate.py` 的三個工具
> 都以 `sys.executable -m` 呼叫，所以「跑 gate 的 Python」就是「跑 ruff／mypy／pytest
> 的 Python」。本機基准是 Py3.9；若直譯器缺這三個模組，gate 會直接 fail-closed
> 回 2 並印出提示，不會讓 INTERNALERROR 冒充測試失敗。因此本機 commit 只需把
> Py3.9 放在 PATH 最前（`PATH="/c/Program Files/Python39:$PATH" PYTHONIOENCODING=utf-8`），
> **不再需要**連兩個 Scripts 目錄一起置前。
>
> **hook 是版本控管內的單一來源（D-039）**：模板＝`.githooks/pre-commit`（有執行位元），
> 每個 clone 跑一次 `python scripts/install_hooks.py` 設定 `core.hooksPath=.githooks`；
> 不要再改 `.git/hooks/` 裡的舊副本（它不被追蹤、且會被 hooksPath 蓋過）。
> 護欄 `tests/test_precommit_hook_is_managed.py` 只保證模板存在／被追蹤／可執行／
> 只委派給單一 gate，**不保證**每台開發機真的跑過安裝器（本機 `.git/config` 不在版控），
> 也**不代表 CI 跑 hook**——CI 是直接呼叫 `scripts/precommit_gate.py`。

`verify_status.py` 會把 `deselected` 實測數字印進快照；**看到 0 就是排除項沒生效**
（marker 被改名或 pytest 崩在收集階段），該快照不可作為全綠依據。

> ⚠️ **全集會驅動真機，卡住是預期行為。**
> 上面的「全集」命令**不做任何排除**，因此會跑進 `realmachine` 標記的那批測試——
> 它們以 subprocess 驅動真機驗收腳本，ArcGIS GP 引擎卡死時整輪會掛到 **900 秒
> 逾時**。GP 引擎是否可用取決於當下機器狀態，不是程式碼的對錯（R1）。
> **日常請用安全電池**（`python verify_status.py` 或 `python scripts/precommit_gate.py`），
> 兩者都排除真機／GP／EXE 三類，`deselected` 數字會把差額印出來。
> 只有在明確要做真機驗收時才跑全集，並且預期它可能停在那裡。
