# 全流程真機驗證報告（2026-10-21）

**驗證目標**：確認「所有流程都可跑通、真機驗證可使用、可實際達到使用者需求」——即 GUI 控制台 → REST 橋接 → 兩段式護欄 → ArcMap Py2.7 worker → 產出可開檔的完整鏈，於真機以真實 HTTP 跑通，且護欄在真實請求下逐項被觸發。
**執行環境**：ArcMap 10.4.1（ArcInfo 授權）、真機 Windows、Py2.7 worker（`C:\Python27\ArcGIS10.4\python.exe`）、Py3.13 橋接（127.0.0.1:8765）、Py3.9 測試運行器。
**證據等級**：本報告全部條目皆為**真機實證**（real_machine），無 mock、無文檔推斷；唯一 NOT_RUN 段（LLM 上游通道故障）如實標記，不計入通過數。

---

## 1. 服務面（真機橋接存活確認）

| 項目 | 結果 | 證據 |
|---|---|---|
| 橋接監聽 | ✅ `TCP 127.0.0.1:8765 LISTENING` | `netstat -an` |
| `GET /`（GUI 控制台） | ✅ 200，115,653 B HTML | curl |
| `GET /api/mapstate` | ✅ 200，2 圖層／4 圖徵／wkid 4326 | curl（帶 `X-ArcGIS-Bridge: 1`） |
| `GET /api/runs` | ✅ 200，50 筆 run（含本輪 2 筆 succeeded） | curl |
| `GET /api/templates` | ✅ 200 | curl |

## 2. 兩段式執行鏈（read_state → plan → preview → confirm → execute → output）

真機以真實 HTTP 依序呼叫，非單測、非 mock：

1. **`POST /api/plan`**（引數：buffer `trace_points3.shp` → `liveverify_220843.shp`，100 meter）→ 200，回傳 `digest=bfd84e71…`、`risk.level=info`、`rules_sha256=aa2a0164…`、`label=live 全鏈驗證 buffer`（零副作用，未建 run）。
2. **`POST /api/execute`**（帶同一 digest＋`approved_by=live-verification-2026-10-21`）→ 200，`run_id=f5a118fa-c25a-43fa-ba47-07cbc22622a8`、`status=accepted`。
3. **輪詢 run 狀態** → `status=succeeded`，事件鏈完整 5 段：`['RunAccepted','RunStarted','Progress','Result','RunFinished']`。
4. **審計留痕**：`bridge_audit.log` 同 digest 的 plan／execute 兩筆（14:08:44 / 14:09:13 UTC），含 `approved_by`、`risk_level`、`rules_sha256`，plan↔execute 可憑 digest 互相勾稽。

產出以真機 ArcGIS Py2.7 獨立複驗（非信任橋接自述）：

```
liveverify_220843   | count=2 | fields=[FID, Shape, Id, name, BUFF_DIST, ORIG_FID] | areas=['0.0000027563','0.0000027563']
digestgate_1792591906 | count=2 | fields=[FID, Shape, Id, name, BUFF_DIST, ORIG_FID] | areas=['0.0000006882','0.0000006882']
```

兩份產出皆為可正常開啟的緩衝多邊形（圖徵數、BUFF_DIST／ORIG_FID 繼承欄位、面積 > 0 三項俱足；面積為度為單位故量級极小，`%.4f` 會四捨五入成 0.0000，此處以 10 位小數呈現）。

## 3. 護欄矩陣（真實 HTTP 逐項觸發）

