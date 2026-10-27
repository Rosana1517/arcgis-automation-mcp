# 商業化距離評估 — ArcGIS 自動化操控（ArcMap 10.4.1 真機聯動）

**日期**：2026-10-20
**場景**：商業化就緒度評估（產品商務 + 安全 + 工程三視角）
**參與成員**：產品官（gstack-product-reviewer）、安全官（gstack-security-officer）、QA 工程視角（gstack-qa-lead）、主理人自行核驗
**性質**：只讀評估，未修改任何產品碼

---

## 📌 TL;DR

- **整體結論：🟡 有條件推進——「付費受限試點」Go，「正式產品販售」No-Go。**
- **距離的本質**：功能早已不是瓶頸（20 個 action 全部真機已證、40 案真機 0 FAIL、單測審計當時 954 passed，第一梯次 A1–A5 落地後 **1018 passed / 4 skipped / 0 failed**）；卡住收費的是**部署、法務、安全運維**三類，且最硬的幾個斷點是工程師當天就能修的文件級問題，不是需要三個月的難題。
- **最嚴重發現（全部經主理人逐字抽驗）**：① GUI 控制台鏈完全沒有授權檢查，複製即得完整功能，等於收費沒有載體；② `dist/` 兩個 EXE 落後原始碼兩週（`src/`＋`arcmap_mcp_server/` 共 58 個 .py 改動）且全專案沒有任何測試啟動過它們；③ HTTP 護欄（`approve_text`／"確認執行"／Host 白名單／路徑封鎖清單）**零迴歸測試**；④ `build_exe.ps1:11,132` 明寫要顧問把含 LLM API Key 的 `.env` 複製到客戶機。
  （**第一梯次進度**：① 已由 A1 解除；③ 已由 A4 補上 11 案真實 HTTP 迴歸；④ 已由 A2 改寫；② 仍在第二梯次 B1/B2。）
- **方法論警告（本輪最重要的發現）**：同一批安全審查的 **🟠 層 12 條引用只有 2 條站得住**（另 9 條指向不存在或行數不夠的程式碼，見 §2 ⚖️ 區塊）。🔴 層 8 條因經我逐字覆核而全部屬實。**教訓：審查可信度不能整體採信。**
- **下一步**：第一梯次 A1–A5 已全部落地（見 §6 與 §8 附記）；第二梯次 B1/B2 已執行（EXE 以現碼重建、冒煙護欄入 tests/，詳 `deliverables/gstack/exe-rebuild-acceptance-2026-10-21.md`），剩下「文件收口 → 驗收包 → 第一家付費試點」三步。

---

## 🎯 核心結論卡片

| 項目 | 內容 |
|---|---|
| Go / No-Go | 🟡 付費受限試點 **Go**；正式產品販售 / 無人陪同部署 **No-Go** |
| 嚴重度分佈 | 🔴 8（全屬實）／ 🟠 12（僅 2 屬實）／ 🟡 10（共 30 項，見 §2） |
| 關鍵阻擋項 | 剩一項半：EXE 全鏈的 LLM 段未跑完（B1，外部通道故障記 NOT_RUN）、乾淨安裝未驗證（B3）。EXE 已以現碼重建且真機通過授權／環境／GP 健檢（B1/B2，2026-10-21）；授權載體（A1）、HTTP 護欄測試（A4）、金鑰外洩指示（A2）、內建密鑰後門（A3）、token 預設放行（A5）均已解除 |
| 引用可信度 | ⚠️ 安全官 🟠 層 12 條僅 2 條經覆核成立；本報告只把逐字覆核過的條目當可行動結論 |
| 3 個月最短路徑 | W1-2 文件與合規收口 → W2-4 驗收包打包 → W4-8 第一家付費試點（同步解除乾淨安裝＋試點簽署）→ W8-12 產品化補票 |
| 建議負責方 | 工程（授權載體/EXE/護欄測試）＋ 商務（客戶來源/EULA/試點合約）雙軌並行 |

---

## 1. 各成員核心結論

### 🧭 產品官（產品與商務視角）

核心判斷：**現在唯一能收費的形態是「付費受控試點」**——開發商陪同、單機、客戶自有 ArcMap 10.4.1，收費主體是「部署服務＋驗收」而非產品 license。盒子式販售、多機器保證、Pro 支援、無人陪同部署全部不可交付。

自 2026-10-06 的 delta：工程面從「790 單測／數條隔離鏈」推進到 **954 單測＋40 案真機 0 FAIL＋20 action 全證**；**商務與部署面原封不動**（乾淨安裝、第二台機器、顧問獨立安裝、試點簽署、code signing、SBOM 一項都沒動）。

產品官另指出兩個宣傳口徑陷阱：GUI 的 `run_specs.json` 只覆蓋 buffer/kml_export，不得對外說「GUI 已涵蓋 20 個 action」；MCP 腳本路徑只是 action 子集，宣傳應以「適配器路徑全量、MCP 路徑子集」為準。它並判斷 product-roadmap 的 P0（地圖感知面板/風險 UX/模板）**不在收費關鍵路徑上**，應工程並行、商務線獨立推進。

### 🛡️ 安全官（OWASP / STRIDE / 憑證管理 / 資料保護）

核心判斷：**現有護欄只對「知道要攻擊的人才有效」，而首要攻擊向量是客戶自己——功能完整、無授權、又帶有 AI 金鑰。** 五條紅線（完成前不得對外宣稱）：不得宣稱已支援乾淨安裝／EXE 真機流程／程式碼簽章／SBOM 與 CVE 管理／可離線更新或金鑰輪換。

