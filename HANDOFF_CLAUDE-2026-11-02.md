# Handoff 給 Claude — 2026-11-02 進度複驗

> 目的：請你**獨立複驗**這一輪的進度，特別是「已宣稱修好但證據只有推導」的部分。
> 這份文件刻意把**證據等級**標出來，因為這一輪最大的教訓就是：推導能定出病灶，定不出修法。
>
> 舊的 `HANDOFF_CLAUDE_CODE.md`（675 passed 那版）**已完全過時**，不要拿它當基準。

## 證據等級標記

| 標記 | 意思 |
|---|---|
| 【實測】 | 有可重現的腳本或真機執行，數字可引用 |
| 【讀碼】 | 從程式碼推導，**沒有**實際跑過 |
| 【未驗】 | 有主張但沒有任何證據，請優先攻擊 |

---

## 0. 請你先做的三件事

1. **跑一次基線**（約 80 秒），確認我報的數字不是幻覺。
2. **攻擊第 5 節的四個「未驗／有爭議」主張**——那是我判斷最可能出錯的地方。
3. **複驗第 4 節 Task #11 的實作順序**是否合理；六項都還沒動。

---

## 1. 環境與硬紅線（動手前必讀）

```bash
cd "C:/Users/Tong/Desktop/Project 2/ArcGIS自動化操控"
```

* **Python 只能用 3.9**：`/c/Program Files/Python39/python.exe`。`python` 預設是 3.13，**沒有 tkinter**，GUI／pytest／PyInstaller 全部會炸。
* **單檔 ≤300 行**，由 `tests/test_file_size_limit.py` 掃全 repo（含測試檔）。這輪有兩次改動撞破上限，靠壓縮註解才救回來——`visible_qgis.py`、`workflow/service.py` 目前都**剛好 300 行，零餘裕**。
* **測試全集是「不帶路徑」的 `pytest`**：`pytest tests/` 會漏掉 124 項巢狀測試。
* 安全電池（不含真機／GP／EXE 煙霧）：
  ```bash
  "/c/Program Files/Python39/python.exe" -m pytest -q -m "not realmachine and not gp and not dist_smoke"
  ```
* pre-commit 閘門＝`ruff check src tests` → `mypy src` → `pytest -q`（同樣排除三個 marker）。**不要跳 hook。**
* `.bat` 必須純 ASCII + CRLF；cp950 console 下 LF-only 或非 ASCII 會讓 cmd.exe 直接 exit 1。
* CLI／EXE 輸出是 **cp950**，印 emoji 會崩。

---

## 2. 現況快照（2026-11-02 19:13 實測）

| 項目 | 值 |
|---|---|
| 程式碼基線 | `15c5055` fix(visible): 關窗結果不再靜默（本文件本身的 commit 在它之後，所以 `git log` 頂端會是 `docs(handoff)`——那不是程式碼改動） |
| 工作區 | 乾淨，無未提交變更 |
| 測試 | **1574 passed, 3 skipped, 13 deselected**（75.79s）；全集 1577 條 |
| 已知 warning | `test_green_is_not_compliance`——紅線測試全綠**只代表沒有新增違規**，不代表合規（基線仍有 6 條） |
| stash | `stash@{0}` = §17 Pro 子行程橋接（429 中斷，見第 7 節） |

關鍵檔案行數（全部 ≤300）：

```
300 src/arcgis_automation/visible_qgis.py
300 src/arcgis_automation/visible_qgis_driver.py
300 src/arcgis_automation/workflow/service.py
293 src/arcgis_automation/workspace_lock.py
172 src/arcgis_automation/cloud_context_policy.py
130 src/arcgis_automation/visible_qgis_project.py
```

> 注意：pytest 結束時有 `atexit` 的 `PermissionError: WinError 5 ... Temp\pytest-of-Tong\pytest-2700`。這是 tmp 目錄被 antivirus／索引服務咬住的收尾噪音，**不影響測試結果**（1574 passed 已印出）。若你要重跑，不必追這個。
>
> **skip 數會在 3 與 4 之間跳**：全集 1577 條，`passed + skipped` 恆等於 1577。差的那一條是
> `test_gui_redesign_contracts.py:38` / `test_gui_task_list.py:40` 的 KF-009 機制 4——負載下 Tk 初始化
> 瞬時失敗就 `pytest.skip`。**這是已知的環境噪音，不是回歸**；但如果你看到的是 `failed` 而不是 `skipped`，
> 那就是真的壞了（`-rs` 可以看到跳過原因）。

