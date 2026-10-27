# 獨立審查報告：雙棲引擎 → L1 全通路

- **審查者**：Claude（獨立複驗，未改任何程式碼）
- **基準**：`main` @ `9623d7f` ＋ 未提交工作區（與 HANDOFF 一致，已核對）
- **審查時間**：2026-10-27 約 22:50–23:01（GMT+8），全部命令當場實跑
- **判定語義**：CONFIRMED（我複驗過）／DISPUTED（附 file:line 與反例）／UNVERIFIABLE（缺證據）
- **一句話結論**：HANDOFF 的 7 項完成宣稱我都能複驗為 **CONFIRMED**；但發現 **一個會侵蝕整套宣判衛生的真缺陷**——`verify_status.py` 的 failed-id 解析漏了 `re.M`，導致「確定性失敗：0」在實際有 2 個測試失敗時仍顯示為 0；且 `TestTransportGuards` 至少有 **4 個 flaky 測試只註冊了 1 個**，其餘 3 個就在 pre-commit 閘門路徑上。

---

## A. 宣稱判定表

| 宣稱 | 判定 | 依據（命令／file:line／時間） |
|---|---|---|
| 基準表：HEAD `9623d7f`、前一 `a1f1654` | **CONFIRMED** | `git log --oneline -3` @ 23:00 |
| 基準表：4 個未提交 + HANDOFF 未追蹤 | **CONFIRMED** | `git status --porcelain`：`.env.example`/`build_exe.ps1`/`labels.json`/`快速開始.md` 皆 M；HANDOFF 為 `??` |
| 基準表：EXE 兩顆 21:20 GUI／21:22 CLI | **CONFIRMED** | `ls -la dist/*.exe`：gui 21:20、cli 21:22 |
| 測試：precommit 直跑 1271 passed / 3 skipped / 0 failed | **CONFIRMED** | `scripts/precommit_gate.py` @ ~22:48：`1271 passed, 3 skipped, 12 deselected in 66.36s`、`== pre-commit gate: ALL GREEN ==` |
| P0-5：pre-commit 可在健康機器通過 | **CONFIRMED（但見 B-2，穩定性有條件）** | 同上，單次確實全綠；但閘門路徑上有未註冊 flaky，綠不保證可復現 |
| EXE：`dist_exe_smoke` 8 passed | **CONFIRMED** | `pytest tests/test_dist_exe_smoke.py` @ ~22:49：`8 passed in 3.63s` |
| ArcGIS 不可用（`NotInitialized`） | **CONFIRMED** | `C:/Python27/ArcGIS10.4/python.exe -c "import arcpy..."` → `RuntimeError: NotInitialized`；`verify_status.py --probe-gp` → `GP 引擎: ERROR` |
| P0-4／L1 (a) MCP × QGIS 4/4 | **CONFIRMED** | `tests/realmachine_qgis_mcp_e2e.py` @ ~22:57 exit 0、`"fail": 0`、case4 features=12 Polygon TWD97TM2 |
| L1 (b) workflow × QGIS 3/3 | **CONFIRMED** | `tests/realmachine_qgis_workflow_e2e.py` @ ~22:58 exit 0、`VERDICT: PASS` |
| P1-1／L1 (c) GUI × QGIS 7/7 | **CONFIRMED** | `tests/realmachine_gui_qgis_e2e.py` @ ~22:59 exit 0、`VERDICT: PASS`、case3 runtime=qgis、case5/6/7 三道護欄 |
| P0-1：QGIS 預覽隔離收進 adapter | **CONFIRMED** | MCP case3 `preview=_qgis_preview` 正式路徑零產物（真機）＋ `tests/test_qgis_preview_isolation.py` 在 gate 綠 |
| P0-3：部署設定不綁死開發機 | **CONFIRMED** | `qgis_root.txt`/`workspace_root.txt` 存在且 `.example` 進版控；`env_bootstrap.py:118` 讀檔備援 |
| P0-6：GUI 進版控 49 檔 | **UNVERIFIABLE（未逐一數，非重點）** | 未複驗檔數；GUI 真機鏈已獨立證實可運作 |
| 矩陣：QGIS 三格 real_machine、ArcGIS 三格不支援 | **CONFIRMED（語義見 B-7）** | 三支真機腳本全 exit 0；arcpy `NotInitialized` |

---

