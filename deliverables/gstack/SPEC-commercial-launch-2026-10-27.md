# SPEC：全通路打通與商用上線（雙棲 ArcGIS + QGIS）

- **日期**：2026-10-27
- **狀態**：草案（待定案）
- **基準版本**：`main` @ `aef8a3b`
- **延伸自**：`deliverables/gstack/commercialization-readiness-gap-2026-10-20.md`（下稱「10-20 評估」）、`deliverables/gstack/dual-engine-qgis-arcgis-plan-2026-10-26.md`（下稱「雙棲計畫」）
- **接手文件**：`deliverables/gstack/HANDOFF-dual-engine-commercial-2026-10-27.md`
- **證據規範**：依 `AGENTS.md` 宣判衛生 R1–R8。本文所有「通過」都標證據等級；超過 24 小時的真機證據一律視為 `STALE`。

---

## 0. 結論：還差多遠

| 目標等級 | 客戶能做什麼 | 距離（工程） | 現在 |
|---|---|---|---|
| **L1 全通路打通（內部可用）** | 從任一產品入口下指令，任一可用引擎都能「預覽→人工確認→寫入」 | **約 1 週**（5 個 P0） | ❌ 未達成 |
| **L2 付費受限試點** | 開發商陪同、單機、客戶自有 GIS 環境，收部署與驗收費 | L1 再加 **約 3–4 週**（10 個 P1，含法務與試點合約） | ❌ |
| **L3 正式商用（無人陪同、盒裝販售）** | 客戶自行安裝、多機、可更新、有支援 | L2 再加 **約 8–10 週**（P2） | ❌ |

**一句話**：功能層已經大致齊了（ArcGIS 23 個 action 曾經真機全通過；QGIS 新增 10 個 action，其中 3 個已真機實證），**但從「產品入口」走到「引擎」這一段，目前沒有任何一條路線同時「能跑」又「有 24 小時內的真機證據」**。最接近的是「直接呼叫 `QgisAdapter`」，這不是產品入口。

三個最硬的阻擋：
1. **QGIS 的預覽隔離是壞的**（P0-1）：propose 會直接寫入正式輸出，接著 confirm 會被「拒絕覆寫」擋掉。違反 `AGENTS.md`「先預覽、人工確認才能寫入」。
2. **ArcGIS 引擎在這台機器上目前是掛的**（P0-2）：`import arcpy` 報 `RuntimeError: NotInitialized`（取證 2026-10-26 15:31 UTC）。
3. **GUI 控制台與授權閘整個沒進版控**（P0-6）：`gui-redesign/` 是未追蹤目錄。

---

## 1. 名詞與分級定義

- **產品入口**：使用者或 AI 實際下指令的地方。共五個：
  - (a) MCP server 工具（`arcmap_mcp_server/server.py`：read_state / propose_change / confirm_commit 等）
  - (b) 工作流（`run_workflow`、`requirement_intake` → `MCPTools`）
  - (c) GUI 控制台（`gui-redesign/bridge/`：`http_api` → `service` → v2.5 契約層）
  - (d) EXE 交付包（`dist/*.exe`，由 `build_exe.ps1` 產出）
  - (e) LLM 規劃段（`plan_operations` 把需求轉成 change_spec 序列）
- **引擎**：`arcpy_legacy`（ArcMap 10.4.1）、`qgis`（QGIS 4.2.3）。`arcpy_pro` 本機沒有，不在本次範圍。
- **全通路打通**：每個產品入口 × 每個「宣稱支援」的引擎，都能完成「read_state → propose（不寫正式輸出）→ 人工確認 → confirm（寫入且不覆寫）」，並有 24 小時內的真機證據。

---

## 2. 現況矩陣：產品入口 × 引擎

證據等級依 `AGENTS.md`：`real_machine` ＞ `integration` ＞ `unit` ＞ `mock` ＞ `documentation`。