---

## 3. 這一輪做了什麼（三個 commit）

### `79e4eb3` feat(spec-39): 雲端資料最小化——路徑可逆 token 化

* 新檔 `src/arcgis_automation/cloud_context_policy.py`（172 行）：`CloudContextPolicy` 七個維度 + `PathRedactor`。
* 絕對路徑換成 `@pN:basename`，LLM 回應再用 `restore()` 換回——**不能用純遮罩**，因為 prompt 要求 LLM「從 `disk_available_layers` 挑路徑」，遮掉功能就壞。
* 兩個已修的缺陷（都有測試釘住）：
  * **脫敏必須早於序列化**：原本先 `json.dumps` 再脫敏，token 收進帶 `\\` 轉義的路徑，`restore()` 得到 `C:\...\Project 2\\data\roads.shp`——`exists()` 恆 False **且不報錯**。
  * **`data:` 前綴是脫敏後門**：原本 `startswith("data:")` 讓任何該前綴字串整串穿過；改成必須同時含 `;base64,`。
* 18 條測試：`tests/test_cloud_context_policy.py`。
* 審查報告：`deliverables/engineering-assurance/code-review-39-cloud-context-2026-11-01.md`。
* ⚠️ `allow_metadata` / `allow_attribute_sampling` / `allow_geometry` 是**宣告不是開關**（零消費者），docstring 已明寫。若你認為這算「假實作」，這是合理的批評點。

### `b75b764` feat(spec-24): per-project 互斥鎖

* 新檔 `workspace_lock.py`（293 行）+ `workflow/run_guard.py`（47 行，唯一外部入口）。
* 粒度是 **per-project-file**，不是規格字面的 per-workspace——真正被爭用的是專案檔本身（ArcGIS schema lock + save）。這是刻意偏離，理由在 docstring。
* 【實測】獨立探針（不重用測試 helper）：
  ```
  A 持鎖 164.188 → 165.399
  B 被拒 164.446          ← 落在 A 的區間「之內」
  C(別的專案) 165.652 → 166.863
  D(同專案)   165.644 → 166.847   ← 與 C 重疊，粒度正確
  ```
* 反向驗證：把鎖換成 `threading.Lock` 後兩行程持鎖區間完全相同（`.031→.833`），測試轉紅。
* 順帶修掉 `jobs_store` 的**資料遺失鏈**（壞備份覆蓋好資料）：改走 SQLite `source.backup()`，`copy2` 會漏 WAL。
* 審查報告：`deliverables/engineering-assurance/code-review-24-workspace-lock-2026-11-02.md`（0 阻塞、2 🟡 覆蓋缺口、4 🟢）。

### `7bc7d32` + `15c5055` fix(visible): 可見模式

`7bc7d32`：
1. driver/actions 的**隱式 globals 契約機械化**（`tests/test_visible_driver_globals_contract.py`，AST 比對）。這條很重要：actions 是被 `exec` 進 driver globals 的，ruff 對它關閉 F821，driver 改個變數名 → 單元測試全綠、只有在 QGIS 跑到那一行才 NameError。
2. `import visible_qgis_driver` 會在 CWD 寫出 `result.json` 並回報成功 → 改 `SystemExit`。
3. `setTitle` 會把專案標 dirty → 空白專案每次關窗都誤報「有未保存變更」。改成只撤銷「我們造成的」那一次。

`15c5055`（真機踩到的**資料遺失鏈**）：
```
close() 逾時 >8s → taskkill → driver 沒回報 → close() 回 {}
  → shutdown_notice 把 None 摺成 {} → 回空字串
  → 使用者什麼都沒看到，但變更已經沒了
```
三處靜默一次修掉：`close()` 永不回 `{}`（顯式帶 `closed_by` + `project` 鍵，`project: None` ＝ 沒收到回報）；`shutdown_notice` 改成「預設要吵、靜音白名單」（只有 `not_started` 准安靜）；`_close_visible_session` 的 `except: return` 改成 `_notify`。

另修：`call()` 的 `self._proc.poll()` 在另一執行緒 `close()` 後會 `AttributeError`（改成先捕獲 `proc`）；握手 timeout 60s→120s（冷啟實測 52.5s，原本只有 1.14 倍餘裕，且逾時訊息把「慢」誤導成「不支援 `--code`」）。