## B. 新發現的風險（按嚴重度排序）

### B-1〔阻擋 L1 的宣判衛生〕`verify_status.py` 漏報所有失敗測試的 id → 「確定性失敗：0」不可信

- **症狀**：`verify_status.py --probe-gp` 當場產生的快照寫「🟢 確定性失敗：0（不含已知 flaky）」，但同一次執行的原始 pytest 尾段其實是 `2 failed, 1155 passed`。JSON 側表 `pytest_full.failed_ids` = `[]`。
- **觸發條件**：永遠觸發——只要有任何失敗。
- **根因**：`verify_status.py:44` `_FAILED_RE = re.compile(r"^FAILED\s+(\S+)")` **沒有 `re.M`**。pytest 的 `FAILED ...` 行在輸出字串中段，`^` 只錨定整段字串開頭，`finditer` 永遠抓不到 → `failed_ids=[]` → `_classify_failures([])`（`:98-105`）回傳 `deterministic=[]` → 快照顯示「確定性失敗：0」。
- **後果**：這支腳本是 `AGENTS.md` R3 指定的「狀態靠生成」唯一真相來源，R8 審查門也靠它。它把 `N failed` 一律分類成 0 確定性失敗 → **任何真實回歸都會被這份「官方快照」洗成全綠**。這正是專案要防的「很多沒解決卻顯示解決」。
- **file:line**：`verify_status.py:44`（正則）、`:81`（`finditer`）、`:98-105`（分類）、`:171-180`（渲染）。
- **反例（原始輸出，取證 23:00）**：
  ```
  FAILED tests/test_bridge_http_guards.py::TestTransportGuards::test_post_without_bridge_header_is_403
  FAILED tests/test_bridge_http_guards.py::TestTransportGuards::test_oversized_body_is_413
  2 failed, 1155 passed, 3 skipped
  ```
  對應快照 `.tmp/status_snapshot_20261027_225617.json`：`"failed_ids": []`；markdown：`确定性失败：0`。
- **建議修法**：`re.compile(r"^FAILED\s+(\S+)", re.M)`；並在 `failed>0 且 failed_ids=[]` 時讓快照標紅（解析失敗不得等同 0 失敗）。
- **嚴重度**：**阻擋 L1**。矩陣 §3 第 3 條「`verify_status.py` 快照、無 STALE」是 DoD，而這份快照目前會系統性漏報。

### B-2〔阻擋 L1〕TransportGuard 有 ≥4 個 flaky，只註冊 1 個，其餘在閘門路徑上

- **症狀**：`tests/test_bridge_http_guards.py` 反覆重跑，失敗組合在 1～3 個之間跳動。
- **觸發條件**：負載／連線競態；isolated 重跑約半數會紅。
- **反例（取證 23:00，同檔連跑 4 次）**：
  ```
  run1: FAILED test_post_with_wrong_header_value_is_403 / test_post_with_foreign_host_is_403 / test_oversized_body_is_413  (3 failed)
  run2: FAILED test_post_with_wrong_header_value_is_403 / test_oversized_body_is_413  (2 failed)
  run3: FAILED test_post_with_wrong_header_value_is_403 / test_oversized_body_is_413  (2 failed)
  run4: FAILED test_oversized_body_is_413  (1 failed)
  ```
  `tests/FLAKY_REGISTRY.txt` 只有 `test_oversized_body_is_413` 一條。
- **後果**：`scripts/precommit_gate.py` 只排除已註冊的那一條；`test_post_with_wrong_header_value_is_403`、`test_post_with_foreign_host_is_403`、`test_post_without_bridge_header_is_403` 都未註冊，**就在 commit 閘門會收集到的集合裡**。本輪 gate 之所以 `0 failed`，是這些 flaky 剛好全過的幸運結果，不是穩定狀態——這違反 `AGENTS.md` R5（flaky 隔離）與 R1（運行時≠正確性）。它也直接削弱 P0-5「pre-commit 可通過」：下一次 commit 可能無故變紅。
- **file:line**：`tests/test_bridge_http_guards.py::TestTransportGuards`（4 個方法）；`tests/FLAKY_REGISTRY.txt`（缺 3 條）。
- **建議修法**：擇一——（a）把另外 3 個加進 `FLAKY_REGISTRY.txt` 並單列跟蹤 flake 率；或（b）真正修 413/403 護欄的連線競態（註冊表註解已自承「約 1/8 概率先關連接」）。在修好前，「全綠」宣稱應標註「排除 N 個 flaky」。
- **嚴重度**：**阻擋 L1**（P0-5／R5）。