| 入口 \ 引擎 | ArcGIS（arcpy_legacy） | QGIS |
|---|---|---|
| (a) MCP server 工具 | ⛔ 引擎掛（arcpy `NotInitialized`）。程式路徑 10-26 12:36 曾 gate 22/22 通過 → **STALE** | 🟠 已分流（`115606d`），但 **propose 會寫正式輸出（P0-1）**；執行中的 server 需重啟才會讀 `qgis_root.txt`；**沒有透過 MCP 工具的真機紀錄**（只有 unit） |
| (b) 工作流 | ⛔ 引擎掛；過去真機紀錄 **STALE** | 🟡 已接（`25c8d46`）。`QgisAdapter` 直接呼叫已真機實證 buffer／reproject／dissolve；**新 7 個 action 不在隔離清單（P0-1）**；沒有透過 `run_workflow` 的真機紀錄 |
| (c) GUI 控制台 | ⛔ 引擎掛；10-21 全鏈真機驗證 **STALE** | ❌ **未接**（`gui-redesign/` 對 `select_engine`／`QgisAdapter` 零命中） |
| (d) EXE | ❌ **落後**：EXE 是 10-26 19:01，之後有 14 個 `.py` 改動 | ❌ 同上，且雙棲路徑從未在 EXE 內驗證 |
| (e) LLM 規劃 | 🟡 prompt 涵蓋 legacy action；模型 `agnes-2.5-flash` 10-26 已恢復 → **STALE** | ❌ prompt 對 6 個新 QGIS action（dissolve／union／difference／centroids／reproject／spatial_join）**零命中**，LLM 不會規劃它們 |

**能宣稱的**（有證據）：
- QgisAdapter 在真機上以 `ARCGIS_QGIS_ROOT=D:\安裝位置` 跑通 buffer（地理座標自動投影 EPSG:3826，成果四邊各外擴正好 300m）、reproject、dissolve。等級 `real_machine`，但入口是「直接呼叫 adapter」。
- 單元／整合測試：雙棲相關 57 passed、mypy 乾淨（2026-10-26）。

**不能宣稱的**：任何一個產品入口「全通路可用」。

---

## 3. 缺口清單與驗收標準

每一項都寫明「完成判準」。完成判準必須有 R2 三件套（取證時間＋取證命令＋原始輸出）。

### P0：阻擋 L1（全通路打通）

#### P0-1 QGIS 預覽隔離壞掉 🔴
- **事實**：`QgisAdapter.propose_change` 只在呼叫端給 `_preview_output_path` 時才寫到隔離位置，否則寫正式 `output_path`（`qgis_adapter.py:78`）。
  - MCP server 路徑（`qgis_route.py`）從不設定 → **所有 QGIS action** 的 propose 都寫正式輸出。
  - 工作流路徑（`mcp_tools.py:97`）只隔離 `buffer/clip/intersection/kml_export` → 新 7 個 action 的 propose 寫正式輸出。
  - 後果：propose 後 confirm 會被 `confirm_commit` 的「拒絕覆寫（SPEC S2）」擋下，流程自相矛盾。
- **修法（建議）**：隔離責任收進 `QgisAdapter` 自己——propose 一律寫到 adapter 自建的隔離暫存目錄，不依賴呼叫端旗標。這是 10-20 評估 🟠-12（kml_export 隔離缺口）的同一個教訓。
- **完成判準**：
  - 單元：每個 QGIS action 的 propose 都不碰正式路徑（10 個 action 參數化測試）。
  - 變異測試：把隔離拿掉後測試必須轉紅。
  - 真機：MCP 工具 propose → 正式路徑無檔；confirm → 產出且通過幾何驗證。