⚠️ 兩條既有測試原本把舊的靜默行為寫成規格（`close() == {}`、關窗失敗不得有訊息），已改成驗證新契約。**如果你認為「改測試＝遷就實作」，請檢查這兩個 commit 的 diff 判斷是契約變更還是遷就**——我的立場是：把靜默寫成規格本身就是 bug。

---

## 4. 未完成：Task #11 六項（本輪核心待辦）

> 背景：可見模式在**真機**上還有一批「單元測試綠、到 QGIS 裡才出事」的問題。
> 下面六項由架構師與 SRE 分別提出，**排序是他們的共識，我一條都還沒動**。

### 4.1 `_closed` 旗標（建議第一個做，一個旗標解三個問題）

現況 `visible_qgis.py:154-155`：

```python
if self._proc is None:
    return {"closed_by": "not_started"}
```

* `call()` 用 `NoneType` 解釋「已關閉」，拋「session 尚未啟動」——對一個**跑過又關掉**的 session 是誤導。
* `close()` 第二次呼叫會回報 `not_started`（明明是 `already_closed`）。
* 未來統計「啟動失敗率」會被重複 `close()` 污染。

### 4.2 `_seq` 換 `itertools.count()`（必須先於四段式）

`self._seq += 1`（`:209`、`:293`）跨執行緒不原子。`cancel()` 與 `call()` 併發時可拿到同一個 seq。

⚠️ **測試寫法警告**：`_seq` 唯一性測試若寫成循序，在 bug 版本上也會綠。必須**兩執行緒 + `sys.setswitchinterval(1e-6)`**。否則只是產出一批永遠綠的案例。

### 4.3 per-seq 結果記憶 + close 前打撈

【實測，架構師】用 FakeProc 驅動真的 `QgisVisibleSession.call()`，走真實 close 順序 20 次：

```
result.json 在 close 前存在： 20/20
呼叫端拿到成功結果：          0/20      ← 每一次都丟
close 後 result.json 還在：   0/20      ← 證據每一次都被刪掉
典型結局： VisibleQgisError: QGIS 在指令執行中結束（session 已關閉）
```

對照組：強行延後 0.2 秒才清目錄 → 5/5 讀到成功結果。**證明資料真的在，是被我們自己刪掉**；也證明延遲不是解法（等於叫 close 去賭呼叫端的輪詢相位）。

病灶有**兩個獨立成因**，兩個都要修：

1. `call()` 的判斷順序錯了——先判生死（`:219-222`）再讀結果（`:225`），所以檔案還在也不會去看。
2. `close()` 的 `finally: _cleanup_session_dir()`（`:158-159`）在呼叫端醒來（每 150ms）之前就把目錄刪了。

**正確修法形狀**（架構師原案是「在 `call()` 補讀」，他自己實測後推翻了）：

1. `_shutdown_process` 結束、`_cleanup_session_dir()` 之前，讀一次 `result.json` 存到 `self._last_result`（記憶體，`rmtree` 帶不走）。
2. `call()` 在 `proc is None` 那一支，先比對 `self._last_result` 的 seq，對得上就走正常返回路徑（含 `cancelled` / `ok` 判斷）。
3. `close()` 回傳順帶帶 `"salvaged": True`，讓上層知道「這個結果是關閉時搶救回來的」——可信，但來源不同，不該跟正常返回混為一談。

### 4.4 孤兒路徑現在會把現場刪掉（P1）

```python
try:
    return self._shutdown_process(self._proc, timeout)
finally:
    self._cleanup_session_dir()
```

`_shutdown_process` 在「taskkill 後仍無法確認死亡」時**拋錯**（`:180`）——那正是一個還活著的 QGIS。而 `finally` 照樣把 `session_dir` 刪掉。

後果不是清乾淨，是**讓孤兒變成瞎子**：driver 下一次 `_write` 在已刪除的目錄裡 `open()` → `FileNotFoundError` → 心跳停、結果寫不出、指令收不到。進程還在跑、還佔著檔案鎖與授權席位，而我們再也沒有任何管道讓它關窗，現場證據也沒了。

建議：只有「確認進程已死」才清目錄；孤兒路徑改名成 `qgis_visible_orphan-<pid>-<ts>` 留在 `%TEMP%`，錯誤訊息帶上該路徑。

