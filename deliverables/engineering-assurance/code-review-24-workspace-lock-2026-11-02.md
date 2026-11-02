# 程式碼審查報告 — SPEC v2.5 §24 Execution Queue（WorkspaceLock）

**日期**：2026-11-02
**工作流**：工作流 1（全面程式碼審查）
**參與成員**：主理人（Zhen）自行執行；實作由 queue-impl 完成
**變更基線**：commit `b75b764`（父 `79e4eb3`）

---

## 📌 TL;DR（執行摘要）

- **整體結論**：§24 的最小可用版本（per-project 互斥）已落地且**互斥有效性有實證**——獨立探針顯示第二個行程在贏家持鎖區間內被拒，不是「剛好沒撞上」。
- **嚴重度分布**：🔴嚴重 0 / 🟠高 0 / 🟡中 2 / 🟢低 4
- **阻塞 / 非阻塞**：無阻塞項。兩個 🟡 都是「有程式碼但沒有任何驗證」的覆蓋缺口，不是已知缺陷。
- **附帶修復**：`jobs_store` 的**資料遺失鏈**（壞備份覆蓋好資料）已修，改動限於備份機制，還原語義未動。

---

## 🎯 核心結論卡片

| 項目 | 內容 |
|------|------|
| 整體評級 | 🟡 有條件通過 |
| 阻塞項數量 | 0 |
| 關鍵行動項 | 4 條 |
| 建議下一步 | 補 GUI busy 提示與 server HTTP 回應的驗證，再進入 #8 |

---

## 🔍 審查發現（按嚴重度排序）

| # | 嚴重度 | 類別 | 位置 | 問題描述 | 建議修復 |
|---|--------|------|------|---------|---------|
| 1 | 🟡中 | 測試 | `gui_workflow.py` busy 分支 | `except WorkspaceBusyError → q.put(("busy", ...))` 與 `_poll_wf_queue` 的 busy 分支**零測試覆蓋**，只做了程式碼路徑閱讀 | 用假 self 測試鎖住旗標契約（不需 Tk），或真啟動走查一次 |
| 2 | 🟡中 | 測試 | `workflow_server_run_api.py` | `/api/workflow/run` 被鎖擋下時回什麼 HTTP 碼／JSON **未驗** | 補一條端點測試：持鎖時打該路由，斷言狀態碼與 body |
| 3 | 🟢低 | 併發 | `workspace_lock.py:211` `_release` | 無條件 `unlink`，未驗證鎖檔是否仍屬於自己（理論 ABA，與 `_reclaim` 同族） | 已評估**實務不可達**：`_release` 只在持有者行程存活時執行，而 `_pid_alive` 對存活行程回 True，不會被判定 stale 而回收。記錄理由即可 |
| 4 | 🟢低 | 併發 | `workspace_lock.py:284` `_HELD` | 同行程對同一專案重入會對**自己**報「另一個執行正在使用」，訊息具誤導性 | 目前無此呼叫路徑（節點動作不遞迴呼叫 `execute_workflow`）。若未來出現巢狀執行，需改成 refcount 或明確報「不可重入」 |
| 5 | 🟢低 | 維護 | `jobs_store.py` | 改完**剛好 300 行**，零餘裕，下一個人加一行就紅 | 下次動這個檔時順手拆檔（`_backup_*` 可獨立成模組） |
| 6 | 🟢低 | 部署 | `workspace_lock.py:75` `lock_dir()` | 若 `LOCALAPPDATA` 被重導到網路磁碟（漫遊設定檔），`O_EXCL`/`rename` 的原子性在 SMB 上不保證 | 文件註記；企業部署時應把 `ARCGIS_LOCK_DIR` 指到本機磁碟 |

---

## ✅ 三處「偏離指示」的覆核結論

實作者主動回報了三處與我原先指示不同，逐項覆核：

| 偏離 | 我的判定 | 理由 |
|------|---------|------|
| `_reclaim` 用 `os.rename` 而非 `os.unlink` | **接受，且是修正** | `unlink` 有 ABA：A 判 stale 後、unlink 前，B 可能已回收並建立自己的鎖，A 的 unlink 會刪掉 B 的鎖 → 兩者同時持鎖。`rename` 是原子的，只有真搬走檔案的一方成功 |
| `_read_holder` 加 0.5 秒 settle 等待 | **接受** | `O_EXCL` 是「先建檔、再寫 JSON」，剛建好的微秒內檔案是空的。若空檔直接判 stale，後到者會刪掉先到者的鎖——同一個 ABA 家族 |
| 多改 `arcmap_mcp_server/workflow_tool.py` | **接受** | 它 `from ...executor import execute_workflow` 直接繞過鎖，正是我要求防的「第四個入口」。MCP 不該是例外——互斥的目的是保護專案檔，與入口無關 |

---

## 八大關卡

