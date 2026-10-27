# HANDOFF：請獨立審查「雙棲引擎 → L1 全通路」進度

- **給**：獨立審查者（Claude）
- **基準**：`main` @ `9623d7f`（2026-10-27 22:00 提交，前一個是 `a1f1654`）
- **交接時間**：2026-10-27 22:47（GMT+8）
- **規格**：`deliverables/gstack/SPEC-commercial-launch-2026-10-27.md`（P0-x／P1-x 編號以此為準）
- **工作目錄**：`C:\Users\Tong\Desktop\Project 2\ArcGIS自動化操控`

---

## 0. 你的任務：不是重做，是挑錯

前一位 agent（我）宣稱本輪把 L1 的「QGIS 版」打通，留下 5 項 P0 與 P1-1 的證據。
請**獨立驗證這些宣稱**。重點不是「測試有沒有綠」，而是這三類落差：

1. **測試綠但真機紅**——測試自己設了環境變數，把產品缺陷遮住。本專案歷史上至少
   發生過兩次：所有 realmachine 腳本都自設 `ARCGIS_PREVIEW_DIR=<ws>/previews`，
   於是「預設預覽目錄在工作區外 → 自我拒絕」這個真缺陷，測試集體看不到。
2. **文件說完成但程式沒接**——文件寫了、單測寫了，但真實入口（GUI／MCP／EXE）
   走不到那條路。
3. **型別通過但執行期會炸**——mypy 綠不代表每個屬性存取都被檢查（§4 第 1 點就是實例）。

**你可以執行任何命令、讀任何檔案、跑任何測試。不要改程式碼**——發現問題寫進報告，
由我方修。理由：現在改一行 src 就會觸發 EXE 重建（`dist_exe_smoke` 護欄），
審查中途改碼會讓你驗的對象一直變。

---

## 1. 基準表（先自己核對，別信這張表）

| 項目 | 宣稱值 | 你自己怎麼驗 |
|---|---|---|
| HEAD | `9623d7f`，前一個 `a1f1654` | `git log --oneline -3` |
| 未提交 | 4 個：`.env.example`、`build_exe.ps1`、`快速開始.md`、`gui-redesign/bridge/labels.json` | `git status --porcelain` |
| 測試 | 約 1270 passed／3–4 skipped／12 deselected（依執行環境略有差異，見註） | §2 指令 1 |
| EXE | 兩顆（21:20 GUI／21:22 CLI），`dist_exe_smoke` 8 passed @ 22:03 | `ls -la dist/*.exe`；§2 指令 3 |
| QGIS | 4.2.3，根目錄 `D:\安裝位置` | `cat qgis_root.txt`（此檔已 gitignore，屬正常） |
| ArcGIS | **不可用**：`import arcpy` → `NotInitialized` | §2 指令 4 |
| LLM | `LLM_MODEL=agnes-2.5-flash`（2026-10-26 實測可用） | `grep ^LLM_MODEL .env`（勿外傳 `.env`） |

> **測試數字註記**：`precommit_gate.py` 直跑（21:17）是 `1271 passed / 3 skipped`；
> 在 commit hook 內（21:59／22:01）是 `1270 passed / 4 skipped`。差異來自 hook 的
> PATH 讓某個測試走不同分支而 skip。兩者都是 **0 failed**——如果你跑出第三種數字，
> 請以 `0 failed` 為準並記錄你實際看到的數字，不要假設我寫的數字正確。

---

## 2. 複驗指令（照抄即可）