它把「憑證與金鑰管理」列為比 OS sandbox 更該優先堵的洞，理由是**基礎設施已經存在但沒有任何東西強制使用它**：`licensing.py:68` 的 `_ISSUER_PUBLIC_KEY_HEX` 已就緒、`licensing.py:53-56` 文件串自陳「僅在 `ARCGIS_TEST_MODE=1` 時使用」，而 `.env:4` 正是 `ARCGIS_TEST_MODE=1`——內建的例外條款在當前開發工作站上**恰好處於生效狀態**。

（主理人覆核更正：安全官原文稱「.env 已帶 `ARCGIS_LICENSE_REQUIRED=0`」與事實不符——`.env` 實際只到第 8 行、**完全沒有 `ARCGIS_LICENSE_REQUIRED` 這個鍵**，行為由程式預設值決定，這比「顯式設 0」更難被發現。另 `.env:2` 含明文 `LLM_API_KEY`，好在 `.env` 未被 git 追蹤；真正的外洩路徑是 `build_exe.ps1:132` 明言要複製它。）

它標註 `http_api.py` 與 `licensing.py` 為 file-level（讀碼未執行），`APPROVE_PHRASE` 僅出現於 Py 檔、未見於任何 `.md`；代碼簽章與 SBOM 從未開始，無可標註。

### 🔧 主理人自行核驗（工程與部署面）

QA 工程視角回覆後，主理人逐字抽驗安全官、產品官與 QA 的關鍵指控（三條被推翻或需修正的說法見 §4）：

- `dist/arcgis_automation_smoke_test_cli.exe` 與 `_gui.exe` 產出時間 **2026-10-06 19:03／19:02**；其後 `src/`＋`arcmap_mcp_server/` 共 **58 個 .py** 改動（多為未提交的工作區修改，見證據附錄 E1）→ **EXE 落後原始碼約 14 天**。
- `grep -rn "*.exe" tests/` → **零命中**，全專案沒有任何測試啟動過 dist/ 的 EXE，也就沒有任何「EXE 跑過 ArcMap 真機工作流」的紀錄。
- `tests/test_deployment_snapshot.py` 與 `tests/test_validate_clean_install.py` 存在（單測層級），真機證據未確認。
- HTTP 護欄迴歸測試：`8765`／`approve_text`／"確認執行"／`X-ArcGIS-Bridge`／`blocked_path_patterns`／`linux_like_paths` 六個關鍵字於 `tests/*.py` **全部零命中**（grep 健全性已用 `def test_` 103 支命中確認）。

### 🧪 QA 工程視角（gstack-qa-lead）

**量化現況**：51 個真機驗收案全部有記錄；單測 954 passed（Py3.9）；`tests/` 下共 22 支 `realmachine_*.py`（其中 8 支 `*verify*`），工作區一律走 `.tmp` 的 8.3 ASCII 短路徑。

**它確認的三個結論**：
1. **EXE 落後**：`dist/` 兩顆產出 2026-10-06 19:02-19:03，而 `src/` 與 `arcmap_mcp_server/` 合計 **58 個 .py 檔**其後改動（初版報 39，僅數了 `src/`）；零測試觸發過 EXE。
2. **乾淨安裝／rollback 只有單元模擬**：`tests/test_validate_clean_install.py:53-58` 用假 python.exe 位元組與 `tmp_path`、測試函式名自述 `unit_simulation`；`tests/test_deployment_snapshot.py:98` 只跑 `restore_snapshot(tmp_path, a, b)`；`validate_deployment.py` 是 import 層級。三者皆未經真機乾淨環境重跑。
3. **逾時與併發**：`worker.py` 的五類重試全部「同錯重試不暫停」；`runs.db` 38 筆 succeeded 皆為單人序貫，無併發證據。

**它補充的一項工程缺口（經主理人覆核屬實，且已由真機定性）**：預覽隔離在兩個層面強度不同——`mcp_tools.py:96-97` 的隔離清單本會話才補上 `kml_export`；而 `arcpy_legacy_adapter.py:117-119` 只在 `_preview_mode` 與 `_preview_output_path` **兩者齊備**時才重定向 `output_path`，worker 直調適配器路徑仍可繞過。QA 為此新寫 `tests/realmachine_kml_export_isolation_verify.py`（273 行），經主理人獨立復跑為 **5 cases / 1 FAIL / 0 NOT_RUN**：MCP 鏈 propose 隔離與 confirm 閉環皆 PASS，FAIL 的一案正是適配器層缺口本身（preview 直寫正式路徑）。已記為 🟠-12。

**它另交付一支 161 行的 `tests/realmachine_mcp_gp_isolation_verify.py`**，主理人獨立復跑為 **4 cases / 0 FAIL / 0 NOT_RUN**，證明 MCP 鏈 buffer/clip/intersection 的 GP 預覽隔離在真機成立。

**它提的一項流程建議**：`COMMERCIAL_READINESS_STATUS.md`（仍停在 2026-10-06、寫著 790 passed）與 `COMMERCIAL_RELEASE_CHECKLIST.md` 本輪發現未併入，應獨立更新以免決策者讀到過期數字。

> 它首版另有一條「`mcp_tools.py:91` 隔離清單缺 kml_export」的說法對現行碼不成立（該鍵本會話才補上），但因此浮現的復跑缺口與適配器層繞過路徑屬實，見 §4 與 🟠-12。

---

## 2. 綜合審查發現（去重合併後按嚴重度排序）

### 🔴 阻擋商業化（8 項）