### 4.5 四段式 close（最後做，依賴 4.2 + 4.3）

硬約束：**`cmd.json` 是單槽信箱**，兩個並存的 `call()` 從設計上就不成立（A 寫完、driver 還沒讀、B 又寫 → A 的指令永遠不存在）。所以 Phase 3 的 `call("shutdown")` 必須等 run 的 `call()` 返回或已放棄才能發。session docstring 目前**沒有這句約束**，要補。

### 4.6 `closed_by` 改五值（`graceful` 的判準是錯的）

現況 `visible_qgis.py:169-171`：

```python
if self._wait_dead(proc, timeout):
    return {**result, "closed_by": "graceful", "project": result.get("project")}
```

`_wait_dead` 為真有兩種成因：shutdown 成功後正常關窗，**或** shutdown 逾時／QGIS 自己崩了而進程剛好不在了。第二種 `result` 是 `{}` → `project: None` → 使用者看到「沒有取得專案狀態（**graceful**）」——「graceful」會讓人以為是正常關閉。

| 值 | 判準 | 靜音？ |
|---|---|---|
| `graceful` | `result.get("shutdown") is True` 且進程已退 | 否（照既有 dirty 分支） |
| `exited_unexpectedly` | shutdown 沒成功但進程不在了 | 否 |
| `taskkill` | 進程沒退，被硬殺 | 否 |
| `not_started` | 從未啟動 | 是 |
| `already_closed` | 已關過 | 是 |

### 4.7（附帶）錯誤分類要機器可讀

現在六種失敗（逾時／失聰／進程結束／指令失敗／session 已關／專案沒載入）**全是 `VisibleQgisError`，只靠中文訊息區分**。GUI 想對「逾時可重試」與「失聰要重啟」做不同處置，就只能比對中文字串；任何一次改文案都會靜默破壞，且沒有測試會紅。

建議 `VisibleQgisError` 帶 `reason` 屬性，測試斷言寫在 `reason` 上而不是訊息文字上。

---

## 5. 請你優先攻擊的四個主張

這四個是我判斷最可能出錯、或證據不足的地方。

### 5.1【我的反駁，未實測】SRE 說「shutdown 的結果會覆蓋 run 的結果，幾乎必然錯過」

SRE 的推導：`_finish`（`visible_qgis_driver_actions.py:183`）與 shutdown 的 `_write_result`（`visible_qgis_driver.py:244`）寫同一個 `result.json`，呼叫端 150ms 才醒一次 → 幾乎必然錯過。

**我認為這個推論漏了 driver 的 busy 守衛**：`_tick` 在 `_state["busy"] is not None` 時只處理 `cancel`，**不會 dispatch shutdown**（`visible_qgis_driver.py:222-232`）。而 `_finish` 的第一件事就是把 `busy = None`。所以 shutdown 只可能在 `_finish` **寫完之後**的下一個 tick 才被執行——中間有 `POLL_MS = 400ms` 的窗口，而呼叫端每 150ms 輪詢一次，約有 2–3 次機會看到 run 的結果。

也就是說：**這是一個窄競態，不是「幾乎必然」**。但它是真的競態（時序抖動就可能翻），所以 per-seq 記憶仍然該做——只是理由從「必然錯過」改成「不該靠時序僥倖」。

請你用 FakeProc + 可控制的 tick 節奏實測這件事，別只讀碼。這條會決定 4.3 的優先度。

### 5.2【未驗】「Run Store 統一」被我判定為不該做

上一輪的合規審查判 GUI 應該改讀 `run_store`。我複驗後判定**前提不成立**：

* GUI 只有 `gui_handlers.py:107/128` 兩處直接引用 `jobs_store`，都在離線示範，其中一處是 `mock.patch` 刻意擋掉。
* `jobs_store`（jobs / revisions / pending_changes / agent_audits）與 `run_store`（runs / run_events / run_steps）**交集為零**。
* `tests/test_gui_redlines.py:49-53` 的 `_FORBIDDEN_MODULES` 同時禁止 GUI import **兩者**（皆 R4）——「GUI 改讀 run_store」會製造新違規。

我的解讀：規格的「Run Store 是 durable truth」指**執行事實**不得由 GUI 發明或從 log 反推，不是「所有持久化資料只能有一個 store」。