```bash
cd "C:/Users/Tong/Desktop/Project 2/ArcGIS自動化操控"

# 1) 完整閘門（ruff + mypy + pytest，排除 realmachine/gp/dist_smoke + 1 flaky）
"C:/Program Files/Python39/python.exe" scripts/precommit_gate.py

# 2) 三支真機腳本（需 QGIS；各約 35–45 秒）
"C:/Program Files/Python39/python.exe" tests/realmachine_gui_qgis_e2e.py
"C:/Program Files/Python39/python.exe" tests/realmachine_qgis_workflow_e2e.py
"C:/Program Files/Python39/python.exe" tests/realmachine_qgis_mcp_e2e.py

# 3) EXE 新舊度
"C:/Program Files/Python39/python.exe" -m pytest tests/test_dist_exe_smoke.py -q -p no:cacheprovider

# 4) ArcGIS 不可用證據（預期失敗，這正是「不支援」的依據）
"C:/Python27/ArcGIS10.4/python.exe" -c "import arcpy; print(arcpy.ProductInfo())"
"C:/Program Files/Python39/python.exe" verify_status.py --probe-gp
```

**注意**：`tests/` 下**沒有** `realmachine_qgis_mcp_e2e.py` 的 pytest 標記——它是獨立
腳本（`__main__`），不是 pytest 測試。三支都靠退出碼判讀：`0=PASS`／`1=FAIL`／`2=NOT_RUN`。

---

## 3. 我方宣稱完成的事（逐項附證據位置）

| # | 宣稱 | 證據位置 | 我方取證時間 |
|---|---|---|---|
| P0-1 | QGIS 預覽隔離收進 adapter，不依賴呼叫端旗標 | `src/arcgis_automation/adapters/qgis_adapter.py:52,140`；`tests/test_qgis_preview_isolation.py`（10 action 參數化＋變異測試 `test_mutation_without_isolation_turns_red`） | 21:22 真機（MCP case3） |
| P0-3 | 部署設定不再綁死開發機 | `qgis_root.txt.example`、`workspace_root.txt.example` 進版控；`.gitignore:81-83` 排除實檔 | `git ls-files \| grep -E "root.txt"` |
| P0-4 | MCP 工具走 QGIS 真機端到端 | `tests/realmachine_qgis_mcp_e2e.py` 4/4 | 21:23:37–21:24:24 |
| P0-5 | pre-commit 可在健康機器通過 | `pyproject.toml` markers（realmachine／gp／dist_smoke）；`tests/FLAKY_REGISTRY.txt`（1 條）；`scripts/precommit_gate.py` 讀它 | 21:58–22:03 兩次 commit 走 hook，無 `--no-verify` |
| P0-6 | GUI 控制台與授權閘進版控 | `git ls-files gui-redesign` = 49 檔 | `bfe0b34`／`84fa727` |
| P1-1 | GUI 接雙引擎 | `a1f1654`；真機 7/7（`run=1038dbc3`、12/12 Polygon、prj=TWD97_TM2） | 21:22:26–21:23:02 |
| L1 矩陣 | QGIS 三格 `real_machine`；ArcGIS 三格「不支援」 | `deliverables/gstack/L1-MATRIX-2026-10-27.md`（171 行，含三件套） | 21:22–21:24 |

**本輪唯一新增的架構決策**（若你只挑一處深入看，看這裡）：

- `src/arcgis_automation/qgis_worker.py`：QGIS 的受控執行 worker，事件協定與
  `ArcGISWorkerProcess` 同構（ACCEPTED/STARTED/PROGRESS/RESULT/FINISHED＋取消階梯
  兩個檢查點），因此 `ExecutionRuntime`／`Supervisor`／`RunStore` 完全共用。
- `src/arcgis_automation/execution_runtime.py:13` 新增 `WorkerTransport` Protocol
  （7 個成員），取代原本寫死的 `ArcGISWorkerProcess` 標註。
- `engine` 貫穿 `plan → execute`：`/api/plan` 回傳、`/api/execute` 必須帶回。

---

## 4. 請你重點懷疑的 9 點（1、2 我已自行確認，請覆核判斷）