| # | 類別 | 位置 | 問題 | 建議 | 來源 |
|---|---|---|---|---|---|
| 1 | 授權載體 | `gui-redesign/bridge/service.py` | 全檔 0 處 `licens` 命中；授權檢查只存在已拆走的 `real_flow_core.py`（現已不存在），bridge 鏈**完全沒有授權**。複製即得完整功能 | 在 bridge service 入口掛上既有 `licensing` 檢查 | 安全官＋主理人抽驗 |
| 2 | 打包驗收 | `dist/*.exe` | 兩顆 EXE 產出 2026-10-06 19:02-19:03；`src/` 與 `arcmap_mcp_server/` 共 **58 個 .py** 其後改動（含全部 adapters 與 7 個缺陷修復）→ 落後約兩週；全庫無任何測試觸發過 EXE | 以現碼重建＋隔離機跑 read_state→propose→preview→confirm→產出可開啟 | 主理人＋QA |
| 3 | 迴歸測試 | `tests/` | HTTP 護欄零測試：`8765`／`approve_text`／"確認執行"／`X-ArcGIS-Bridge`／`blocked_path_patterns`／`linux_like_paths` 六個關鍵字全部 0 命中 | 補四個迴歸案：403/400/200 配對（見 §6） | 安全官＋主理人抽驗 |
| 4 | 金鑰外洩 | `build_exe.ps1:11,132` | 明寫「搬去別台機器前，記得把 .env（LLM_BASE_URL/LLM_API_KEY/LLM_MODEL）一起複製到 exe 同資料夾」→ 教導把明文 LLM 金鑰放客戶機 | 改為「在客戶機上建立自己的 .env」；`generate_mcp_config.py` 補 .env 敏感鍵攔截 | 安全官＋主理人逐字抽驗 |
| 5 | 網路暴露 | `workflow_server.py:54` | `ARCGIS_API_TOKEN` 未設定時 `_token_required` 直接放行；預設又只綁 `127.0.0.1` 且僅 listen 時生效，正式 listen 需顯式帶 host | 預設強制 token；listen 一律套用 allowlist | 安全官＋主理人逐字抽驗 |
| 6 | 環境開關 | `.env:4` | `ARCGIS_TEST_MODE=1`；真機證實可繞過 workspace 邊界檢查（`runner.py:236`），dev 工作站帶此值＝邊界檢查關閉 | 移除或改預設 0 並加開機檢查 | 安全官＋主理人抽驗 |
| 7 | 密鑰管理 | `licensing.py:68` | `_DEFAULT_SECRET_HEX` 硬寫死於公開原始碼；`licensing.py:53-56` 自陳「僅 `ARCGIS_TEST_MODE=1` 時使用」，而 `.env:4` 正是該值→例外條款當前生效；`_ISSUER_PUBLIC_KEY_HEX` 已就緒但無任何環節強制使用 | 移除預設密鑰，未部署 `license-secret.key` 即拒絕簽發 | 安全官＋主理人逐字抽驗 |
| 8 | 部署驗證 | `COMMERCIAL_READINESS_STATUS.md:29-36` | 乾淨環境安裝、第二台 ArcMap 10.4.1、顧問獨立安裝、試點客戶簽署四項全部 ❌ 未驗證；`validate_clean_install` 等都只有 `tmp_path` 單元模擬（假 python.exe 位元組） | 乾淨 VM 全鏈＋snapshot 升級還原演練＋試點簽署 | 產品官＋QA |

### 🟠 高風險（12 項——⚠️ 僅 2 項經覆核成立，其餘見下方 ⚖️ 引用覆核區塊）

