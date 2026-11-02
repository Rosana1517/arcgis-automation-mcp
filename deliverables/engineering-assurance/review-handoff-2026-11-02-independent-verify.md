# 獨立複驗報告 — HANDOFF_CLAUDE-2026-11-02

- **取證時間**：2026-11-02
- **審查人**：Claude（universal-code-review，獨立於實作者）
- **範圍**：本輪 4 個 commit（`79e4eb3` spec-39、`b75b764` spec-24、`7bc7d32`＋`15c5055` visible）＋ handoff §5 四個爭議主張 ＋ §4 六項未完成項的自評真偽
- **結論**：**CONDITIONAL**（本輪已提交程式碼乾淨、無新增 P0/P1；但 SPEC 文本對齊 UNVERIFIED、可見模式真機 NOT RUN、六項已知缺陷仍 OPEN）

---

## 0. 一句話

> handoff 這份文件**誠實**：它報的數字我重現得出來，它標「未完成／未驗」的六項缺陷在程式碼裡確實存在、確實沒被假裝修好。本輪新提交的程式碼本身可以過關；**不能過關的是它沒宣稱過關的東西**（可見模式真機、SPEC 文本對齊）。

---

## 1. 證據三件套（R2）

| 項目 | 命令 | 原始輸出 | 判定 |
|---|---|---|---|
| 安全電池全集 | `python -m pytest -q -m "not realmachine and not gp and not dist_smoke"` | `1573 passed, 4 skipped, 13 deselected, 1 warning in 71.58s` | ✅ 與 handoff 一致（passed+skipped=1577；skip 3↔4 跳動＝已知 KF-009 Tk 噪音，非回歸） |
| 本輪相關子集 | `pytest -q tests/test_visible_* tests/test_workspace_lock.py tests/test_cloud_context_policy.py tests/test_jobs_store.py` | `94 passed in 5.71s` | ✅ 與 handoff 一致 |
| 靜態 | `ruff check src tests` / `mypy src` | `All checks passed!` / `Success: no issues found in 82 source files` | ✅ |
| 行數上限 | `wc -l` | `visible_qgis 300 / visible_qgis_driver 300 / workflow/service 300 / cloud_context_policy 172 / workspace_lock 293` | ✅ 三個檔剛好 300、零餘裕，與 handoff 一致 |

`atexit` 的 `PermissionError: WinError 5 … pytest-2700` 發生在測試全部結束之後，不影響結果（符合 handoff §2 註記）。

---

## 2. §5 四個爭議主張的攻擊結果

### 5.1 「shutdown 覆蓋 run 結果，幾乎必然錯過」— handoff 反駁 **結構面 CONFIRMED**

- driver 的 busy 守衛為真：`visible_qgis_driver.py:222-232` 在 `_state["busy"] is not None` 時只處理 `cancel`，**不 dispatch shutdown**。shutdown 只能在 `_finish` 把 `busy=None` 之後的下一個 tick 執行。
- 更關鍵：正常 `close()` 路徑裡，shutdown 是在 run 的 `call()` **已返回之後**才送出（`close → _shutdown_process → call("shutdown")`），順序使用下**根本沒有覆蓋競態**。
- 真競態只存在於「另一執行緒在 run 進行中呼叫 close」——那正是 §4.5 四段式 close 要解的。
- **我未跑 FakeProc 時序探針**（§5.1 要求的實測）→ 實測部分 **NOT RUN**；結構結論 CONFIRMED。同意 handoff：這是窄競態、不是「幾乎必然」，per-seq 記憶該做的理由是「不該靠時序僥倖」。

### 5.2 「Run Store 統一不該做」— 結論 CONFIRMED，但**證據指標過時**

- 核心成立：`tests/test_gui_redlines.py` 的 `_FORBIDDEN_MODULES`（:52-53）與 `_FORBIDDEN_PACKAGE_NAMES`（:68-69）**同時禁止 GUI import `run_store` 與 `jobs_store`（皆 R4）**。「GUI 改讀 run_store」會製造新違規，屬實。
- ⚠️ **缺陷**：handoff 引用的 `gui_handlers.py:107/128` 兩處引用**我在現行樹裡找不到**（GUI 已移到 `gui-redesign/`，舊 `gui_*` 於 2026-10-30 刪除）。結論對，但引用的檔案行號是**過時證據**，應改綁在 `test_gui_redlines.py` 上重新取證。→ 見 F2。

### 5.3 「tool calling 不切換」＋ typo — CONFIRMED

- 真實實作與測試用的是**正確**拼字 `arcpy_mapping_no_add_legend`（`arcpy_legacy_adapter.py:252`、`arcpy_pro_editing.py:39`、三支測試斷言）。
- **只有** LLM prompt 字串 `openai_compatible_client.py:119` 拼成 `arpy_mapping_no_add_legend`（少一個 `c`）。另 `:118` 散文也寫成 `arpy.mapping`。
- 無任何程式比對這個 prompt 字串，故**行為無害**；但 prompt 等於告訴 LLM「你會收到 X」而實際收到 `arcpy_X`，屬文件/提示缺陷。→ 見 F1（P3）。
- 6 tool vs 29 action 的落差與矛盾清單打折：我未逐條重跑 registry 掃描，此部分 **NOT RUN**；但「先建 `tool_schemas.py` 當單一真相」的方向無反對理由。

### 5.4 可見模式真機行為 — **NOT RUN**

- `tests/test_visible_qgis.py` 18 條全用 `_FakeProc`，不啟 QGIS。真機走查（開窗、載 `.qgs`、buffer、存回、冷啟 52.5s）本機無法在此 session 驗。誠實缺口，維持 NOT RUN。

---

