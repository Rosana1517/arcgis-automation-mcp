# B1/B2 執行紀錄：EXE 重建、打包缺陷修復與冒煙護欄（2026-10-21）

**日期**：2026-10-21
**行動項**：第二梯次 B1（以現碼重建兩顆 EXE 並真機驗收）／B2（EXE 冒煙測試入 `tests/`）
**性質**：工程執行＋真機驗收（單一工作站；非隔離第二台機器，見 §5 限制）
**依據**：`deliverables/gstack/commercialization-readiness-gap-2026-10-20.md` §6 行動清單

---

## 📌 TL;DR

- **兩顆 EXE 已用現碼重建**（Py3.9 + PyInstaller 6.22.2），落後來源數從 **59 → 0**；時間戳 2026-10-21 19:59。
- **重建當場抓到一個真缺陷並修掉**：`build_exe.ps1` 的 `--add-data` 漏列 8 個 worker 端模組（`workspace_paths.py` 第一個炸），Py2.7 worker `ImportError`——與 2026-08-29 那次同型，此前的 EXE **從來沒通過過 GP 健康檢查**。
- **A3 的交付缺口也一併補上**：frozen 後 secret 只在 `_MEIPASS` 找，客戶機上的 exe 永遠拿不到金鑰；已改為「exe 同目錄」候選，真機三件套（exe＋`license.key`＋`license-secret.key`）實測通過。
- **真機全鏈跑到「GP 健康檢查通過」**（授權→環境偵測→GP 健檢全過）；後段 LLM 規劃因上游 `agnes-2.0-flash` 通道故障（HTTP 500／429）記 **NOT_RUN**，未假造。
- 新增 14 支迴歸測試（3 個新檔），全量迴歸見 §6。

---

## 1. 起點：EXE 落後 59 個原始碼檔

```
$ ls -la dist/
-rwxr-xr-x 30162166 Oct  6 19:03 arcgis_automation_smoke_test_cli.exe
-rwxr-xr-x 33088282 Oct  6 19:02 arcgis_automation_smoke_test_gui.exe

$ find src arcmap_mcp_server -name "*.py" -newer dist/arcgis_automation_smoke_test_cli.exe | wc -l
59
```

`dist/` 自 2026-10-06 起從未重建，其間 `src/`＋`arcmap_mcp_server/` 有 59 個 `.py` 改動（含 A1–A5 全部授權與安全修補），全專案零測試啟動過這兩顆 EXE。

---

## 2. 重建

建置環境：**只有 Py3.9 裝有 PyInstaller 6.22.2**（託管 Py3.13 沒有），因此以 Py3.9 建置：

```powershell
$env:PATH = "C:\Program Files\Python39;$env:PATH"; & ".\build_exe.ps1" -DistPath "dist-b1"
```

產物（`dist-b1/`，隨後複製到 `dist/`；已用 sha256 驗證兩處位元組相同後移除中繼目錄 `dist-b1/`）：

| 檔案 | 位元組 | sha256（前 16） | 時間戳 |
|---|---|---|---|
| `arcgis_automation_smoke_test_cli.exe` | 29,222,294 | `18ca3c36b36488ec` | 2026-10-21 19:59 |
| `arcgis_automation_smoke_test_gui.exe` | 32,148,713 | `760939ec55523b9d` | 2026-10-21 19:59 |

落後來源數復查：`0`（兩顆皆比所有會進 bundle 的原始碼新）。

---

## 3. 真機驗收抓到缺陷一：`--add-data` 漏列 8 個 worker 模組

第一次用重建後的 EXE 跑全鏈，在 GP 健康檢查就死：

```
File "C:\Users\Tong\AppData\Local\Temp\_MEI000051142\arcgis_automation\legacy_bridge_worker.py", line 20
    from arcgis_automation.adapters.arcpy_adapter_utils import MissingSeedProjectError
  File "...\_MEI000051142\arcgis_automation\adapters\arcpy_adapter_utils.py", line 15
    from arcgis_automation.workspace_paths import ensure_path_within_workspace
ImportError: No module named workspace_paths
```