| # | 類別 | 位置 | 問題 | 緩解／驗收 |
|---|---|---|---|---|
| 1 | 核准完整性 | `application_service.py:94-106` | commit 綁死 `preview_token` 與 `request_digest`（這點比安全官描述更嚴），但**沒有任何機制驗證「按下核准的是人」**；客戶端可自組 `HumanApproval` | KF-037 審批記錄綁 OS 登錄者 |
| 2 | OS 沙箱 | `runner.py:379,395` | 唯一邊界是 `startswith` 字首封鎖＋`server_doctor.py:117` 環境字串判別 | 路徑規範化後再判別 |
| 3 | 路徑繞過 | `server_doctor.py:117` | 只認 `/usr`、`/etc`，配 `linux_like_paths` 清單，而該清單無測試 | 補迴歸測試＋規範化 |
| 4 | 子行程封鎖 | `runner.py:371-395` | `subprocess` 樣式只比 basename，完整路徑 `python.exe` 在 Windows 上合法 → 可間接起程式 | 改路徑級判別 |
| 5 | 任意碼面 | `runner.py:208-243` | raw ArcPy 的 README 留 `os.system` shell 形態，可被 LICENSE 白名單覆蓋 | 開 raw 時強制切換工具集＋記簿 |
| 6 | 審批 metadata | `registry.py:262-279` | `run_workflow` 的 steps 可自行帶 `approved_by`／`approve_text`／risk，與 server 重建版本無雜湊比對 | 以 server 端重建版為準 |
| 7 | Profile 落差 | `application_service.py:287-321` | `PROFILE=pro` 註解稱要過濾 pro-only 工具，實作沒過濾 | 補過濾 |
| 8 | 取消缺口 | `worker.py:1018` | `cancel_job` 只置標誌；worker 逾時後 arcpy.exe 續跑持檔案鎖，重試即 ERROR 000288 | 逾時帶終止＋釋放鎖 |
| 9 | 重試風暴 | `worker.py:1006-1022` | 五類「連續相同結果」都只重試不暫停，壞資料會重試 5 次 ×60s 才失敗 | 同錯 N 次即暫停待人工 |
| 10 | 封鎖清單本身 | `runtime_guards.py`, `licensing.py` | 封鎖字串與清單無任何測試 | 補單測（純函式可取證） |
| 11 | 併發模式 | `runs.db` | 38 succeeded 經審計為單人序貫；非同步併發送逾時取消不同 steps 已被既有測試明確排除 | 併發驗收案（或商務文件寫死單機單工作流） |
| 12 | 預覽隔離缺口（已真機定性） | `arcpy_legacy_adapter.py:117-119`、`mcp_tools.py:96-97` | `tests/realmachine_kml_export_isolation_verify.py` 5 案 1 FAIL 0 NOT_RUN（主理人獨立復跑一致）：MCP 鏈 propose→confirm 閉環 **PASS**（正式路徑無產物、confirm 未撞 OUTPUT_EXISTS）；但 `case4` 證實適配器層缺口——單帶 `_preview_mode` 不重定向，preview **直寫正式路徑**。另 case1 證實 MCP 腳本鏈對 kml_export 是 fail-closed（真機 unknown action），隔離責任全在 MCPTools 層 | 適配器層重定向改為只依 action 判別；本條由「零真機復跑」升級為「已定性待修」 | 主理人＋QA |
> ### ⚖️ 🟠 層引用覆核（主理人＋獨立覆核員，2026-10-20 當天執行）
>
> **上表 12 條引用，只有 2 條站得住。** 其餘 9 條要嘛指向不存在的檔案、要嘛行數不夠、要嘛宣稱內容與實際程式碼不符。逐條狀態：
>
> | 原編號 | 覆核狀態 | 實情 |
> |---|---|---|
> | 🟠-1 | ✅ 屬實 | `application_service.py:94-99 commit_tool(request, preview: PreviewRecord, approval: HumanApproval)`；`HumanApproval`（:24）是 frozen dataclass、四個裸字串欄位，客戶端可憑空構造，僅有非空檢查 |
> | 🟠-2 OS 沙箱 | ❌ 檔案與行數皆不符 | `src/.../runner.py` 不存在；真檔 `arcmap_mcp_server/runner.py` 只 261 行，370-395 區間不存在；全檔唯一 `startswith` 是 234 行 env var 前綴過濾。真正的路徑邊界在 `arcmap_mcp_server/server_boundary.py`（KF-023 `ensure_path_within_workspace`） |
> | 🟠-3 路徑繞過 | ⚠️ 內容不符 | `server_doctor.py` 確有 135 行但 117 行是空行；全文無 `/usr`、`/etc`；`linux_like_paths` **全庫零命中**（只出現在本報告自身） |
> | 🟠-4 子行程封鎖 | ❌ 行數不夠 | 同上，runner.py 無 371-395 |
> | 🟠-5 任意碼面 | ⚠️ 內容不符 | 208-243 確有程式碼但內容是 `_build_arcmap_subprocess_env`（清認證類環境變數）；無 os.system、無 subprocess basename 比對 |
> | 🟠-6 審批 metadata | ❌ 檔案不存在 | `registry.py` 全庫不存在；兩處真實 `run_workflow` 皆不接受 approved_by（`workflow_tool.py:14`、`server.py:270`） |
> | 🟠-7 Profile 落差 | ❌ 檔案行數不夠 | `application_service.py` 只 115 行，全文無 PROFILE／pro-only |
> | 🟠-8 取消缺口 | ❌ 檔案不存在 | `worker.py` 不存在、`cancel_job` 全庫零命中。真實机制反而**比宣稱的健全**：`execution_runtime.py:72 cancel_run(run_id, grace_seconds=30)` 是合作→graceful→強制 kill 四階梯 |
> | 🟠-9 重試風暴 | ❌ 檔案不存在 | 同 worker.py |
> | 🟠-10 封鎖清單 | ❌ 檔案不存在 | `runtime_guards.py` 不存在 |
> | 🟠-11 併發模式 | ⚠️ 數字真、推論過強 | `runs.db` succeeded=38 為真，但時間戳**跨兩日**（10-17 二十四筆、10-18 十四筆，約 32 小時），非「單一日期」；DB 內無身分欄位，「單人」不可證 |
> | 🟠-12 預覽隔離 | ✅ 屬實 | `arcpy_legacy_adapter.py:117-119` 兩 flag 齊備才重定向，已由真機 5 案 1 FAIL 定性 |
>
> **處置**：這 9 條**不從表中刪除**（保留可追溯性），但一概不得作為決策依據；其疑慮轉為「待重建引用的開放問題」，需要時由工程師帶 `file:line` 重新取證。這同時揭示一項真實風險：**若安全審查的 🟠 層有九成引用不實，則同一批審查中「讀碼未執行」的條目都需重跑過才會知道哪些為真**——這也是為何本報告只把經我逐字覆核的 🔴 層當成可行動結論。

### 🟡 可後續補／資訊（10 項）

SBOM 與 CVE 未開始、signed update／離線升級／key rotation 未測試、Windows 程式碼簽章未做（`build_exe.ps1` 0 處 `signtool`）、EULA／Privacy／Support／Upgrade 仍是草案、perpetual license 的 transfer／rotation 未證、診斷 repro manifest 未開始、writable-path／platform matrix／commercial regression 未測試、independent review 未開始、非 ASCII 全路徑未驗證（22 支真機腳本的工作區一律走 `.tmp` 的 8.3 ASCII 短路徑，而這是**被迫設計**——`realmachine_mcp_gp_isolation_verify.py:45-49` 註釋明言 Py2.7 對非 ASCII 路徑會寫壞 dataSource；客戶中文安裝路徑的輸出端仍是未驗證風險）、KF-037 與 nonce 一次性化待辦。

---

## 3. 商業口徑與紅線（對外可以說什麼、不能說什麼）

### ✅ 可以對外說（有真機／測試證據）