1. **`cancel_run` 是型別盲區（我已確認存在，未修）**
   `execution_runtime.py:48` 是 `self._runs: dict[str, tuple] = {}`——**沒有型別參數**。
   於是 `cancel_run` 裡 `handle, output_path = entry` 拿到的是 `Any`，
   後續 `handle.send_cancel / wait_finished / finished / finished_status / kill`
   全部不受 `WorkerTransport` 檢查。`QgisWorker` 少實作任何一個成員，mypy 不會紅，
   只有真的取消時才炸。修法應是 `dict[str, tuple[WorkerTransport, str | None]]`。
   → 請覆核嚴重度，以及「是否該在 P1-2 之前修」。

2. **漏帶 `engine` 的錯誤訊息會誤導（語義我已確認）**
   digest 含 `runtime_id`（`execution_service.py:91` 的 docstring 明列，`:75-77` 用
   `payload["runtime_id"] or profile.backend`；`buffer_orchestrator.py:124` 傳
   `profile.backend`），所以客戶端漏帶 `engine`
   時會 **fail-closed**——安全上正確，但錯誤顯示成
   「`preview_digest does not match any pending preview`」，使用者會去查 digest，
   真正原因是引擎不一致。→ 請判斷這算可用性缺陷還是可接受。

3. **`_orchestrator_for_run` 的退回路徑**（`gui-redesign/bridge/service.py:274-277`）
   依 run 的 `runtime_id` 找引擎，查不到就退回主編排器。若 run 是 QGIS 但主編排器
   是 ArcGIS，取消會打到錯的引擎嗎？還是會靜默 no-op？

4. **`QgisWorker.kill()` 只設旗標**（見 `qgis_worker.py` 模組 docstring）
   `qgis_process` 子行程殺不掉（它有自己的 300s timeout）。`cancel_run` 的
   `cancelled_forced` 分支仍會 `_remove_quietly(output_path)`，但此時
   `qgis_process` 可能還在寫檔 → 刪了又被寫回、或刪到一半。請評估後果。

5. **矩陣「不支援」與 registry 的矛盾**
   `src/arcgis_automation/tool_registry.py` 把 buffer 標成
   `["arcmap", "arcgis_pro", "qgis"]`，但 ArcGIS 實際不可用。請確認**沒有任何入口**
   仍宣稱 ArcGIS 可用（`read_state` 的 supported_actions、GUI 的引擎鈕、EXE 的
   `--help` 與輸出）。

6. **測試盲區是否重犯（這是本專案的老病）**
   `tests/realmachine_qgis_mcp_e2e.py:188` 自設 `ARCGIS_WORKSPACE_ROOT`；
   `realmachine_gui_qgis_e2e.py` 用橋接自己的 `stage_workspace()`。請確認這些
   自設值是否遮蔽了「使用者按文件配置」時的缺陷（尤其 `.env` 裡**沒有**
   `ARCGIS_WORKSPACE_ROOT`——實際使用者是靠 `workspace_root.txt` 或橋接自己補）。

7. **`gui-redesign/bridge/service.py` 剛好 300 行**
   任何新增都會破 `tests/test_file_size_limit.py`。`templates_api.py`／`runs_view.py`
   是**為行數而拆**、不是為職責而拆。請確認這種拆法有沒有造成循環 import、
   或讓 `templates_*` 的 C3 防串改語義漂移。

8. **`labels.json` 執行期資料已進版控**
   每跑一次測試就追加 run 標籤（本輪多了 38 行 `"x"`、`"qgis buffer"`）。目前是
   未提交的 M 狀態。`run_specs.json` 已被 gitignore（`.gitignore:93`），
   `labels.json` 沒有。請確認是否該比照處理。

9. **矩陣「不支援」的對客戶語義**
   ArcGIS 三格標「不支援」，理由是**這台機器引擎掛掉**（授權問題），不是產品功能
   缺失。這個標法在交付文件裡會不會被誤讀成「產品不支援 ArcGIS」？SPEC P0-2 (b)
   要求「文件與 supported_actions 一致」——現在一致嗎？

---

## 5. 明確未完成（別當成已完成）