**根因**：PyInstaller 把模組編進 PYZ（Py3 端用得到），但 ArcMap 的 Py2.7 worker 是**外部行程**，只認磁碟上真實存在的 `.py`，必須靠 `--add-data` 明確列出。`build_exe.ps1` 的清單是手工維護的，`workspace_paths.py` 等模組從未被加入。

**沒有逐個試誤**，而是以 AST 走 `legacy_bridge_worker.py` 的 `arcgis_automation.*` import 閉包，與腳本清單做差集，一次算出全部 8 個缺失：

```
src/arcgis_automation/workspace_paths.py
src/arcgis_automation/errors.py
src/arcgis_automation/legacy_bridge_diagnostics.py
src/arcgis_automation/legacy_bridge_gp_diagnostics.py
src/arcgis_automation/adapters/arcpy_legacy_adapter_ops.py
src/arcgis_automation/adapters/arcpy_legacy_kml_fallback.py
src/arcgis_automation/adapters/arcpy_legacy_spec_paths.py
src/arcgis_automation/adapters/arcpy_legacy_xy_table.py
```

已補進 `build_exe.ps1` 的 `$allArcGisData`，並把註解從「必須手動同步」改為指向新的機械護欄。

**這是同一型事故的第三次**（2026-08-29 `arcpy_legacy_data_sources.py`、2026-08-31 兩個 adapter、本次 8 個）。根因是手工清單，因此新增 `tests/test_build_exe_data_coverage.py`（3 案）把閉包比對變成機械約束——漏一個就紅，並列出漏了誰。

---

## 4. 真機驗收抓到缺陷二：frozen 後 secret 無處可尋（A3 的交付缺口）

`licensing.get_secret()` 原本只在兩處找金鑰：環境變數、`Path(__file__).parent`。但 frozen 後 `__file__` 指向 `_MEIPASS` 暫存解壓目錄，而 `--add-data` 刻意不把金鑰打進 exe；`.env`／`license.key` 卻都用 `executable_dir()`（= exe 同目錄）查找。A3 移除內建金鑰後，**客戶機上的 exe 將完全找不到 secret、授權驗證一律拒啟**——EXE 等於無法交付。

修法：frozen 時把「exe 同目錄」加入候選（`licensing.py:_secret_file_candidates`），與 `.env`／`license.key` 同一套部署規則。新增 `tests/test_licensing_frozen_secret.py`（3 案，自 `test_licensing.py` 拆出以免超過 300 行上限）。

真機實證（模擬 frozen，路徑指向實際部署形狀）：

```
frozen get_secret() OK, 32 bytes（來自 exe 同目錄）
verify_license() OK：exe 三件套（exe + license.key + license-secret.key）可完成授權驗證
```

---

## 5. 真機全鏈驗收（第二次，修好後）