| # | 場景 | 預期 | 實測 |
|---|---|---|---|
| 1 | 缺 `X-ArcGIS-Bridge` header | 403 | ✅ 403 |
| 2 | 白名單外 Host | 403 | ✅ 403 |
| 3 | 輸出路徑在工作區外（plan 層） | risk 自動升為 danger，須鍵入「確認執行」 | ✅ danger（審計日志 5 筆 danger plan 實證） |
| 4 | danger 缺 `approve_text`／錯字 | 400 | ✅ 400 |
| 5 | `approved_by` 空 | 400 | ✅ 400 |
| 6 | execute 缺 digest | 400 | ✅ 400 |
| 7 | digest 不匹配（換新輸出路徑隔離測試） | 400 `preview_digest does not match any pending preview` | ✅ 400，訊息逐字一致 |
| 8 | 正確 digest | 200 accepted | ✅ 200，`run_id=fea85c59-11ae-40f2-a38a-c03da4bbc617`，最終 `succeeded`，5 事件鏈完整 |
| 9 | 重放／覆寫已執行 digest | 400 | ✅ 400 |

要點：**風險等級由服務端依規則引擎重算（rules_sha256 記入審計），客戶端自帶 risk 不獲信任**；digest 一次性，重放即拒。

## 4. 獨立 QA 複驗（隊員 gstack-qa-lead-4，非本人自證）

| 套件 | 結果 |
|---|---|
| `tests/realmachine_ops_verify.py`（8 案） | 8/8 PASS，退出碼 0 |
| `tests/realmachine_layout_verify.py`（6 案） | 6/6 PASS，退出碼 0 |
| MCP stdio 全鏈（initialize→listing→ping→health_check→workflow） | PASS：`tool_count=9`、`health=ArcInfo/10.4.1/is_licensed=true`、workflow 2/2 |
| **合計** | **14 案 + stdio 全鏈，0 FAIL、0 NOT_RUN** |
| B2 護欄逆向驗證 | 重新命名 EXE → 護欄轉紅；touch 來源檔 → 護欄轉紅（證明非空跑） |

隊員同時更正本人一處驅動錯誤：真機 realmachine 腳本須以 **Py3.9**（ops／layout）與 **`.venv-mcp` Py3.11**（stdio，有 `mcp` client）執行；Py2.7 無法直接跑（`SyntaxError: Non-ASCII character`）——已採納，真機證據鏈不受影響。

## 5. 回歸

- 本輪最終全量回歸：`1033 passed, 3 skipped, 0 failed`（Py3.9，142s；3 skip 為缺 pytest-benchmark 外掛，已知與產品碼無關）。
- B2 冒煙護欄 `tests/test_dist_exe_smoke.py` 8 案含於其中，並經上述逆向驗證。

## 6. NOT_RUN（如實標記，不計通過）

| 段 | 原因 | 處置 |
|---|---|---|
| EXE 全鏈的 LLM 規劃段（propose→preview→confirm→output 經 GUI EXE） | 上游 `agnes-2.0-flash` 通道故障：HTTP 500 `get_channel_failed`＋429 免費層限額；同 key 試 5 個替代模型全 404；12:30 再探仍 500 | 待外部通道恢復後重跑；其餘 EXE 段（授權→環境→GP 健檢→CLI `--help`→MZ 頭）已真機通過 |
| 隔離第二台機器 | 無第二台 ArcMap 10.4.1 設備 | 需商務面決定「單機限制」條款或補設備 |
| GUI 雙擊啟動 | 未排程 | 建議下一輪補 |

## 7. 結論

針對「所有流程都可跑通、真機驗證可使用、可實際達到使用者需求」：

- **可跑通**：✅ 真機 HTTP 全鏈（plan→execute→succeeded→可開檔產出）＋護欄 9 場景逐項觸發＋14 案真機 verify＋stdio 全鏈＋1033 回歸全綠。
- **真機驗證可使用**：✅ 橋接存活、mapstate/runs/templates 唯讀端點正常、審計可勾稽、B2 護欄經逆向證明有效。
- **可實際達到使用者需求**：✅ 使用者核心路徑（選圖層→設緩衝→預覽→確認→取得 shapefile）在真機以真實 ArcInfo 授權完成；產出經 Py2.7 獨立複驗為合法圖徵。
- **剩餘缺口**：LLM 段（外部通道故障，非本專案缺陷）、隔離機、GUI 雙擊——三項皆如實記 NOT_RUN，未混入通過數。