#### P0-2 ArcGIS 引擎恢復，或正式降級 🔴
- **事實**：`C:\Python27\ArcGIS10.4\python.exe -c "import arcpy"` → `RuntimeError: NotInitialized`（2026-10-26 15:31 UTC）。原因：診斷途中把授權切成 Single Use（`SEAT_PREFERENCE=Fixed`），但 `REGISTERED` 為空，該單機授權並未授權；原本 GUI 能用的是 Concurrent Use（`@localhost`）。另外，獨立 Python 的 GP 引擎在此之前就有原生空轉卡死（見記憶 `realmachine-worker-timeout-root-cause`）。
- **兩條路，擇一**：
  - (a) 恢復：ArcGIS Administrator → Desktop 切回 Concurrent Use → 重跑 `python verify_status.py --probe-gp` 與 `tests/realmachine_phase1_gate_matrix.py`。
  - (b) 降級：產品文件與 `read_state` 明確宣告「此機 ArcGIS 引擎不在支援範圍」，所有 ArcGIS 格子標為「不支援」而非「通過」。
- **完成判準**：(a) gate matrix 22/22、exit 0、24 小時內；或 (b) 文件與 supported_actions 一致，且不出現任何 ArcGIS「可用」宣稱。

#### P0-3 部署設定不得綁死開發機 🔴
- **事實**：`workspace_root.txt`（內容是使用者論文資料夾）與 `qgis_root.txt`（`D:\安裝位置`）已進版控。乾淨 clone 會帶著別人的路徑。
- **修法**：改成 `.example` 進版控、實際檔案由安裝流程產生並列入 `.gitignore`；server 啟動時缺檔要給明確錯誤，而不是默默拒絕。
- **完成判準**：乾淨 clone 不含個人路徑；安裝腳本產生兩檔；server 重啟後 `read_state` 對 `.qgs` 能回應、對 `.mxd` 能正確判斷工作區。

#### P0-4 透過 MCP 工具的 QGIS 真機端到端 🔴
- **事實**：目前 QGIS 真機證據都是「直接呼叫 adapter」，沒有一筆是走 MCP 工具。
- **完成判準**：重啟 arcmap server 後，用 MCP 工具跑 `read_state → propose_change → confirm_commit`（buffer 300m，捷運），取得三件套。把這支流程寫成 `tests/realmachine_qgis_mcp_e2e.py`（現在的驗證腳本只在 session scratchpad，沒有進 repo）。

#### P0-5 pre-commit 必須能在健康機器上通過 🔴
- **事實**：最近 7 個 commit 有 6 個是 `--no-verify` 落地。hook 跑完整套件，其中混了：需要可用 GP 引擎的真機測試、已登記 flaky 的 HTTP 護欄測試、會因 git 改 mtime 而轉紅的 `dist_exe_smoke`。
- **修法**：真機與 GP 相依測試加 marker、移出 pre-commit（改由手動或 nightly 跑）；hook 讀取 `tests/FLAKY_REGISTRY.txt`（R5）；`test_bridge_http_guards` 的 flaky 修掉或隔離。
- **完成判準**：在健康機器上 `git commit`（不帶 `--no-verify`）一次通過；hook 耗時 < 3 分鐘。

#### P0-6 GUI 控制台與授權閘沒進版控 🔴
- **事實**：`gui-redesign/` 是未追蹤目錄，裡面有 GUI bridge、`license_gate.py`（10-20 評估 A1 的收費載體）、`http_api.py`、`service.py`。另有 15 份以上 `deliverables/` 評估文件也沒進版控。
- **完成判準**：審視後納入版控（或明確搬到獨立 repo 並記錄位置）；`tests/test_bridge_http_guards.py` 引用的模組能從乾淨 clone 取得。

### P1：阻擋 L2（付費受限試點）

