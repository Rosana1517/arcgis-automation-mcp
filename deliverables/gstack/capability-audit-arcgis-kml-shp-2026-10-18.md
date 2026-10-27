# ArcGIS 操控能力審計：圖層操作、KML/SHP 匯入匯出與工具調用

**日期**：2026-10-18
**場景**：能力審計（用戶提問：是否可實際交付連接 ArcMap 操作圖層、匯入/開啟/匯出 KML/SHP、並調用 tools 達成指定效果）
**參與成員**：調查員（gstack-investigator-2）+ 安全官（gstack-security-officer-3）
**證據基礎**：run_store（runs.db）、bridge_audit.log、arcmap_audit.log、代碼靜審 + 邊界/篡改/提交三組斷言實測。全程只讀，未改任何專案檔案。

---

## 📌 TL;DR（執行摘要）

- 整體結論：🟡 **有條件通過**——圖層操作與 SHP 匯入/匯出已達真機可交付；KML 匯出「碼在、零真機證據」，不可現在宣稱交付
- 阻塞項：① KML 匯出 0 次真機紀錄、0 個產物；② 橋接（前端 HTTP 鏈）registry 只受理 buffer 一個工具，KML 進不了兩段式人工核准鏈
- 下一步：用戶核准後，由 QA 在真機補跑一次 kml_export 驗證（MCP propose→preview→confirm），把 KML 從「代碼存在」升級為「真機實證」

---

## 🎯 核心結論卡片

| 項目 | 內容 |
|------|------|
| Go / No-Go | 🟡 條件 Go（圖層/SHP 🟢 Go；KML 🟡 條件） |
| 嚴重度分布 | 🔴 0 / 🟠 0 / 🟡 4 / 🟢 若干 |
| 關鍵行動項 | 6 條（見行動清單，P0 為 KML 真機驗證） |
| 建議負責方 | P0 用戶核准+QA；P1 工程（橋接 registry 擴容）；P2 工程（邊界補查/審計欄位/註冊表同步） |

**對用戶三問的證據級判斷**（依 AGENTS.md 證據等級：real_machine > integration > unit > mock）：

| # | 問題 | 判斷 | 證據 |
|---|------|------|------|
| 1 | 實際連接 ArcMap 操作圖層 | ✅ **能（真機）** | add_layer 真機成功 476 次（含 blank_seed.mxd + trace_points3.shp 真實路徑）；唯讀讀取 read_state/mapstate 走真機 ArcMap Py2.7 子行程 |
| 2a | SHP 匯入/開啟 | ✅ **能（真機）** | add_layer 吃 .shp/.lyr；副檔名白名單核驗通過 |
| 2b | SHP 匯出 | ✅ **能（真機）** | buffer/clip/intersection 產出 .shp：run_store 51 runs／31 succeeded，輸出含 Esri CreaDate（arcpy 真機生成） |
| 2c | KML 匯入 | 🟡 **半能（碼在，0 實證）** | add_layer 支持 .kml/.kmz（KMLToLayer→_kml_converted 產 .lyr），審計 0 次 |
| 2d | KML 匯出 | ❌ **暫不能宣稱** | kml_export 碼在（LayerToKML + pure-Python fallback），但審計 0 次、全專案 0 個 .kml/.kmz 產物；碼內註釋記載 ArcMap 10.3 真機曾報 ERROR 000814 |
| 3 | 調用 tools 達成指定效果 | ✅ **能（限白名單）** | 23 個 adapter action + 21 個工作流節點，循 propose_change→(核准)→confirm_commit；無任意 GP 透傳（守衛測試實證），符合 AGENTS.md |

---

## 1. 各成員核心結論

### 🔍 調查員（能力清單與證據盤點）
核心判斷：系統能力呈「兩條通道、冷熱不均」——MCP stdio 通道工具完備且有大量真機紀錄，但 HTTP 橋接前端只打通 buffer 一條垂直切片（buffer_orchestrator.py:64 硬編碼 tool_id="buffer"、execution_service.py:49-50、jobs.py:37-43），其餘工具為孤島。真機實證集中在圖層新增與 buffer 系；kml_export 及其餘約 12 個 adapter 動作（編輯類、export_to_excel、symbology 等）有碼無真機紀錄。匯總：MCP audit 1843 行中 propose_change success 476 / confirm_commit 335；動作統計 add_layer 476、export_layout(PDF) 227、intersection 42、clip 42、add_xy_table 34、buffer 30。