請你確認這個解讀，或指出我哪裡讀錯。這條影響 §41 之後的架構走向。

### 5.3【讀碼】§41 tool calling 我建議「不切換」

研究結論：registry 只有 **6 個** tool（實際 29 個 action）。但研究列的矛盾清單需要打折——`clip_layer → clip_features` 已有別名映射（`node_actions.py:27`），不是活 bug。

真正確認的缺陷只有一個：`_PLAN_SYSTEM_PROMPT` 第 119 行的 `arpy_mapping_no_add_legend`（少一個 `c`）。

我的建議是「正確的第一步是建 `tool_schemas.py` 當單一真相，而不是切換 tool calling」。請複驗 6 vs 29 這個落差，以及我對矛盾清單的打折是否過度。

### 5.4【未驗】可見模式的真機行為

`tests/test_visible_qgis.py` 只有 18 條、全部不啟 QGIS（`_FakeProc` 只實作 `pid` / `returncode` / `poll`）。**真機走查仍然 NOT RUN**：

* QGIS 3.44.15 開視窗、載 `.qgs`、跑 buffer、圖層一層層出現、關窗。
* 存回專案（備份 → 寫檔 → 版本變化提示）。
* 冷啟動 52.5s 這個數字來自 11/02 真機，但我沒有留腳本。

若要驗，可用安裝：`C:\Program Files\QGIS 3.44.15`。`D:\安裝位置` 只是 OSGeo4W 殘留 bootstrap，**沒有 `qgis_process`**，別指到那裡。

---

## 6. 已判定不做（別重做）

| 項目 | 判定 | 理由 |
|---|---|---|
| §17 Pro 改 subprocess | **暫停**（使用者指示「PRO 先不用」） | 本機沒 ArcGIS Pro，無法驗；半成品在 `stash@{0}` |
| Run Store 統一 | 不該做 | 見 5.2 |
| §41 切換 tool calling | 建議不切換 | 見 5.3 |
| `gui_layout*` / `gui_draw` / `gui_widgets_util` | 已刪 | 2026-10-30 第二次 GUI 重設計換架構 |

---

## 7. `stash@{0}`：§17 Pro 子行程橋接

```
stash@{0}: On main: WIP §17 Pro 子行程橋接（429 中斷，待有 Pro 機器時續作）
```

內含新檔 `arcpy_pro_bridge_adapter.py`、`arcpy_pro_bridge_env.py`、`pro_bridge_worker.py`、`tests/test_arcpy_pro_bridge_adapter.py`，以及 `composition_root.py` 等 5 檔改動。實作規格與 Legacy 版同構（`arcpy_legacy_bridge_adapter` 是參考樣板）。

**在有 Pro 授權的機器上才續作**。不要在這台機器上把它 pop 出來跑測試——`detect_environment()` 找不到 arcpy 會直接拋。

---

## 8. 驗證清單（照順序跑）

```bash
# 1. 行數上限 + 全套（安全電池）
"/c/Program Files/Python39/python.exe" -m pytest -q -m "not realmachine and not gp and not dist_smoke"
#    期望：1574 passed, 3 skipped, 13 deselected

# 2. 只跑本輪相關
"/c/Program Files/Python39/python.exe" -m pytest -q \
  tests/test_visible_qgis.py tests/test_visible_qgis_project.py \
  tests/test_visible_driver_actions.py tests/test_visible_driver_globals_contract.py \
  tests/test_visible_mode_engine.py tests/test_workspace_lock.py \
  tests/test_cloud_context_policy.py tests/test_jobs_store.py
#    期望：94 passed（5.72s）

# 3. 靜態
"/c/Program Files/Python39/python.exe" -m ruff check src tests
"/c/Program Files/Python39/python.exe" -m mypy src
```

**不要跑**（這台機器沒有對應環境，會是假失敗或卡死）：

* `-m gp`：需要 ArcGIS 授權，且歷史上掛死過一次（見 `deliverables/engineering-assurance/incident-gp-engine-hang-2026-10-26.md`）。
* `-m dist_smoke`：需要先重建 EXE，`test_dist_exe_smoke.py` 的閉包**刻意含 `build_exe.ps1`**，改一行原始碼就會紅——那是設計，不是 bug。
* `-m realmachine`：需要真 ArcGIS／QGIS。