| 關卡 | 狀態 | 證據 / 缺口 |
|---|---|---|
| 1 需求 | PASS | §24 有效版在 PART I 第 772 行；只實作 `WorkspaceLock` 部分，`RuntimeLane`／`QueuePriority` 明確未做且已在 docstring 聲明 |
| 2 邊界 | PASS | 空路徑 → `@no-project`；損毀鎖檔 → 0.5 秒後判 stale（不會永久鎖死）；大小寫不同路徑 → `normcase` 同鍵 |
| 3 安全 | PASS | 鎖目錄不在使用者 workspace（避免污染與邊界政策衝突）；**Windows 不用 `os.kill(pid,0)`**（會真的殺掉持有者） |
| 4 效能 | PASS | 預設 `timeout=0.0` 立刻報忙，不排隊；輪詢間隔 50ms |
| 5 維護 | PASS | 單檔 293 行；`run_guard` 47 行；職責單一 |
| 6 測試 | **部分** | 7 條鎖測試全綠且驗收題已證紅；但 GUI busy 與 server HTTP 兩條路徑 NOT RUN |
| 7 監控回滾 | PASS | 鎖檔內含 `pid` / `purpose` / `acquired_at` / `host`，busy 訊息可直接餵給使用者；`atexit` 兜底 |
| 8 責任驗收 | PASS | 無未解 P0/P1 |

---

## 驗證記錄

| 檢查項目 | 命令 | 結果 | 重要輸出 |
|---|---|---|---|
| Lint | `python -m ruff check src tests` | PASS | All checks passed |
| 型別 | `python -m mypy src` | PASS | no issues found |
| 鎖 + store 測試 | `pytest tests/test_workspace_lock.py tests/test_jobs_store.py -q` | PASS | 26 passed |
| 安全電池 | `pytest -q -m "not realmachine and not gp and not dist_smoke"` | PASS | **1570 passed / 4 skipped / 13 deselected**（98.6s） |
| 跨行程互斥（獨立探針，非重用測試 helper） | `.tmp/probe_lock.py` | PASS | A 持鎖 164.188→165.399；B 被拒於 **164.446**（落在 A 的區間內）；不同專案 C/D 區間重疊 → 粒度正確 |
| 驗收題「換 threading.Lock 必須轉紅」 | 實作者實測 | PASS | 兩獨立行程持鎖區間**完全相同**（.031→.833），`assert 2 == 1` 失敗 |

---

## 需求追蹤

| 需求 | 對應程式 | 對應測試 | 結論 |
|---|---|---|---|
| `WorkspaceLock` | `workspace_lock.py` | 7 條 | PASS |
| 跨行程互斥 | `O_EXCL` + pid 檢查 | `test_cross_process_mutual_exclusion` | PASS（已證偽對照） |
| `RuntimeLane` | — | — | **未實作**（明確聲明，非遺漏） |
| `QueuePriority` | — | — | **未實作**（`ARCGIS_WORKSPACE_LOCK_WAIT` 是未來掛載點） |
| `Cancellation` | 既有 `ActiveRunRegistry` | — | 不在本次範圍 |

---

## 未驗證範圍、限制與風險接受

- **GUI busy 提示未真啟動 Tk 走查**：`except WorkspaceBusyError` 分支與 `_poll_wf_queue` 的 busy 處理只做了程式碼路徑確認（error 分支本來就會走到 `_wf_finish()`，新分支照同一條路走）。**NOT RUN**。
- **`workflow_server` HTTP 端點未實跑**：只確認 import 換來源、模組可載入。被鎖擋下時的 HTTP 狀態碼與 JSON body 未驗。**NOT RUN**。
- **pid 重用**：作業系統把 pid 回收給新行程時會誤判「還活著」→ 該專案卡住直到那個行程結束。刻意不做 mtime TTL（長跑任務會超過任何合理 TTL，誤判等於直接打破互斥），這是同一個取捨的另一面。
- **WAL 副作用未跨行程實測**：`jobs_store` 改 WAL 後，若另一行程持有連線時強制 `restore_from_backup` 會怎樣，只靠推論（連線全關時 SQLite 會 checkpoint 並刪 `-wal`），未做實驗。
- **`ARCGIS_WORKSPACE_LOCK_WAIT > 0` 的輪詢路徑無測試**（7 條全用預設 0.0）。

---

## ✅ 行動清單

| # | 行動 | 負責角色 | 緊急度 | 預期完成 |
|---|------|---------|--------|---------|
| 1 | 補 `workflow_server` 被鎖擋下時的端點測試（狀態碼 + body） | testing-expert | P2 | 進 #8 前 |
| 2 | 補 GUI busy 分支的假 self 測試 | testing-expert | P2 | 進 #8 前 |
| 3 | 企業部署文件註記：`ARCGIS_LOCK_DIR` 必須指本機磁碟 | tech-writer | P3 | 交付前 |
| 4 | `jobs_store.py` 拆檔（目前剛好 300 行，零餘裕） | code-reviewer | P3 | 下次動該檔時 |

---

## 📚 成員產出索引

- queue-impl（實作）：commit `b75b764`，含三處偏離的技術理由與 NOT RUN 清單
- queue-design（設計）：§24 設計方案（鎖粒度、跨行程必要性、機制取捨、測試策略）
- 主理人：獨立互斥探針、全套驗證、偏離覆核

---

> 本報告由工程保障團隊 AI 協作生成，關鍵決策請由人類工程負責人複核。