### 🛡️ 安全官（檔案操作護欄與邊界實測）
核心判斷：檔案路徑護欄錨定 fail-closed（workspace_paths.py:196-212：根未設即拒；:164 錨定前綴比對），實測 `..` 穿越／同盤前綴偽造（C:\wsx）／UNC／跨碟／相對逃逸全 REJECT，`%3a` 編碼不逃逸；MCP 邊界（server_boundary.py:37-43 五個 SPEC_PATH_KEYS）對 KML 匯入 data_path／匯出 output_path／preview_path 界外全 REJECT；adapter 雙檢（propose 與 confirm 各跑一次）、工作流鏈錨定 mxd 同目錄、副檔名白名單、覆寫防護（拒已存在輸出含 SHP sidecars）逐環實證有效。橋接兩段式 digest 覆蓋 arguments（含路徑），篡改路徑／錯 digest／空核准人實測全 REJECT。缺口：核准文字門只落在 buffer（KML 根本進不了本鏈）；MCP propose/confirm 鏈設計上無人工核准環；approved_by 是自由文字非認證身分。工具調用邊界乾淨：無 raw 透傳、開關不存在、23 個白名單 action。總判定：KML/SHP 檔案操作 🟡 條件交付；調用 tools 🟢 可交付（限白名單）。

---

## 2. 綜合審查發現（去重後按嚴重度排序）

| # | 嚴重度 | 類別 | 位置 | 問題描述 | 建議 | 來源成員 |
|---|--------|------|------|---------|------|---------|
| 1 | 🟡 | 能力缺證 | arcpy_legacy_geoprocessing.py:122-157 | kml_export 代碼在但 0 真機紀錄、0 產物；碼內註釋記載 ArcMap 10.3 真機 ERROR 000814 前科 | 用戶核准後真機驗證（本輪 P0） | 調查員 |
| 2 | 🟡 | 架構瓶頸 | buffer_orchestrator.py:64 / execution_service.py:49-50 / jobs.py:37-43 | 橋接 registry 只受理 buffer，KML/add_layer 進不了前端兩段式人工核准鏈 | registry 增列工具 + orchestrator 多工具化 + 前端工具選擇 | 調查員+安全官 |
| 3 | 🟡 | 治理缺口 | MCP propose/confirm 鏈 | MCP 直連 agent 可無人工核准寫 .mxd/GP 產物（限工作區內）；工作流鏈 confirm_commit 硬編 preview-only | 要嘛加核准環，要嘛列為已知接受風險並文檔化 | 安全官 |
| 4 | 🟡 | 邊界缺口 | server_boundary.py:23-24 | symbology_layer_file 未列入 SPEC_PATH_KEYS 邊界校驗 | 補查或證實其不可作路徑逃逸面 | 安全官 |
| 5 | 🟢 | 可追溯性 | bridge_audit.log（store_meta.py:89-101） | 路徑不入審計檔，digest 可綁定但還原路徑需查 run_specs.json 側表 | 審計欄位補 arguments 摘要 | 安全官 |
| 6 | 🟢 | 可用性 | buffer_orchestrator.py:121-124 | pending 存記憶體上限 32、重啟失效（不影響安全，影響 qty） | 持久化 pending store | 安全官 |
| 7 | 🟢 | 文檔漂移 | tool_registry.py:54-92 | 舊註冊表僅 5 個定義，與 adapter 實際 23 actions 不同步 | 同步或廢棄舊表 | 調查員 |
| 8 | 🟢 | 身份治理 | service.py:147-149 | approved_by 自由文字非認證身分 | 後續引入身分綁定 | 安全官 |

（已知優勢項：digest 雙卡防篡改、fail-closed 路徑根、覆寫防護、無 raw 透傳——均為實測實證，非文檔宣稱。）

---

## ✅ 行動清單

| # | 行動 | 負責方 | 緊急度 | 期望完成 |
|---|------|--------|--------|---------|
| 1 | 用戶核准後，QA 在真機跑 kml_export 全鏈驗證（MCP propose_change→preview→confirm_commit，輸出嚴格限定 workspace/，核產物與 audit 留痕） | QA + 用戶核准 | P0 | 下次會話 |
| 2 | 橋接 registry 增列 kml_export/add_layer，打通前端兩段式人工核准鏈（execution_service.py + buffer_orchestrator 多工具化 + 前端工具選擇） | 工程 | P1 | 視用戶優先級 |
| 3 | MCP 無核准直寫風險：加核准環或文檔化為已知接受風險 | 工程 + 安全官覆核 | P1 | 視用戶優先級 |
| 4 | symbology_layer_file 補邊界校驗 | 工程 | P1 | 隨下次改動 |
| 5 | bridge 審計欄位補 arguments 摘要（便攜追溯） | 工程 | P2 | 排期 |
| 6 | tool_registry.py 與 adapter 23 actions 同步（或廢棄舊表） | 工程 | P2 | 排期 |

---

## ⚠️ 待完善 / 已知局限