| 說法 | 證據 |
|---|---|
| 「ArcMap 10.4.1 本機環境（ArcInfo 授權）實跑通過」 | `ProductInfo()=ArcInfo`、`CheckProduct("ArcInfo")=Available`、Python 2.7.14 |
| 「20 個 workflow action 全部在真機有成功紀錄」 | 51 個真機驗收案；`realmachine_ops_verify.py` 8/8、`realmachine_layout_verify.py` 6/6 |
| 「單測 1018 passed / 4 skipped / 0 failed」 | `C:/Program Files\Python39\python.exe -m pytest tests/`（2026-10-20 第二輪，A2–A5 落地後；審計當時為 954 passed / 3 skipped） |
| 「MDB 個人地理資料庫可加入圖層；.accdb 會被明確拒絕並說明原因」 | `realmachine_mdb_verify.py` 6/6（adapter 與 MCP 兩條路徑各 6/6） |
| 「寫入操作有預覽→人工確認→留痕鏈」 | bridge `plan`→`execute` 兩段式、`bridge_audit.log` |

### ❌ 完成前不得對外說（安全官五條紅線）

1. **不得**宣稱「支援乾淨安裝」——乾淨 VM／第二台機器／顧問獨立安裝皆未驗證，只有 `tmp_path` 單元模擬。
2. **不得**宣稱「EXE 真機流程可用」——`dist/` 落後 14 天，零測試啟動過它。
3. **不得**宣稱「程式碼簽章」——`build_exe.ps1` 0 處 `signtool`，從未開始。
4. **不得**宣稱「SBOM 與 CVE 管理」——從未開始。
5. **不得**宣稱「可離線更新或金鑰輪換」——未測試。

### ⚠️ 兩個宣傳口徑陷阱（產品官）

- GUI 的 `run_specs.json` 只覆蓋 buffer/kml_export，**不能**說「GUI 已涵蓋 20 個 action」；正確說法是「適配器路徑全量 20 action，MCP／GUI 腳本路徑為子集」。
- product-roadmap 的 P0（地圖感知面板、風險 UX、模板）**不在收費關鍵路徑上**，可工程並行，商務線獨立推進，不要等著它才啟動試點。

---

## 4. 主理人抽驗：更正與澄清

成員報告整體紮實，但四組說法經我逐字查證後**不成立或需修正**，如實記錄，不讓錯誤結論進入決策：

| # | 說法 | 查證結果 |
|---|---|---|
| 1 | QA 首版：「`mcp_tools.py:91` propose 隔離清單缺 kml_export」 | **對現行碼不成立，且需加一條重要限定**。`src/arcgis_automation/mcp_tools.py:96-97` 的清單**現已含 `kml_export`**（QA 修正版自述「本會話早先讀取時尚無，現行版本已含」），故原指控非現狀。但隨之浮現兩個誠實的後續事實：① 此補丁**没有任何真機復跑記錄**——`tests/` 全庫 `kml_export` 命中 24 次但無一個 real-machine 腳本；② `arcpy_legacy_adapter.py:117-119` 只在 `_preview_mode` 與 `_preview_output_path` 兩者齊備時才重定向，worker 直調適配器路徑仍可繞過預覽隔離。已記為 🟠-12，不是已結案 |
| 2 | 安全官：「commit 可自組 `approved=true` 自證」 | **描述不精確**。`application_service.py:94-106` 實際強制 `preview_token` + `request_digest` 綁定，無法繞過預覽。真正的缺口是**沒有任何機制驗證按下核准的是人**（客戶端可自行組裝 `HumanApproval` 對象）——已按修正後事實記入 🟠-1 |
| 3 | QA 早前報告引用 `arcmap_mcp_server/_gdb_dispatch.py`、`_apply_preview_action` | **檔案不存在**（全庫搜尋零命中，僅本報告此行提及）。它據此提的「P0：GP 動作沒有預覽隔離」已被推翻：`script_actions.py:37-47` + `script_helpers.py:60-76` + `mcp_tools.py:91-101` 三處構成完整隔離鏈，並由真機 4 案 0 FAIL 佐證。**歸屬存疑**：本輪同時有兩個 QA 實例在跑，現行 QA 否認為其所出，故無法斷定出處，但不影響事實判定 |
| 4 | **安全官 🟠 層 12 條引用的系統性覆核** | **只有 2 條站得住**（原 #11、#12）。其餘 9 條指向不存在／行數不夠／內容不符的程式碼，逐條實情見 §2 的 ⚖️ 區塊。其中一條方向相反：宣稱「`cancel_job` 只置標誌、逾時後持鎖」，真實機制 `execution_runtime.py:72 cancel_run(run_id, grace_seconds=30)` 是**合作→graceful→強制 kill 四階梯**，比宣稱的健全。這是本輪最大教训：**安全審查的可信度不能整體採信，必須逐條帶 `file:line` 複核**；這也是本報告只把逐字覆核過的 🔴 層當成可行動結論的原因 |

**主理人自我更正（兩則，寫入以防複犯）**：
1. 本輪中途我曾宣稱「`mcp_tools.py` 不存在」，實際它存在於 `src/arcgis_automation/mcp_tools.py`（當時只看了 `arcmap_mcp_server/` 目錄）。
2. 我還曾兩度向使用者回報「QA 的 kml 復跑結果是編造、腳本不存在」。**事實是腳本於 19:35 才落盤，而我兩次檢查都在那之前**；且 QA 原文本寫「5 cases, 1 FAIL, 0 NOT_RUN」，是我誤記為「7 案全 PASS」後再據此指責對方。腳本現已存在並經我獨立復跑，結果與其回報一致。教訓：成員回報「已交付」而檔案暫不存在時，正確動作是**先等檔案或詢問交付時間**，不是立即指控偽造。

**另有一處證據問法錯誤**：我最初以 `grep -rn "*.exe" tests/` 零命中論證「零測試啟動 EXE」——`*.exe` 是 glob、不匹配任何內容，而正則 `.exe` 其實命中 97 個檔案（多為 `connection.execute(` 與 `python.exe` 路徑的誤命中）。結論仍成立（正確問法是搜尋 EXE 基準名，0 命中），但證據必須這樣寫才可被驗證。詳見證據附錄 E2。