| 項 | 內容 | 阻擋什麼 |
|---|---|---|
| **P0-2** | ArcGIS 引擎恢復或正式降級 | **雙引擎 L1 的唯一阻擋**。需使用者在 ArcGIS Administrator 切回 Concurrent Use（`localhost:27001`）；我方無權改授權 |
| P1-2 | EXE 涵蓋 QGIS 路徑並真機跑一次 | L2 |
| P1-3 | LLM 規劃認得 QGIS action | L2 |
| P1-4 | 中文路徑經 `qgis_process.bat` 的 cp950 問題（目前靠 ASCII 中轉，未產品化） | L2 |
| P1-5 | QGIS 成果寫回 `.qgs`＋可匯出 PDF | L2 |
| P1-6 | 地理座標偵測只讀 shapefile `.prj`（gpkg／geojson 會誤判） | L2 |
| P1-7～P1-10 | 乾淨安裝、法務、試點合約、狀態檔更新 | L2 |

---

## 6. 已知陷阱（我踩過的，別再踩；也別被誤導）

1. **hook 用裸 `python`**：本機 shell 的 `python` 是託管 3.13（無 pytest），
   `git commit` 必紅。要 `PATH="/c/Program Files/Python39:$PATH" git commit`。
2. **改了會進 bundle 的 src 就要重建 EXE**（AGENTS.md R6），`dist_exe_smoke` 會紅
   是**預期行為**，不是回歸。建置：`$env:PATH="C:\Program Files\Python39;"+$env:PATH; & .\build_exe.ps1`，
   **不要加 `2>&1`**（PowerShell 會把 PyInstaller 的 stderr INFO 當錯誤中止）。
3. **300 行上限是機械掃描**（`tests/test_file_size_limit.py` 掃全專案根，無豁免）。
4. **`pytest` 結尾的 `atexit PermissionError: pytest-of-Tong` 是雜訊**，不是測試失敗。
5. **`git checkout`／merge 會改檔案 mtime**，可能讓 `dist_exe_smoke` 轉紅。
6. **中文路徑經 `qgis_process-qgis.bat` 會被 cp950 弄壞**；真機測試若需中文路徑，
   先複製到 ASCII 路徑。
7. **`ARCGIS_PREVIEW_DIR` 未設時，預設值已改為 `<ROOT>\.previews`**
   （`composition_root.py:109-110`），這條缺陷 10-26 發現、已修——如果你看到舊文件說
   「預設預覽目錄在工作區外」，那是過時資訊。
8. **`labels.json` 每跑測試就變**，看到它 M 是正常的。

---

## 7. 紅線（不要做）

- 不改任何程式碼／測試／設定檔。
- 不 `git commit`／`merge`／`push`／建分支；不用 `--no-verify`。
- 不殺行程、不重啟 MCP server／橋接、不改環境變數或登錄檔。
- 不碰 ArcGIS 授權設定。
- 不刪任何檔案。
- 不把 `.env`（含明文 `LLM_API_KEY`）內容貼進報告或外傳。

---

## 8. 你要交什麼

```markdown
## A. 宣稱判定表
| 宣稱（P0-x／P1-x／矩陣） | 判定 | 依據 |
判定只有三種：CONFIRMED（你複驗過）／DISPUTED（附 file:line 與反例）／
UNVERIFIABLE（寫清楚缺什麼證據、誰能補）。

## B. 新發現的風險（按嚴重度排序）
每條：症狀 → 觸發條件 → file:line → 建議修法 → 嚴重度（阻擋 L1／L2／記錄即可）。
§4 的 9 點請逐點回應，包含「我認為不是問題」也要寫理由。

## C. 你認為我方排錯順序的地方
特別是：P0-2 卡在外部（使用者操作 ArcGIS Administrator），這段時間該先做哪一項。

## D. 你複驗過的證據
命令＋執行時間＋關鍵輸出（原始貼上，不要轉述）。
```

**判定紀律**：任何「通過」都必須有時間戳＋命令＋原始輸出；超過 24 小時視為
`STALE`。沒跑過就寫 `UNVERIFIABLE`，不要用「看起來應該可以」代替。