### B-3〔記錄即可→L2〕強制取消 QGIS run 時，`kill()` 殺不掉 `qgis_process`，輸出清理與子行程寫檔競態

- **症狀**：§4 第 4 點屬實。`qgis_worker.py:152-154` `kill()` 只設 `self._killed=True`；`QgisWorker.run` 的 `confirm_commit`（`:186`）是**同步阻塞**，子行程 `qgis_process` 有自己的 300s timeout。
- **觸發條件**：run 執行 > grace(30s) 且使用者按取消。此時 `execution_runtime.py:127` `wait_finished` 逾時、`:131` `kill()`、`:134` `_remove_quietly(output_path)` 會在 **子行程可能還在寫檔**時刪輸出。
- **後果**：`cancel_run` 回報 `cancelled_forced`，但 `qgis_process` 實際仍在跑（最長 300s）並可能續寫輸出；Windows 上 `_remove_quietly` 若遇檔案鎖會吞 `OSError` 靜默略過（`:155-156`），多半變成無效刪除，真正清理落到 `qgis_worker.py:211` 子行程返回後。淨結果通常自癒，但「已強制取消」的回報與真相不符，且殘留/半寫窗口存在。
- **file:line**：`qgis_worker.py:152-154`、`:186`、`:210-216`；`execution_runtime.py:131-135`。
- **建議修法**：QgisWorker 持有 `qgis_process` 的 `subprocess.Popen` 控制碼，`kill()` 真的 `terminate()`；或 `cancelled_forced` 回報語義改為「已請求強制，子行程最長 300s 後自行結束」，並延後 `_remove_quietly` 到子行程確認退出。
- **嚴重度**：**L2**（取消路徑未被三支真機腳本覆蓋；非 buffer 正常流程）。

### B-4〔記錄即可〕`execution_runtime._runs` 型別盲區（§4 第 1 點）

- **症狀**：屬實。`execution_runtime.py:48` `self._runs: dict[str, tuple] = {}` 無型別參數；`:120` `handle, output_path = entry` 的 `handle` 退化成 `Any`，`send_cancel/wait_finished/finished/finished_status/kill` 都不受 `WorkerTransport` 檢查。
- **反例/現況**：我核對 `QgisWorker`（`qgis_worker.py:95-154`）**目前 7 個成員全實作**（finished／finished_status／request／run／send_cancel／wait_finished／kill），故 mypy 綠、執行期無現行 bug。這是**潛在**盲區，不是已爆的洞。
- **後果**：未來任何新 worker 少實作任一成員，mypy 不會紅，只有真的取消時才炸。
- **建議修法**：`dict[str, tuple[WorkerTransport, str | None]]`（與 HANDOFF 自述一致）。
- **嚴重度**：**記錄即可**。不阻擋 L1（現行 worker 滿足協定）；但應在 P1-2 動 worker 前補，成本一行。

### B-5〔記錄即可〕引擎不一致的錯誤訊息誤導（§4 第 2 點）

- **症狀**：屬實且為 fail-closed（安全正確）。`execution_service.py:75` `runtime_id = payload.get("runtime_id") or self._profile.backend`；`buffer_orchestrator.py:124` 帶 `runtime_id=self._profile.backend`；`command_digest`（`:85-97`）把 `runtime_id` 納入指紋。
- **後果**：plan 與 execute 的 engine 不一致時，pending 落在另一個編排器實例的 `self._pending`，`submit` 找不到 → 報 `preview_digest does not match any pending preview`，使用者被導去查 digest，真因是引擎。
- **建議修法**：submit 找不到 pending 時，先比對 (tool, engine) 是否與任一 pending 的引擎不符，若是則回「引擎與預覽不一致」而非 digest 錯。
- **嚴重度**：**記錄即可**（可用性，非安全）。

### B-6〔記錄即可〕`labels.json` 執行期資料進版控（§4 第 8 點）