- 本審計為只讀調查 + 邊界斷言實測；KML 真機驗證為寫操作，按 AGENTS.md 必須人工確認後方可執行，尚未進行
- 本環境無 pytest，安全官的斷言以直接執行程式碼實證；調查員跑通的 13 個 kml_export 單元測試為 mock 級，不得作真機證據
- MCP audit 與 run_store 的時間窗為 2026-10-03 → 10-18，更早歷史未納入

---

## 📚 成員產出索引

- gstack-investigator-2（調查員）原始產出：MCP 9 工具清單、端點連通映射、真機證據表（10 個 buffer run_id + MCP audit 統計）、能力三分類
- gstack-security-officer-3（安全官）原始產出：校驗點實測清單、執行鏈完整性、STRIDE 表、雙判定（🟡/🟢）
- 隊友故障記錄：安全官 -2 實例 500 框架故障未產出（由 -3 重試完成全程）

---

## 3. 真機驗證結果（2026-10-18 晚輪，主理人執行）

用戶批准後，QA 成員兩次基礎設施故障（Write 工具 content 參數傳輸失敗、PacRpcClient 5s 超時）未產出，由主理人接手編寫並執行 `tests/realmachine_kml_export_acceptance.py`（Py3.9 驅動 → ArcMap 10.4.1 Py2.7 真機），**11/11 ALL PASS**：

| # | 案例 | 狀態 | 證據 |
|---|------|------|------|
| case0 | 資產預檢 | ✅ PASS | Py2.7 + 種子 mxd + trace_points3 家族在位 |
| case1a | 清 mxd relativePaths | ✅ PASS | 真機 relativePaths=False 存檔成功 |
| case1 | 種子 mxd 加圖層 | ✅ PASS | add_layer 真機，圖層 trace_points3 入 mxd |
| case2 | **KML 匯出主鏈** | ✅ PASS | fallback 通道：317B、2 Placemark、座標 120.9821,22.6407,0（trace_points3 真實座標） |
| case3 | confirm 自撞閘門 | ✅ PASS | 「輸出已存在，拒絕覆寫」+ 原檔位元組不變 |
| case4 | 隔離版兩段式 | ✅ PASS | _preview_mode 正確配置時 propose 只寫隔離檔、confirm 產正式 .kml |
| case5a | 界外輸出路徑 | ✅ PASS | WorkspaceBoundaryError 拒絕 |
| case5b | .txt 副檔名 | ✅ PASS | ValueError 拒絕 |
| case5c | 不存在圖層名 | ✅ PASS | LayerNotFoundError 拒絕 |
| case6 | **KMZ 匯出** | ✅ PASS | 原生 LayerToKML 對 .kmz 真機可用：1333B ZIP（doc.kml + 符號 PNG，2 Placemark） |
| case7 | 證據留存 | ✅ PASS | 產物與 evidence.json 落 deliverables/gstack/kml-verification-2026-10-18/ |

**通道事實（真機）**：原生 `LayerToKML` 對 `.kml` 輸出在 ArcMap 10.4.1 失敗（ERROR 000840「not a Layer」+ 000814「Invalid file type」）→ pure-Python fallback（合法 KML 2.2 XML）頂替；對 `.kmz` 輸出原生通道可用（真 ZIP）。

**發現的產品問題（真機實證，非推論）**：
1. **兩段式預覽隔離缺口（原 🟡 2 升級為實證）**：適配器層 kml_export 的 propose 直接把正式 .kml 寫到 output_path（`arcpy_legacy_adapter.py:117-120` 無 kml_export 重導向；`mcp_tools.py:90-93` 隔離清單只有 buffer/clip/intersection）→ confirm 必被自己的 OUTPUT_EXISTS 擋死。修法：把 kml_export 加入該清單（與 buffer 同等待遇）。
2. **種子 mxd 相對路徑基準污染 dataSource**：mxd 若啟用相對路徑儲存，add_layer 存入的絕對路徑讀回時被按舊基準拼成雙重化路徑（真機復現），fallback 的 SearchCursor 隨即 cannot open。緩解：先 `relativePaths=False` 存盤（case1a 已實證有效）；長效修法待工程評估。
3. 非 ASCII 路徑另有 cp950 位元組汙染形態（見 `_ascii_tmp_root` 註釋）——真機實測與 8.3 短路徑規避方案已寫入驗收腳本。

**結論更新**：kml_export 從「碼在、0 真機證據」升級為 **真機實證可交付**（.kml 走 fallback、.kmz 走原生）；上述問題 1/2 為交付前應修的行動項（見行動清單 #2 之外新增 P1）。

**證據檔案**：`deliverables/gstack/kml-verification-2026-10-18/`（kml_a fallback 樣本、kml_b 兩段式樣本、kml_c 原生 KMZ 樣本、evidence.json 全案例數據）。

---

> 本報告由軟件工坊 AI 協作生成，關鍵決策請由工程負責人復核。