| # | 缺口 | 完成判準 |
|---|---|---|
| P1-1 | GUI bridge 接雙引擎（現零命中） | GUI 對 `.qgs` 專案跑 buffer 真機通過；risk/digest/approve 護欄對 QGIS 同樣生效 |
| P1-2 | EXE 重建並涵蓋 QGIS 路徑 | `dist_exe_smoke` 綠；EXE 內真機跑一次 QGIS buffer |
| P1-3 | LLM 規劃認得 QGIS action | `_PLAN_SYSTEM_PROMPT` 說明新 action 欄位；`test_supported_actions_contract` 擴到 QGIS adapter；真機讓 LLM 規劃一個 dissolve |
| P1-4 | 中文路徑：`qgis_process-qgis.bat` 經 cp950 會壞掉中文參數 | adapter 內建處理（直呼 `apps\qgis\bin\qgis_process.exe` 並自行設環境，或自動 ASCII 中轉）；以原始中文路徑 `捷運.shp` 真機跑通 |
| P1-5 | QGIS 成果寫回專案：目前 confirm 只產出資料檔，不加入 `.qgs`、沒有 export_layout | 試點最低要求：confirm 後圖層加入 `.qgs`、可匯出地圖 PDF |
| P1-6 | 地理座標偵測只讀 shapefile `.prj`；gpkg／geojson 會被誤判為投影座標 → 300 被當成「度」 | 改以 GDAL/QGIS 讀 CRS；gpkg 地理座標資料 buffer 真機正確 |
| P1-7 | 乾淨安裝（10-20 評估 B3 遺留） | 乾淨 VM 依安裝文件完成；含 QGIS 前置偵測、`.env` 與 `license-secret.key` 部署說明；還原演練 |
| P1-8 | 法務：EULA／Privacy／Support 定稿（C2）；第三方授權聲明 | QGIS 為 GPL-2.0+、GDAL 為 MIT。**建議不把 QGIS 打包進產品**，要求客戶自行安裝、本產品以外部行程呼叫；法務確認此模式 |
| P1-9 | 試點合約（C3） | 單機、開發商陪同、明列「未驗證項目」條款，簽署 |
| P1-10 | 狀態檔過期：`COMMERCIAL_READINESS_STATUS.md` 停在 10-23，未含雙引擎 | 以 `verify_status.py` 產生帶時間戳快照並更新兩份狀態檔 |

### P2：阻擋 L3（正式商用）

- Windows 程式碼簽章（`build_exe.ps1` 零 `signtool`）。
- SBOM 與 CVE 管理。
- 離線更新、授權金鑰輪換。
- 安裝矩陣：Win10／Win11 × QGIS 3.x／4.x × ArcMap 10.4–10.8；第二台機器、顧問獨立安裝。
- QGIS 版本相容：3.x 與 4.x 的演算法參數差異要有對照測試。
- 併發與多工作流（目前全部是單人序貫）。
- ArcGIS 側 MCP 工具統一走 adapter（目前 `.mxd` 仍走 arcpy codegen）。
- 核准綁 OS 身分（10-20 評估 🟠-1：`HumanApproval` 可由客戶端自組）。
- 支援與診斷流程（repro manifest、日誌收集）。
- ArcGIS Pro 路徑（需有 Pro 機器）。

---

## 4. 各級驗收標準（Definition of Done）

### L1 全通路打通
- [ ] P0-1 ～ P0-6 全部完成並有三件套。
- [ ] §2 矩陣中，「宣稱支援」的每一格都是 `real_machine` 且 ≤ 24 小時；不支援的格子明確標「不支援」。
- [ ] `python verify_status.py --probe-gp` 產生快照，無 STALE。
- [ ] 健康機器上 pre-commit 不帶 `--no-verify` 通過。

### L2 付費受限試點
- [ ] L1 全部成立。
- [ ] P1-1 ～ P1-10 完成。
- [ ] 試點機（非開發機）上完成一次乾淨安裝與完整業務流程（含中文路徑）。
- [ ] 對外宣稱只用有證據的說法（見 10-20 評估 §3 的五條紅線，仍然有效）。

### L3 正式商用
- [ ] L2 全部成立，且至少一家試點完成並回饋。
- [ ] P2 全部完成。
- [ ] 安裝矩陣全綠，獨立第三方覆核一次。

---

## 5. 時程（工程，單人全職估算）