- **症狀**：屬實。`git diff` 顯示 `labels.json` +52 行（本輪新增 `"x"`／`"qgis buffer"` 等 run 標籤），目前為未提交 M。`run_specs.json` 已 gitignore（`.gitignore:93`），`labels.json` 沒有。
- **後果**：每跑一次測試就追加 run 標籤 → 版控長期被執行期噪音污染，且提交會夾帶無意義 diff。
- **建議修法**：比照 `run_specs.json` 加入 `.gitignore`；若需保留「種子標籤」，拆成 `labels.seed.json`（版控）＋ `labels.json`（執行期、ignore）。
- **嚴重度**：**記錄即可**。

### B-7〔記錄即可→L2〕矩陣「不支援」對客戶語義（§4 第 9 點）

- **症狀**：矩陣把 ArcGIS 三格標「不支援」，理由是**這台機器授權掛掉**，非產品功能缺失。
- **後果**：交付文件裡「不支援」易被客戶讀成「產品不支援 ArcGIS」。SPEC P0-2(b) 要求「文件與 supported_actions 一致」。
- **現況核對**：對**這台機器**是一致的——GUI `/api/environment` 的 arcmap 節點 `available=false`（`service.py:107-110` 註解；真機 case1 佐證），MCP `read_state` 回 QGIS adapter 的 `actions=10`（未宣稱 arcmap 可用）。所以不是自相矛盾，是用詞風險。
- **建議修法**：措辭改為「此機器 ArcGIS 引擎暫不可用（授權，`NotInitialized`）」，與「產品支援矩陣」分開陳述。
- **嚴重度**：**記錄即可／L2 文件**。

---

### §4 九點逐點回應

| # | HANDOFF 疑點 | 我的判定 | 一句話理由 |
|---|---|---|---|
| 1 | `cancel_run` 型別盲區 | **屬實，記錄即可** | 見 B-4；潛在洞，現行 QgisWorker 滿足協定，不阻 L1，P1-2 前修 |
| 2 | 漏帶 engine 的錯誤誤導 | **屬實，可接受偏記錄** | 見 B-5；fail-closed 安全正確，僅訊息誤導 |
| 3 | `_orchestrator_for_run` 退回路徑 | **會靜默 no-op，不會打錯引擎** | `service.py:274-280`：QGIS run 的 `runtime_id="qgis"`（真機 case4 佐證）→ 正確路由；只有 runtime_id 查不到才退回主編排器，該編排器的 in-memory registry 無此 run → `cancel_run` 回 `not_active`（`execution_runtime.py:118-119`），是靜默 no-op 不是誤殺。殘留風險：若 QGIS run 的 runtime_id 未落庫則無法取消——建議取消端在退回前記一筆 warning |
| 4 | `QgisWorker.kill()` 只設旗標 | **屬實，L2** | 見 B-3 |
| 5 | 矩陣「不支援」vs registry | **非矛盾（刻意分層）** | `tool_registry.py:60` 的 `qgis_capable=[arcmap,arcgis_pro,qgis]` 是**設計時能力宣告**，`get_available_tools` 用 `profile.backend` 過濾（`:34-39`）；執行期入口（GUI available=false、MCP read_state=QGIS 10 actions）未宣稱 ArcGIS 可用。未複驗 smoke EXE `--help`（它是 smoke harness 非產品 CLI，且矩陣 (d) 本就標「未納入 L1」）→ 該片段 UNVERIFIABLE 但低風險 |
| 6 | 測試盲區是否重犯 | **未重犯（已有檔案式備援測試）** | `env_bootstrap.py:118-120` 啟動時讀 `workspace_root.txt` 補 `ARCGIS_WORKSPACE_ROOT`，`test_env_bootstrap.py:36-40` 刪 env + 寫檔 + 斷言命中——文件配置路徑有單測。殘留：真機 MCP e2e（`realmachine_qgis_mcp_e2e.py:188`）仍自設 env，**未**在真機端走「檔→env→邊界」整鏈 → 單測 vs 真機的小缺口（記錄即可） |
| 7 | `service.py` 剛好 300 行 | **無循環 import** | `wc -l`：service 300、templates_api 52、runs_view 40；全專案只有 `http_api.py:25 from service import`，被拆出的 `templates_api`/`runs_view` 不反向 import `service` → 無循環。C3 語義漂移需另看 `templates_*` 測試，本次未深入（UNVERIFIABLE，低風險） |
| 8 | `labels.json` 進版控 | **屬實，記錄即可** | 見 B-6 |
| 9 | 矩陣「不支援」對客戶語義 | **屬實，L2 文件** | 見 B-7；對本機一致，但用詞易誤讀 |