> **閘門有偶發紅**：本輪寫這份文件時，`pre-commit` 的 pytest 曾紅一次（exit 1），
> 我沒捕捉到失敗的節點名就重跑了，之後連跑三次全綠。**這是我留下的證據缺口**——
> 如果你在複驗時遇到閘門紅，請用 `-x --tb=short` 抓節點名再判斷，不要預設是環境噪音。
> 已知的噪音只有兩個：KF-009 的 Tk 瞬時失敗（表現為 `skipped`，不是 `failed`）與
> `atexit` 的 tmp 目錄 `PermissionError`（發生在所有測試結束之後）。

---

## 9. 陷阱清單（這一輪踩過的，請不要再踩）

1. **`PostMessage` 點不到 Tk 分頁**：Tk 只認真實滑鼠輸入。要驗分頁上的控件只能用真 Tk 腳本，EXE 截圖到不了。
2. **`test_green_is_not_compliance` 會發 warning**：紅線測試全綠 ≠ 合規，基線還有 6 條（R1×3、R4×1、R5×2），登記在 `tests/test_gui_redlines.py` 的 `_BASELINE`。**修掉一條也要刪一行**（棘輪），新增違規也紅。
3. **`ordered_node_plan()` 必須複用 executor 的 `_topological_sort`**，不另寫排序——列錯＝結果標到別的節點。
4. **`qgis_worker._execute_events()` 必須是 generator**：改回「先收集再回傳」，`confirm_commit` 阻塞時一筆事件都送不到 store。
5. **`--code` 是 build-specific**：3.44.15 可用、4.2.3 不可用。不鎖版本、鎖能力。`C:\Program Files\QGIS 3.20.1` 是 2.6MB 空殼，靠 `_has_qgis_executable` 擋。
6. **`QgsProject.fileVersion()` 在 3.44.15 不存在**；`lastSaveVersion()` 回 `QgsProjectVersion` 物件，`str()` 只給位址、要 `.text()`，而且**不可 JSON 序列化**。塞進 result 會讓 `json.dump` 在 `QTimer` 回呼裡拋 `TypeError` → 不再排程 → 心跳停 → host 判「失聰」，真正原因一個字都沒有。
7. **`setDirty(False)` 只能留在 shutdown 分支之後**：提前呼叫會讓 `isDirty()` 恆 False → `save_reason="clean"` → 使用者勾了存回卻靜默不存。
8. **`%` 或 `^` 在安裝路徑裡**會讓 QGIS 啟動失敗並給出誤導訊息（說「沒有設定 PYTHONHOME」）。這條還沒修，是清單上的第 3 個探針（見下）。

---

## 10. 建議沉澱成回歸測試的四支探針（目前都在 `%TEMP%`，會消失）

1. **FakeProc close/call 競態**（架構師那支，量到 0/20）：斷言 close 競態下 `call()` 仍拿得到 run 的結果。**這是唯一能穩定重現 P1-1 的工具，不要丟。**
2. **`shutdown_notice` 五種輸入 shape**（純函式，五行）：`{}` / `taskkill+None` / `taskkill` / `graceful+None` / `graceful+dirty`。
3. **`%` / `^` 路徑守衛**：安裝根含 `%TEMP%` 或 `^` 時必須給出帶路徑的明確錯誤。
4. **`_seq` 唯一性不變式**：**必須兩執行緒 + `sys.setswitchinterval(1e-6)`**。

前置條件（建議寫進流程）：**每個案例都要能證明「修復前會紅」**。不然只會產出一批永遠綠的案例——那跟「沒跑就送出」是同一種失誤，只是發生在測試層。

---

## 11. 一句話總結這輪的教訓

> 這輪四個修法裡有三個是靠推導出錯的，而**錯的都不是病灶、是修法的隱含假設**。

| 修法 | 隱含假設 | 實際 |
|---|---|---|
| `shutdown_notice` 加 `closed_by` | 加了 key 上層就會看 | `project or {}` 先把它摺掉 → no-op |
| `call()` 補讀 result | 那一刻檔案還讀得到 | 0/20 |
| 列舉式 `closed_by` 分支 | 我列舉完了所有關閉方式 | 漏了 `graceful + project:None` |

所以：**每個修法都必須列出它的隱含假設，並逐條量測。說不出「我假設 X，我量了它」的修法，還沒資格進 PR。**
