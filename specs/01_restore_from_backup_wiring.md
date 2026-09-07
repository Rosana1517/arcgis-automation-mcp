# 實作 SPEC 01 — `restore_from_backup()` 串接呼叫端

**建立日期**：2026-09-07
**優先序**：1（最高，關掉一條 PRD 驗收項，風險低，本機可完整驗證）
**對應 PRD 驗收項**：第 9 節「`jobs.db` 或專案檔寫入失敗有可驗證的復原路徑（不是『理論上應該可以』，要真的測過壞掉後能還原）」
**對應已知問題**：`project_state.md` 下一步段落「`restore_from_backup()` 目前沒有任何呼叫端在偵測到 `jobs.db` 損毀時自動呼叫」

---

## 1. 目標

`JobsStore.restore_from_backup()` 與 `JobsStoreCorruptionError` 已實作、已有 3 個單元測試（`tests/test_jobs_store.py:146/162/170`），但**沒有任何呼叫端**（grep 全專案確認）。也就是說：使用者機器上的 `jobs.db` 真的損毀時，目前不會自動還原，`run_flow()` 會直接以未攔截的 `sqlite3.DatabaseError` 崩潰。

本 SPEC 的目標：在程式啟動／建立 `JobsStore` 的路徑上偵測 db 損毀、自動嘗試從 `.bak` 還原，還原成功就繼續、還原失敗（`JobsStoreCorruptionError`）就給出明確中文訊息並乾淨中止，**不靜默用空白 db 蓋過去**（PRD 明文要求）。

## 2. 現況與缺口

- `JobsStore.__init__`（`jobs_store.py:76-80`）建構時就 `executescript(_SCHEMA)`——**db 檔案若已損毀，這一行就會拋 `sqlite3.DatabaseError`**，實例根本建不出來。
- `restore_from_backup()` 是 **instance method**，但要用它必須先有實例 → **雞生蛋問題**：損毀時實例化本身先炸，拿不到實例去呼叫還原。
- 建立點有三處：
  - `real_flow_core.py:112` `store = JobsStore()`（CLI／GUI 的實際入口都走這裡）
  - `composition_root.py:98`、`composition_root.py:122`（未傳入 store 時的預設）
- 損毀偵測時機：SQLite 對「檔案損毀」通常不是開檔當下報錯，而是**第一次真正讀寫**時才拋 `DatabaseError`。`__init__` 的 `executescript` 已經是一次真正寫入，足以觸發。

## 3. 設計決策（需在實作前確認）

### 3.1 串接點：集中在 `jobs_store` 模組，提供一個 module-level factory

新增 module-level 函式 `open_or_restore(db_path=None, *, log=None) -> JobsStore`，解掉雞生蛋問題：

```
def open_or_restore(db_path=None, *, log=None) -> JobsStore:
    1. try: return JobsStore(db_path)                    # 正常路徑，db 完好
    2. except sqlite3.DatabaseError:                     # db 損毀
         - log("偵測到 jobs.db 損毀，嘗試從備份還原…")
         - 用「不建 schema、不觸發寫入」的方式取得一個能呼叫 restore 的 JobsStore
         - store.restore_from_backup()                  # 可能拋 JobsStoreCorruptionError
         - log("已從備份還原 jobs.db。")
         - return JobsStore(db_path)                     # 還原後重新正常開啟
```

**雞生蛋的具體解法（二選一，實作前拍板）：**

- **方案 A（推薦）**：`JobsStore.__init__` 增加一個私有旗標 `_skip_schema_init`（或抽一個 `@classmethod _for_restore(db_path)`），讓還原流程能建立一個「只綁路徑、不碰 db 檔案」的輕量實例，專門用來呼叫 `restore_from_backup()`。還原成功後再走正常 `JobsStore(db_path)`。優點：`restore_from_backup()` 維持 instance method 不動，測試不用改。
- **方案 B**：把 `restore_from_backup` 的核心邏輯抽成 module-level 純函式 `restore_db_from_backup(db_path)`，instance method 變成薄包裝。`open_or_restore` 直接呼叫純函式，不需要問題實例。優點：語意更乾淨；代價：動到既有方法結構，既有 3 個測試要確認仍綠。

> 決策傾向 A：改動面最小，既有測試零修改。實作時若發現 A 的旗標讓 `__init__` 變醜，再退回 B。

### 3.2 呼叫端只改一處：`real_flow_core.run_flow`

`real_flow_core.py:112` 的 `store = JobsStore()` 改成 `store = jobs_store.open_or_restore(log=log)`。

- **不動 `composition_root`**：它的兩個 `JobsStore()` 是「呼叫端沒傳 store 才建預設」的 fallback；`run_flow` 會顯式建立 store 並傳進 `build_requirement_intake` / `build_mcp_tools`（見 `real_flow_core.py:114,118`），所以實際入口的 db 開啟只發生在 `run_flow` 這一處。集中在這裡串接，避免 `composition_root` 這個純組裝層去背負「還原」這種有副作用、要 log 的職責（違反它「只組裝」的分層定位）。
- 還原失敗（`JobsStoreCorruptionError`）：在 `run_flow` 攔截，比照現有 licensing 失敗的樣式 `log(f"[失敗] {exc}")` + `return FlowOutcome.FAILED`，放在步驟 0（授權）之後、環境偵測之前，或緊接建立 store 處。

### 3.3 使用者訊息（繁中，明確、不誤導）