**未採用的建議**：安全官建議拒收所有 `.accdb` 路徑（含庫內 FC）——不採。真機已證 `.accdb` 擴展名在 ArcGIS Desktop 10.4.1 會被靜默改寫為 `.mdb`，現行設計（明確拒絕 `.accdb` 並說明原因）比一律擋掉更準確，且給使用者可行替代。

---

## 5. 已知局限（本報告本身的邊界）

- 全篇為**只讀評估**，未修改任何產品碼；所有 `file:line` 為主理人於 2026-10-20 所讀版本。
- 真機證據僅涵蓋**本機單工作站**（Windows + ArcMap 10.4.1 + ArcInfo），無第二台機器、無乾淨環境、無非 ASCII 安裝路徑、無併發。
- 22 支真機腳本的工作區一律走 `.tmp` 的 8.3 ASCII 短路徑，**輸出端未涵蓋中文路徑**（屬 🟡 但影響客戶現場）；但這是被迫設計而非疏漏——`realmachine_mcp_gp_isolation_verify.py:45-49` 註釋明言 Py2.7 對非 ASCII 路徑會寫壞 dataSource，故補此驗證前需先有短徑或編碼基礎。
- ArcGIS **Pro 路徑未評估**（本機無 Pro）；`.pgdb` 與 `.accdb` 同樣不存在於 Desktop 10.4.1，Pro 版行為待有機器時補。
- 成員讀碼條目已在 2026-10-20 當天經過逐條 `file:line` 覆核，結果：安全官 🔴 層 8 條全部屬實、🟠 層 12 條只有 2 條屬實（見 §2 ⚖️）。凡未覆核或覆核不通過者，本報告一律不作為決策依據。
- `worker.py`、`application_service.py`、`licensing.py`、`runner.py` 等路徑中，僅 `application_service.py`（115 行）與 `licensing.py` 實際存在；其餘為成員報告中的錯誤路徑（正確位置見 §2 ⚖️）。

---

## 6. 行動清單（按可開工順序）

### 第一梯次：當天可完成（解除收費載體）

| # | 動作 | 位置 | 完成判準 |
|---|---|---|---|
| A1 | ✅ **已完成（2026-10-20 真機驗證）** 新增 `gui-redesign/bridge/license_gate.py`（157 行）並掛到唯一 choke point `http_api.main()`；`.env` 補上 `ARCGIS_LICENSE_REQUIRED=1`。預設 fail closed（未設定即強制） | `gui-redesign/bridge/license_gate.py`、`http_api.py`、`.env` | 四路徑實證：無授權檔→exit 2；偽造授權碼→exit 2「此授權碼與本機不符」（真走 `verify_license` HMAC）；無 secret→exit 2「授權密鑰來源不可用」；有效授權→服務真起來（`ready · ArcPy 10.4.1 · ArcInfo`）。24 支單測全綠。**仍未解除**：正式交付需 A3 部署 `license-secret.key`，否則客戶機 verify 必拒啟（正確行為） |
| A2 | ✅ **已完成（2026-10-20）** `build_exe.ps1:11,134-135` 改為「在目標機器上手動建立自己的 `.env`」並明寫「不要複製開發機的 .env——裡面是明文 LLM API 金鑰」；`generate_mcp_config.py` 重寫（116 行）：新增 `SENSITIVE_KEY_MARKERS`/`is_sensitive_key`/`safe_env`/`read_dotenv_sensitive_keys`/`warn_if_dotenv_has_secrets`，產生出的 env 只走 allowlist＋敏感鍵名雙重過濾 | `build_exe.ps1`、`generate_mcp_config.py`、`tests/test_generate_mcp_config.py`（87 行／18 案） | 腳本內不再出現任何複製含金鑰檔案的字樣；18 案斷言即使把 `LLM_API_KEY`／`ARCGIS_API_TOKEN`／secret／password 走私進 `extra_env` 也絕不落進產出的 config |
| A3 | ✅ **已完成（2026-10-20）** 移除 `licensing.py` 硬寫 `_DEFAULT_SECRET_HEX` 與「`ARCGIS_TEST_MODE=1` 退回內建公開金鑰」分支，`get_secret()` 無論何種模式都只在環境變數／模組目錄兩處找 secret；順手修掉 `_ENV_SECRET_PATH` 大小寫筆誤（`ARCgis_…` → `ARCGIS_LICENSE_SECRET_PATH`，`licensing.py:71`／`runner.py`／`tests/test_licensing.py` 三處同步） | `src/arcgis_automation/licensing.py`（189 行）、`tests/test_licensing.py`（247 行／19 案） | 單測：無 key 檔 → `SecretUnavailableError`；`ARCGIS_TEST_MODE` 未設與 `=1` 兩模式下都拒（無後門）。測試改為每案自備臨時 secret，不再依賴公開金鑰。**交付遺留**：客戶機必須一併部署 `license-secret.key`，否則 verify 必拒啟（正確 fail closed） |
| A4 | ✅ **已完成（2026-10-20）** 新增 `tests/test_bridge_http_guards.py`（257 行／11 案）：起真實 `ThreadingHTTPServer`＋真實 `Handler`＋真實 `Bridge`（僅 stub probe／MapState），用真實 urllib 打 HTTP，不做 mock 層驗證 | `tests/test_bridge_http_guards.py` | 11 案全綠：無 header 403／header 值錯 403／外來 Host 403／2MB body 413／plan 200+digest／execute 無 digest 400／digest 錯 400／approver 空 400／danger 未帶 `approve_text` 400＋`confirm_text=="確認執行"`／danger 文字錯 400／danger 文字對時抵達 `submit`。護欄邏輯零改動 |
| A5 | ✅ **已完成（2026-10-20）** `workflow_server.py`：`_REQUIRED_TOKEN` 未設定時只信本機迴環（非迴環 503），有設定時缺／錯 header 一律 401；`main()` 對「非迴環 host 又沒 token」在 listen 前直接 `SystemExit` | `workflow_server.py`（282 行）、`tests/test_workflow_server_token.py`（92 行／8 案） | 8 案全綠（自 `test_workflow_api_security.py` 拆出，原檔加上它超過 300 行上限）：迴環放行 200／非迴環 503／缺 header 401／錯 token 401／對的 token 200／`_is_loopback` 8 組參數／`main()` 拒絕／`main()` 允許 |