| 週 | 內容 | 產出 |
|---|---|---|
| W1 | P0-1、P0-3、P0-5、P0-6（純工程，可並行）；P0-2 需使用者在 ArcGIS Administrator 操作 | 預覽隔離修好、hook 可過、版控補齊 |
| W1 末 | P0-4 真機端到端 | **L1 達成** |
| W2–W3 | P1-1 ～ P1-6（GUI、EXE、LLM prompt、中文路徑、寫回專案、CRS 偵測） | 試點功能面 |
| W3–W5 | P1-7 ～ P1-10（乾淨安裝、法務、合約、狀態檔），與商務並行 | **L2 達成** |
| W6–W14 | P2 | **L3 達成** |

估算前提：ArcGIS 引擎能在 W1 內恢復（P0-2 選 a）。若選擇降級（b），W1 省一天，但 L2 只能賣「QGIS 版」。

---

## 6. 風險

| 風險 | 影響 | 緩解 |
|---|---|---|
| ArcGIS 機器層揮發（R1/R7）：GP 引擎曾多次卡死又自癒 | ArcGIS 格子的證據很快過期 | 只用 ≤24h 快照宣判；產品主推 QGIS 引擎 |
| QGIS 3.x／4.x 演算法參數差異 | 客戶裝不同版本時失敗 | P2 相容測試；安裝時偵測版本 |
| GPL 授權 | 打包 QGIS 可能觸發 GPL 義務 | P1-8：要求客戶自行安裝 QGIS |
| 中文路徑 | 台灣客戶的資料幾乎都是中文路徑 | P1-4 列為試點必做 |
| 驗證只在單一開發機 | 換機就可能壞 | P1-7、P2 安裝矩陣 |
| 審查引用不實（10-20 評估：🟠 層 12 條只有 2 條成立） | 錯誤的缺口清單 | 本 SPEC 所有事實都附 `file:line` 或命令，接手者應抽驗 |

---

## 7. 不在範圍

- `.mxd ↔ .qgs` 專案互轉。
- 兩引擎符號設定的完整來回轉換。
- ArcGIS Pro 支援（需 Pro 機器，列 P2）。
- 雲端或多租戶部署。

---

## 8. 本 SPEC 的取證紀錄

| 事實 | 取證時間 | 命令 | 原始輸出摘要 |
|---|---|---|---|
| arcpy 無法 import | 2026-10-26 15:31 UTC | `C:\Python27\ArcGIS10.4\python.exe -c "import arcpy; ..."` | `RuntimeError: NotInitialized`（`_base.py:563` `listEnvironments`） |
| GUI／v2.5 未接 QGIS | 2026-10-27 | `grep -rln "select_engine\|QgisAdapter\|ADAPTER_QGIS" gui-redesign/ src/.../buffer_orchestrator.py ...` | 零命中 |
| LLM prompt 缺 QGIS action | 2026-10-27 | `grep -c <action> src/.../openai_compatible_client.py` | dissolve／union／difference／centroids／reproject／spatial_join 皆 0 |
| EXE 落後 | 2026-10-27 | `stat dist/*.exe`；`find src arcmap_mcp_server -name '*.py' -newer dist/...cli.exe \| wc -l` | EXE 2026-10-26 19:01；14 個 `.py` 較新 |
| QGIS server 路徑無預覽隔離 | 2026-10-27 | `grep -c '_preview' arcmap_mcp_server/qgis_route.py` | 0 |
| 工作流隔離清單 | 2026-10-27 | `grep -n kml_export src/arcgis_automation/mcp_tools.py` | `:97` 只含 buffer／clip／intersection／kml_export |
| GUI 未進版控 | 2026-10-27 | `git status --short` | `?? gui-redesign/` |
| QGIS buffer 真機正確 | 2026-10-26 | adapter e2e 腳本＋`ogrinfo -so -al` | Polygon、12 筆、Extent `(177099.68, 2502417.90)–(187732.63, 2503953.50)` |