- 偵測到損毀、開始還原：`偵測到 jobs.db 損毀，嘗試從備份還原…`
- 還原成功：`已從備份還原 jobs.db（來源：<.bak 路徑>）。`
- 還原失敗：直接把 `JobsStoreCorruptionError` 的訊息透出（它已寫明「不可回復」與 `.bak` 路徑），前綴 `[失敗]`。**不得**在失敗時自動建立空白 db。

## 4. 影響檔案

| 檔案 | 變更 |
|---|---|
| `src/arcgis_automation/jobs_store.py` | 新增 `open_or_restore()`；依方案 A/B 微調 `JobsStore.__init__` 或抽純函式 |
| `real_flow_core.py` | `run_flow` 建立 store 改走 `open_or_restore(log=log)`，攔截 `JobsStoreCorruptionError` |
| `tests/test_jobs_store.py` | 新增 `open_or_restore` 的測試（見 §5）；既有 3 個還原測試須維持綠 |
| `tests/test_real_flow_core.py` | 新增「db 損毀時 run_flow 走還原路徑」的測試 |

> 行數檢查：`jobs_store.py` 目前 243 行，新增函式後須確認未超過 300 行上限（ARCH.md §11）。若逼近，把還原相關邏輯（方案 B 的純函式）拆到 `jobs_store_recovery.py`。

## 5. 測試計畫（先 RED 再 GREEN）

單元測試（`tests/test_jobs_store.py`）：
1. `open_or_restore` 對**完好**的 db → 正常回傳可用的 `JobsStore`，資料讀得到。
2. `open_or_restore` 對**損毀**的 db、但**有完好 `.bak`** → 自動還原，還原後 `get_job` 讀得到 `.bak` 裡的 job。
3. `open_or_restore` 對**損毀**的 db、**無 `.bak`** → 拋 `JobsStoreCorruptionError`（不得靜默建空白 db）。
4. `open_or_restore` 對**損毀**的 db、**`.bak` 本身也損毀** → 拋 `JobsStoreCorruptionError`。

損毀 db 的製造方式沿用既有測試手法（見 `test_jobs_store.py:170` 的 `test_restore_from_backup_raises_when_backup_itself_is_corrupt`：直接對 db 檔案寫入垃圾位元組覆蓋成非 SQLite 內容）。

整合測試（`tests/test_real_flow_core.py`，全程 mock，不打 arcpy/LLM）：
5. db 損毀 + 有完好 `.bak` → `run_flow` 不崩潰，log 出現「已從備份還原」，流程繼續往下（用既有的 monkeypatch 手法擋掉 arcpy/LLM，比照 `test_run_flow_reports_missing_seed_error_instead_of_crashing`）。
6. db 損毀 + 無 `.bak` → `run_flow` 回傳 `FlowOutcome.FAILED`，log 出現不可回復訊息。

## 6. 本機驗證步驟（10.3 機器，不需 arcpy）

這條路徑**完全不碰 arcpy**，本機可 100% 驗證：

1. 正常跑一次 `run_flow`（或直接用 `JobsStore` API）建立至少一筆 job，確認 `~/.arcgis-automation/jobs.db` 與 `jobs.db.bak` 都存在。
2. 手動把 `jobs.db` 用垃圾內容覆蓋（模擬損毀）：
   ```bash
   python -c "open(r'C:\Users\<user>\.arcgis-automation\jobs.db','wb').write(b'CORRUPTED')"
   ```
3. 再跑一次入口（CLI：`python real_flow_cli.py ...`；或最小重現 `python -c "from arcgis_automation import jobs_store; s=jobs_store.open_or_restore(log=print); print(s.get_job(...))"`），確認：
   - log 印出「偵測到 jobs.db 損毀，嘗試從備份還原…」→「已從備份還原」
   - 步驟 1 建立的 job 讀得回來（證明真的從 `.bak` 救回，不是新開空白 db）
4. 把 `jobs.db` 與 `jobs.db.bak` **都**覆蓋成垃圾，再跑一次，確認得到 `JobsStoreCorruptionError` 的明確中文訊息、且**沒有**被靜默換成空白 db（跑完後 job 數不應歸零到一個假的空 db）。

> 用臨時 `ARCGIS_JOBS_DB` 環境變數指向一個測試用路徑（`jobs_store.py:27` 已支援），避免動到真實資料庫。

## 7. 驗收標準

- [ ] `open_or_restore` 四個單元測試 + 兩個整合測試全綠，且先出現過 RED（截圖或貼 RED 錯誤訊息進 `project_state.md`）
- [ ] `sh verify.sh` 全綠（測試數 298 → 期望 +6）
- [ ] 本機 §6 手動驗證四步全部符合預期，結果記進 `project_state.md`
- [ ] `jobs_store.py` 未超過 300 行（超過就拆檔）
- [ ] PRD 第 9 節「寫入失敗有可驗證的復原路徑」可打勾（jobs.db 這半邊；`.mxd` 那半邊已由 `CommitWriteError` 覆蓋）

## 8. 範圍邊界（不做）

- 不做多版本／輪替備份（維持既有「單一 `.bak` 整檔覆蓋」設計）。
- 不做 `.mxd`/`.aprx` 寫入失敗還原的串接——那是 Adapter 層 `CommitWriteError`，已在 `arcpy_legacy_adapter.confirm_commit` 內自我完成，不需要外部呼叫端。
- 不主動對 db 做定期 integrity check；只在開啟／損毀時被動觸發還原。