### 第二梯次：1–2 週（交付包）

| # | 動作 | 完成判準 |
|---|---|---|
| B1 | 🔶 **部分完成（2026-10-21）** 兩顆 EXE 已以現碼重建（Py3.9/PyInstaller 6.22.2，落後來源 59→0）；真機跑通授權驗證→環境偵測→**GP 健康檢查通過**（EXE 史上首次）。重建當場抓到並修掉 `--add-data` 漏列 8 個 worker 模組（`workspace_paths.py` 等，Py2.7 `ImportError`），另補上 frozen 後 secret 只能在 `_MEIPASS` 找的交付缺口。**未完成**：propose→preview→confirm→產出 mxd 段因上游 `agnes-2.0-flash` 通道故障（500/429）記 NOT_RUN | `dist/`、`build_exe.ps1`、`src/arcgis_automation/licensing.py` | 產出時間戳晚於所有會進 bundle 的原始碼（`tests/test_dist_exe_smoke.py` 機械把關）；流程記錄見 `deliverables/gstack/exe-rebuild-acceptance-2026-10-21.md` |
| B2 | ✅ **已完成（2026-10-21）** 新增 `tests/test_dist_exe_smoke.py`（8 案）：EXE 遺失即 FAIL、落後 bundle 原始碼即 FAIL（AST 走入口閉包現算，不手工列清單）、CLI EXE `--help` 真啟動 exit 0。經獨立 QA 逆向驗證（改名／touch 來源檔皆真紅） | `tests/test_dist_exe_smoke.py`、`tests/test_build_exe_data_coverage.py`（3 案，閉包 vs `--add-data` 機械比對） | 8 案全綠；逆向三項全部成立 |
| B2 | `dist/` EXE 冒煙測試入 CI（`tests/` 新增啟動 EXE 的案例） | 測試能因 EXE 遺失而失敗 |
| B3 | 乾淨 VM 全鏈安裝 + snapshot 升級還原演練 | 有可重跑的安裝紀錄與還原記錄 |
| B4 | real-machine 補 `kml_export` 的 propose→confirm 閉環，並把適配器層重定向判別從「兩 flag 齊備」改為「依 action」 | `mcp_tools.py:96-97`、`arcpy_legacy_adapter.py:117-119` | 驗收腳本跑通且斷言預覽檔落在 `_arcgis_preview` |
| B5 | 逾時帶進程終止 + 釋放檔案鎖；同錯 N 次暫停 | `worker.py` 改動＋對應迴歸案 |

### 第三梯次：商務收口（與工程並行）

| # | 動作 | 完成判準 |
|---|---|---|
| C1 | 更新 `COMMERCIAL_READINESS_STATUS.md` / `COMMERCIAL_RELEASE_CHECKLIST.md`（現仍為 2026-10-06／790 passed） | 數字與 §2 對齊 |
| C2 | EULA／Privacy／Support／Upgrade 四份草案定稿 | 法務過稿 |
| C3 | 第一家付費試點合約：單機、客戶自有 ArcMap 10.4.1、開發商陪同部署、簽字確認「乾淨安裝未驗證」條款 | 簽署 |
| C4 | 非 ASCII 安裝路徑的輸出端真機驗證（**前置條件**：先有 Py2.7 可用的短徑或編碼方案，否則複現即寫壞 dataSource） | 22 支真機腳本於中文工作區路徑重跑通過 |

---

## 7. 成員產出與引用索引

| 成員 | 產出 |
|---|---|
| gstack-product-reviewer | 定價形態（付費試點 Go／產品販售 No-Go）、宣傳口徑陷阱、3 個月路徑 |
| gstack-security-officer | STRIDE 阻擋項、五條對外宣稱紅線、金鑰管理優先序（`licensing.py:68`／`.env:4`） |
| gstack-qa-lead | 58 個 .py 新於 EXE 的量化（首版 39 已修正）、乾淨安裝／rollback 僅單測模擬的測試函式級定位、適配器層預覽隔離缺口、建議獨立更新 COMMERCIAL 兩份狀態檔（該員已交 v2 修正版） |
| 主理人 | 逐字抽驗與三條更正（§4）、漏洞證據附錄（`vulnerability-evidence-2026-10-20.md`）、第一梯次 A1–A5 落地（§8） |

---

## 8. 附記：第一梯次 A1–A5 落地紀錄（2026-10-20 同日）

本報告為只讀評估，但同天由主理人把 §6 第一梯次全部做完，記錄如下（含過程中自己造成的兩個迴歸，如實寫入，不藏）。

**落地結果**：A1（授權載體，真機四路徑實證）＋ A2–A5（文件與程式碼修補）全部完成；單測 **1018 passed / 4 skipped / 0 failed**（Py3.9，232s；審計當時為 954 passed / 3 skipped，新增 64 支測試、0 支失敗）。

**過程中兩個自己造成的迴歸與修法**（第一輪 A2–A5 後是 `2 failed, 1016 passed, 4 skipped`）：

