# 專案狀態快照 — 2026-11-03

> 本檔為 **curated 快照**，遵守 `AGENTS.md`「宣判衛生鐵律 R1–R8」：
> 每條狀態結論都綁定「取證時間＋取證命令＋原始輸出」，不手改宣稱、不把機器運行時狀態當成代碼正確性。
> 底層原始證據由 `verify_status.py` 當場實跑產生（`.tmp/status_snapshot_20261103_211227.*`，該目錄不進版控）。

## 一、程式碼基線

| 項目 | 值 |
|---|---|
| 分支 | `main` |
| HEAD | `1c907b9`（`feat(spec-67): Ollama 真跑 Golden 評測腳本`） |
| 總 commit 數 | 154（起始 2026-08-20） |
| 上次進度文件後的新進展 | 自 2026-10-26 起 53 個 commit |

### 本階段新進展分佈（2026-10-26 起）

| 類型 | 數量 |
|---|---|
| feat | 22 |
| fix | 11 |
| docs | 10 |
| test | 3 |
| 其他（GUI 改版 / 審查 / merge / chore） | 7 |

### 近期代表性 commit

- `feat(spec-67)`：Ollama provider（Local Only zero-outbound 強制）＋ Ollama 真跑 Golden 評測腳本（real_machine）
- `feat(spec-50)`：Golden GIS Dataset 評測跑分管線（§49/§50/§51，unit 等級）
- `feat(spec-41)`：`tool_schemas` 單一真相——收斂 action 目錄 + JSON-schema 參數
- `feat(spec-40)`：Provider / Model Capability Profile
- `feat(spec-24)`：執行佇列 RuntimeLane + QueuePriority + Cancellation；per-project 互斥鎖
- `feat(spec-39)`：雲端資料最小化——路徑可逆 token 化

## 二、代碼正確性狀態（pytest 安全電池）

- **取證時間**：2026-11-03 21:12:27（GMT+8）
- **取證命令**：
  ```
  C:\Program Files\Python39\python.exe -m pytest -m "not realmachine and not gp and not dist_smoke" -q -p no:cacheprovider
  ```
- **原始結果**：**1 failed / 1639 passed / 4 skipped / 13 deselected**
  - `deselected = 13`（非 0 → marker 排除生效，符合 `verify_status.py` 自檢）

### 唯一紅燈（已判定為 load-dependent，非確定性回歸）

- `tests/test_runtime_lane.py::test_same_runtime_serialized_cross_process`
  - **取證**：2026-11-03 隔離重跑 3 次 → `1 passed`×3（`pytest <nodeid> -q` 連跑三輪）。
  - **判定**：只在全集高負載下紅、隔離下穩定綠 → 跨行程序列化鎖的負載相依抖動，**非程式碼確定性失敗**（R1）。
  - **尚未**列入 `tests/FLAKY_REGISTRY.txt`；是否正式登記為 flaky（R5）待決。

### 本次已修復的紅燈

- `tests/test_file_size_limit.py::test_no_python_file_exceeds_300_lines`
  - 原因：`tests/test_composition_root.py` 達 312 行，撞 300 行硬牆。
  - 修法：把 `build_requirement_intake`（LLM 佈線，含 §67 Ollama Local Only）7 支測試整組搬到新檔 `tests/test_composition_root_llm.py`，行為與斷言未更動；原檔降至 190 行、新檔 137 行，兩者皆過牆。**保留全部測試覆蓋，未靠刪測試過關。**
  - 驗證：`pytest tests/test_file_size_limit.py tests/test_composition_root.py tests/test_composition_root_llm.py -q` → `20 passed`（2026-11-03）。

## 三、機器運行時狀態（GP / ArcGIS 響應性）

- **GP 引擎**：`NOT_PROBED`（本輪未帶 `--probe-gp`，避免卡死可能壞掉的 GP 引擎）。
- 依 R1/R7：此項只報 `RESPONSIVE as of <ts>` 或 `STUCK/TIMED OUT`，**永不**寫「已修復 / 已解決 / 自愈」。
- 背景（見 memory）：ArcGIS 獨立 GP 曾反覆卡死，雙棲 adapter 已可切 QGIS 4.2.3 為可用引擎；此為機器層，與代碼正確性分開報告。

## 四、EXE 新鮮度護欄（dist_exe_smoke）

- **取證命令**：
  ```
  C:\Program Files\Python39\python.exe -m pytest tests/test_dist_exe_smoke.py -q -p no:cacheprovider
  ```
- **原始結果**：**2 failed / 8 passed**
- **判定**：本輪改過 src（測試拆檔），EXE 未隨之重建，護欄轉紅為**預期行為**（R6），**不是回歸**；需真機 EXE 驗收時重建即可，禁止用 `touch` 改時間戳繞過。

## 五、新鮮度

- 本快照取證於 2026-11-03 21:12，24 小時內有效（R4）。逾期須以 `verify_status.py` 重新生成。