---

## C. 對排錯順序的意見

P0-2 卡在外部（需你在 ArcGIS Administrator 切回 Concurrent Use），等授權這段空窗，**建議順序**：

1. **先修 B-1（`verify_status.py` 的 `re.M`）**——一行，且它是整套宣判衛生的地基。地基會漏報時，後面每個「綠」都不可信，優先級最高。
2. **再處理 B-2（flaky 隔離）**——補註冊 3 條或修護欄競態。否則 pre-commit 的綠是擲骰子，P0-5 名存實亡。
3. B-6（`labels.json` gitignore）、B-5（錯誤訊息）、B-4（型別參數）——都是低成本、順手清。B-4 務必趕在 P1-2 動 worker 之前。
4. B-3（QGIS 強制取消）留到 P1-2 EXE 覆蓋 QGIS 路徑時一起，因為屆時會有真機取消場景可驗。
5. 文件類 B-7 併入 P0-2(b) 一起定稿。

P0-2 本身我方無權（授權），維持等你操作；但上面 1–3 完全不依賴 ArcGIS，可立即做。

---

## D. 複驗證據（命令＋時間＋原始輸出）

**基準核對（23:00 GMT+8）**
```
$ git log --oneline -3
9623d7f test(qgis): 三入口真機 e2e 與 L1 驗收矩陣
a1f1654 feat(qgis): 受控執行 worker 與 GUI 雙引擎路由（P1-1）
bfe0b34 fix(gui): run_specs.json 是執行期側表，不納入版控
$ ls -la dist/*.exe
... 29273891 Oct 27 21:22 dist/arcgis_automation_smoke_test_cli.exe
... 32201551 Oct 27 21:20 dist/arcgis_automation_smoke_test_gui.exe
```

**precommit_gate（~22:48 GMT+8）**
```
1271 passed, 3 skipped, 12 deselected in 66.36s (0:01:06)
== pre-commit gate: ALL GREEN ==
```

**EXE smoke（~22:49）**
```
8 passed, 3 warnings in 3.63s
```

**ArcGIS 不可用（~22:56）**
```
$ "C:/Python27/ArcGIS10.4/python.exe" -c "import arcpy; print(arcpy.ProductInfo())"
RuntimeError: NotInitialized
$ verify_status.py --probe-gp   (UTF-8)
- **GP 引擎**：`ERROR`
  [22:56:17] IMPORT FAILED: RuntimeError('NotInitialized',)
```

**三支 QGIS 真機（~22:57–22:59，各 exit 0）**
```
(a) realmachine_qgis_mcp_e2e.py      → "fail": 0；case4 features=12 geom=Polygon prj_twd97tm2=True
(b) realmachine_qgis_workflow_e2e.py → VERDICT: PASS；case3 features=12/12 extent_match=True
(c) realmachine_gui_qgis_e2e.py      → VERDICT: PASS；case3 run=... engine=qgis；case5/6/7 三道護欄
```

**B-1 反例：verify_status 漏報（23:00）**
```
原始尾段：  2 failed, 1155 passed, 3 skipped
            FAILED tests/test_bridge_http_guards.py::...::test_post_without_bridge_header_is_403
            FAILED tests/test_bridge_http_guards.py::...::test_oversized_body_is_413
JSON：      "failed_ids": []
快照 md：    🟢 确定性失败：0
正則：      verify_status.py:44  _FAILED_RE = re.compile(r"^FAILED\s+(\S+)")   ← 缺 re.M
```

**B-2 反例：flaky 連跑 4 次（23:00）**
```
run1: 3 failed  (wrong_header_value / foreign_host / oversized_body)
run2: 2 failed  (wrong_header_value / oversized_body)
run3: 2 failed  (wrong_header_value / oversized_body)
run4: 1 failed  (oversized_body)
FLAKY_REGISTRY.txt 僅註冊：test_oversized_body_is_413
```

---

> 紅線遵守：全程未改任何程式碼／測試／設定；未 commit／merge／push；未殺行程、未重啟 MCP／橋接、未改環境變數（僅對子行程傳入 UTF-8 旗標讀取既有狀態）；未碰 ArcGIS 授權；未刪檔；未外傳 `.env` 內容（僅列鍵名、遮值）。