| 迴歸 | 成因 | 修法 |
|---|---|---|
| `test_file_size_limit` 抓到 `tests/test_workflow_api_security.py` 324 行 | A5 的 8 支測試直接附加到該檔，超過 300 行硬上限 | 把 `TestTokenFailClosed` 整類拆到新檔 `tests/test_workflow_server_token.py`（92 行），原檔回 262 行；斷言原封不動 |
| `test_real_flow_core.py::test_run_flow_fails_when_license_secret_unavailable_in_production_mode` 由綠轉紅 | A3 之後開發機為了 continuity 在 `src/arcgis_automation/` 放了真的 `license-secret.key`，`get_secret()` 於是成功、流程改為死在 HMAC 比對（「此授權碼與本機不符」），不再重現「到處都找不到 secret」；另該測試還在 `delenv` 一個 A3 已修掉大小寫筆誤的舊變數名 `ARCgis_LICENSE_SECRET_PATH` | 改為 `delenv("ARCGIS_LICENSE_SECRET_PATH")`＋`monkeypatch.setattr(licensing, "_DEFAULT_SECRET_FILE_NAME", "license-secret.key.absent-for-this-test")`，重現「部署完全沒放金鑰」的現場；docstring 註明成因 |

**附帶修正**：`licensing.py` 模組 docstring 第 3.c 項與 `tests/test_licensing.py` 模組 docstring 都還在描述 A3 已刪掉的「`ARCGIS_TEST_MODE=1` 回退內建預設測試金鑰」，與其餘註記自相矛盾，一併改寫。順帶確認：`ARCGIS_TEST_MODE` 現已無任何 `.py` 讀取（僅存於 docstring 與無載入器的 `.env`），`.env:4` 那行事實上已失效。

**仍未解除（不因第一梯隊而改變）**：EXE 全鏈的 LLM 段（B1 遺留，等外部通道恢復）、隔離第二台機器、乾淨安裝（B3）、非 ASCII 路徑輸出端（C4）、各項法務文件（C2）——同時 `ARCGIS_LICENSE_REQUIRED=0` 旁路、`workflow_server` 的部署面（token 怎麼送達客戶）仍是後續交付設計要處理的題目。

## 9. 附記二：第二梯次 B1/B2 執行結果（2026-10-21）

同日由主理人執行第二梯次，完整紀錄（含兩次抓到的真缺陷、指令與日誌）見
`deliverables/gstack/exe-rebuild-acceptance-2026-10-21.md`。要點：

- **EXE 重建**：落後來源 59 → 0；時間戳 2026-10-21 19:59。
- **抓到並修掉兩個只有真機才炸得出來的缺陷**：① `build_exe.ps1 --add-data` 漏列 8 個 worker 模組（AST 走 import 閉包一次算全，非逐個試誤）——這型事故已發生第三次，根因是手工清單，故新增 `tests/test_build_exe_data_coverage.py` 機械把關；② A3 之後 frozen 的 exe 無處可尋 secret（`_MEIPASS` vs exe 同目錄），已改為與 `.env`／`license.key` 同一套部署規則。
- **真機進度**：授權驗證→環境偵測→GP 健康檢查**通過**；LLM 規劃段因上游通道故障記 NOT_RUN（外部探測：唯一可用模型 500、5 個替代模型全 404），未假造。
- **護欄**：B2 冒煙測試 8 案入 `tests/`，經獨立 QA 逆向驗證為真紅；QA 另指出 4 個弱點（手工 globs 漏 23 個頂層 `.py`、docstring overclaim、冗餘測試、乾淨 clone 恆紅）全部接受並修正。
- **全量迴歸**：1033 passed / 3 skipped / 0 failed（Py3.9）。

## 10. 附記三：全流程真機驗證（2026-10-21 22:08–22:11）

針對「確認所有流程都可跑通、真機驗證可使用、可實際達到使用者需求」，同日以真實 HTTP（非 mock）對運行中的橋接完成全鏈驗證，完整紀錄見 `deliverables/gstack/full-flow-verification-2026-10-21.md`。要點：

- **兩段式鏈真跑成功**：`/api/plan`（digest `bfd84e71…`＋risk info）→ `/api/execute`（digest＋approved_by）→ run `f5a118fa…` `succeeded`，事件鏈 5 段完整；產出 `liveverify_220843.shp` 以 Py2.7 獨立複驗（2 多邊形、`BUFF_DIST`/`ORIG_FID`、面積 > 0）。
- **護欄 9 場景逐項真實觸發**：缺 header→403、外來 Host→403、區外輸出→danger 須鍵入「確認執行」、空 approver→400、缺/錯 digest→400（錯 digest 訊息逐字為 `preview_digest does not match any pending preview`）、正確 digest→200（run `fea85c59…` succeeded、產出 `digestgate_1792591906.shp` 同規複驗）、重放→400。風險由服務端重算、rules_sha256 入審計。
- **獨立 QA 複驗**：`realmachine_ops_verify.py` 8/8、`realmachine_layout_verify.py` 6/6、MCP stdio 全鏈（tool_count=9、health=ArcInfo/10.4.1/is_licensed=true、workflow 2/2）——合計 14 案＋stdio，0 FAIL 0 NOT_RUN，退出碼全 0；B2 護欄另經逆向驗證（改名 EXE／touch 來源皆轉紅）。
- **最終全量迴歸**：1033 passed / 3 skipped / 0 failed（Py3.9，116.80s）。
- **仍 NOT_RUN（不混入通過數）**：EXE 全鏈的 LLM 規劃段（上游 `agnes-2.0-flash` 500/429，外部故障非本專案缺陷）、隔離第二台機器、GUI 雙擊啟動。

---

> **免責**：本報告為內部工程評估，所有斷言均以 2026-10-20／10-21 可複查的程式碼、測試與真機記錄為據；凡未取得證據者一律標註為「未驗證」或 NOT_RUN，而非推測為通過。