## 3. §4 六項未完成項：自評真偽 — **全部屬實**

逐條對照 `visible_qgis.py` 現碼，handoff 的自評無一灌水：

| 項 | handoff 主張 | 現碼佐證 | 真偽 |
|---|---|---|---|
| 4.1 `_closed` 旗標 | 關過的 session 第二次 close 誤報 `not_started` | `:154-155` 用 `_proc is None` 當判準；`:170/176` 把 `_proc` 設 None | ✅ 屬實 |
| 4.2 `_seq` 非原子 | 跨執行緒 `+=1` 可撞號 | `:209`、`:293` 皆裸 `self._seq += 1` | ✅ 屬實（CPython 下確非原子） |
| 4.3 close 前結果被刪（**P1，實測 0/20**） | 先判生死再讀結果＋finally 刪目錄 | `:220` 判 proc 死 **先於** `:225` 讀 result；`:158-159` finally `_cleanup_session_dir()` | ✅ 屬實 |
| 4.4 孤兒路徑刪現場（**P1**） | `_shutdown_process` 拋錯時 finally 照刪 | `:156-159` try/finally；`:180` 確認不了死亡就拋 | ✅ 屬實 |
| 4.5 四段式 close | cmd.json 單槽、並發 call 不成立 | `_atomic_write` 恆寫 `cmd.json` | ✅ 屬實 |
| 4.6 `closed_by=graceful` 判準錯 | shutdown 逾時但進程剛好不在也標 graceful | `:169-171` `_wait_dead` 為真即 graceful，不看 `result.shutdown` | ✅ 屬實 |

**這三項（4.3/4.4）是真機上的資料遺失/孤兒風險（P1 等級），仍 OPEN。** handoff 沒宣稱修好它們——這正確。可見模式子系統**尚未達驗收標準**，須做完 Task #11 才能宣稱可用。

---

## 4. 本輪已提交程式碼的獨立發現

### F1 — P3：prompt typo `arpy_mapping_no_add_legend`
- 檔案：`src/arcgis_automation/llm_clients/openai_compatible_client.py:118-119`
- 影響：行為無害（無程式比對此字串），但 prompt 與實際回傳 token 不一致，可能誤導 LLM 規劃或未來任何字串比對。
- 修法：`:119` `arpy_` → `arcpy_`；`:118` `arpy.mapping` → `arcpy.mapping`。一字之差。

### F2 — P2（文件）：handoff §5.2 引用過時檔案行號
- `gui_handlers.py:107/128` 在現行樹不存在。結論正確但證據指標失效。
- 修法：把 5.2 的證據改綁 `tests/test_gui_redlines.py:52-53/68-69`（機械化、不會過時）。

### §39 殘留風險（刻意接受，需 SPEC owner 明確背書）
- `keep_filenames=True`：含客戶名的檔名（`王先生_地籍圖.shp`）仍整串送雲端。docstring 已誠實記錄，但這是真實的資料最小化殘留，不是「已遮住」。
- `allow_metadata`/`allow_attribute_sampling`/`allow_geometry` 是**宣告非開關**（零消費者）。若 SPEC §39 要求它們是可執行的開關，則屬需求對齊缺口（見下）。

---

## 5. 需求對齊 — **UNVERIFIED（非 PASS）**

**SPEC v2.5 Part I–III 本體不在 repo**（`DECISIONS.md` D-001：唯一可執行規格是外部目標檔）。因此我**無法**把 §24/§39/§41 的規格文字 → 實作 → 測試做 traceability。

- 我能驗的：可觀察行為、`AGENTS.md` 硬規則、測試證據。
- 我不能驗的：§39「七個維度」是否規格要求可執行開關；§24「per-workspace vs per-project」的刻意偏離是否獲 SPEC 授權（commit 說是刻意偏離，理由在 docstring，但無規格文字可核對）。
- 依 skill 規則：**缺規格文字的關鍵需求一律標 UNVERIFIED，不得轉成 PASS。**

---

## 6. AGENTS.md 硬規則抽查

| 規則 | 判定 |
|---|---|
| 不得開任意 ArcPy 執行通道 | ✅ 本輪變更未新增執行通道 |
| 輸入/輸出限工作區 | ✅ 鎖檔放 `%LOCALAPPDATA%`，刻意避開 workspace 邊界政策 |
| 宣判衛生 R1/R2 | ✅ handoff 嚴格分「機器狀態 vs 代碼正確性」、標證據等級 |

---

## 7. 驗收閘門

| Gate | 判定 | 依據 |
|---|---|---|
| 測試執行 | PASS | 1573 passed / 94 passed / ruff / mypy 全綠 |
| 本輪 diff 無 P0/P1 | PASS | spec-39/spec-24/visible 修正皆乾淨 |
| 安全（§39 外流面） | CONDITIONAL | 路徑 token 化雙 provider 一致接線；殘留 `keep_filenames` 需 owner 背書 |
| 需求對齊（SPEC 文字） | **UNVERIFIED** | v2.5 本體不在 repo |
| 可見模式真機 | **NOT RUN** | 本 session 無 QGIS GUI |
| 可見模式子系統驗收 | **BLOCK** | 4.3/4.4 P1 仍 OPEN（已誠實揭露，非本輪引入） |

### 最終發布決定：**CONDITIONAL**
- **本輪 4 commit**：可併入。條件＝修 F1、把 5.2 證據重綁、SPEC 文字對齊維持 UNVERIFIED 待 v2.5 文件到位。
- **可見模式整體**：未達驗收，須完成 Task #11（至少 4.3+4.4）才能宣稱真機可用。

---

*本報告只為支持得了的主張評分；production 驗收責任仍在專案 owner（skill 第 8 節）。*