佈署形狀刻意模擬「搬到另一台機器」：EXE＋`license.key`＋`license-secret.key` 複製到獨立 ASCII 暫存目錄 `C:\Users\Tong\AppData\Local\Temp\b1_accept\`（避開專案中文路徑對 Py2.7 的影響），LLM 設定用程序環境變數注入（不在磁碟上另放明文金鑰），`ARCGIS_RUN_STORE`／`ARCGIS_WORKSPACE_ROOT` 指向該目錄。

指令：

```
arcgis_automation_smoke_test_cli.exe "…\b1_accept\project.mxd" --text "請把 …\workspace\trace_points3.shp 加入目前地圖" --approve
（stdin 餵 "APPROVE" + 批准者識別）
```

實機日誌（`logs/run_20261021T122127.log`）：

| 時間 | 結果 |
|---|---|
| 12:21:27 | `[INFO] 授權驗證通過：license.key` |
| 12:21:31 | `[INFO] adapter_used=arcpy_legacy, python_exe=python.exe` |
| 12:21:34 | `[INFO] GP 健康檢查通過` ← **修復生效；EXE 史上首次通過此關** |
| 12:21:35 | `[重試 1/3] LLM API 回應非 2xx（500）…Model agnes-2.0-flash is temporarily unavailable` |
| 12:21:36 | `[重試 2/3] …（429）…reached the API rate limit for free users` |
| 12:21:38 | `[ERROR] [失敗] AI 服務呼叫失敗…` |

**外部依賴探測**（確認非產品問題）：直接呼叫 API 得 HTTP 500 `get_channel_failed`；探測 5 個替代模型（agnes-2.0-pro／gpt-4o-mini／gpt-3.5-turbo／deepseek-chat／qwen-turbo）全部 HTTP 404 `not available for your current group`。此 key 僅 `agnes-2.0-flash` 可用，而該通道當下故障。12:30 復探仍為 500。

**因此如實記錄**：read_state→GP 健檢段 **PASS**；propose→preview→confirm→產出 mxd 段 **NOT_RUN**（外部 LLM 通道故障，非產品缺陷）。不得把 NOT_RUN 寫成 PASS。

---

## 6. B2：EXE 冒煙測試入 tests/

新增 `tests/test_dist_exe_smoke.py`（8 案），把三件事變成機械約束：

1. **兩顆 EXE 必須存在**——遺失記 FAIL（不是 skip），訊息直接告訴你跑 `build_exe.ps1`；
2. **EXE 必須比所有會進 bundle 的原始碼新**——漏重建即 FAIL 並列出擋到的檔案。「會進 bundle 的原始碼」以 AST 從兩個入口走 import 閉包現算（涵蓋根目錄 `gui_*.py`／`real_flow_*.py` 與 `src/`、`arcmap_mcp_server/` 全庫），不手工列清單；
3. **CLI EXE 必須真能啟動**（`--help` → exit 0）。

**獨立逆向驗證**（另派 QA 成員以 fresh eyes 執行，全程唯讀並復原）：改名 CLI EXE → 存在性測試真紅；`touch` 一個來源檔 → 新舊度測試真紅並列出該檔；手動跑 `--help` → exit 0。三項逆向全部成立，判定「有效護欄，非紙老虎」。

QA 成員另指出 4 個弱點，全部接受並已修：① 早期手工 globs 漏 23 個頂層 `.py`（已改 AST 閉包）；② docstring 宣稱「import 鏈任何一環壞掉就紅」屬 overclaim——`--help` 只覆蓋 Py3 啟動鏈，Py2.7 worker 端壞軌抓不到（已在 docstring 如實寫明邊界，worker 端改由 `test_build_exe_data_coverage.py` 靜態把關）；③ 一支冗餘測試已刪；④ 乾淨 clone 會恆紅（`dist/` gitignored）——刻意如此，已在 docstring 寫明取捨與跳過方式。

**本輪全量迴歸**：`1033 passed, 3 skipped, 0 failed`（Py3.9，142s）。基線為 A2–A5 後的 1018 passed / 4 skipped；本輪新增 14 支（`test_build_exe_data_coverage` 3＋`test_dist_exe_smoke` 8＋`test_licensing_frozen_secret` 3），另 1 支為已知 Tk 初始化飄動 skip 本輪未觸發（4 → 3）。

---

## 7. 仍未解除

| 項目 | 狀態 |
|---|---|
| EXE 全鏈（propose→preview→confirm→產出） | NOT_RUN，等 LLM 通道恢復後重跑 |
| 隔離第二台機器驗收 | 未做（單一工作站；本次以獨立目錄＋ASCII 路徑模擬自包含性） |
| GUI EXE 雙擊啟動 | 未做（會開窗阻塞，屬人工真機步驟） |
| 乾淨環境安裝（B3）、非 ASCII 路徑（C4）、法務文件（C2） | 未動 |

---

## 8. 本輪新增／修改的檔案

| 檔案 | 動作 |
|---|---|
| `src/arcgis_automation/licensing.py` | frozen 時新增「exe 同目錄」secret 候選 |
| `build_exe.ps1` | 補 8 個 `--add-data`；註解改指向機械護欄 |
| `tests/test_build_exe_data_coverage.py` | 新（3 案）：閉包 vs `--add-data` 機械比對 |
| `tests/test_dist_exe_smoke.py` | 新（8 案）：B2 冒煙護欄 |
| `tests/test_licensing_frozen_secret.py` | 新（3 案，自 `test_licensing.py` 拆出） |
| `tests/test_licensing.py` | 拆檔後 253 行；docstring 修正 |
| `dist/` 兩顆 EXE | 以現碼重建 |

> 本紀錄所有斷言均以 2026-10-21 可複查的指令輸出、日誌與測試結果為據；未取得證據者標註 NOT_RUN 而非推測為通過。
