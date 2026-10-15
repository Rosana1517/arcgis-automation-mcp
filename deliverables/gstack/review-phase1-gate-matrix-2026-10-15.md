# 代碼審查 + 安全審計：Phase 1 Gate 矩陣收口輪

**日期**：2026-10-15
**場景**：代碼審查 + 安全審計（使用者要求「繼續執行至任務完成，先檢查先前動作是否有 bug、漏洞」）
**參與成員**：gstack-investigator（調查員，bug/品質；前兩次被框架 500 中斷，第三次窄範圍完成）+ gstack-security-officer（安全官，OWASP+STRIDE）+ 主理人沽思航（Gu）自查
**審查範圍**：`tests/realmachine_phase1_gate_matrix.py`（新）、`tests/realmachine_stdio_acceptance.py`（改）、`tests/realmachine_csv_chinese_acceptance.py`（改）、`tests/realmachine_common_env.py`（新）、`PHASE1_VALIDATION_REPORT.md`（重寫）及賬本文件

---

## 📌 TL;DR（執行摘要）

- 整體結論：🟡 有條件通過——主理人自查抓到 1 處**假證據 bug（嚴重，已修）**；安全官 0 高危 / 2 中危（1 項入賬 KF-023，1 項已修）；調查員 0 必須修 / 4 建議修（全部採納）
- 阻塞項數量：0（提交層面）；產品層面阻塞：KF-023（MCP 鏈邊界）與 Gate 剩餘 4 項
- 下一步：矩陣 run5 已 17/17 PASS；提交本輪全部改動（正常閘門）；KF-023 列後續功能工作

---

## 🎯 核心結論卡片

| 項目 | 內容 |
|---|---|
| Go / No-Go | 🟡 條件 Go（測試設施與文檔可提交；MCP 鏈邊界屬既有產品缺口，已立 KF-023） |
| 嚴重度分布 | 🔴 1（自查假證據，已修復並複驗）/ 🟠 0 / 🟡 6 / 🟢 5 |
| 關鍵行動項 | 4 條（見行動清單） |
| 建議負責方 | 主理人（本輪已執行）+ 後續 KF-023 實作 |

---

## 1. 各成員核心結論

### 🔧 調查員（bug/品質審查）
- 核心判斷：矩陣腳本整體可提交；無必須修。4 項建議修全部採納：`_run` 統一 sentinel（rc=124/125，逾時/FileNotFound 不再穿透 main 導致報告 JSON 不落盤）、exit 改 fail-closed（全項 PASS 才 0）、fail_hits 掃 stderr、stdio 腳本 `result/proposal/commit` 預置 None。
- 關鍵建議（如實記錄）：矩陣 `[PASS]` 語義是「本機步驟跑通」，`PHASE1_VALIDATION_REPORT.md` 的 22 項表中環境不可得項維持 NOT_TESTED 並附理由——該表符合此語義，無需修。

### 🛡️ 安全官（OWASP+STRIDE 審計）
- 核心判斷：無高危。兩項中危：**M-1** MCP 工具鏈邊界未覆蓋（`read_state/propose_change/confirm_commit` 的 project_path 與 output_path 不受 `ARCGIS_WORKSPACE_ROOT` 約束；`runner.py:299` env 黑名單漏 `ARCGIS_LICENSE_KEY_PATH` 等）→ 立 KF-023（OPEN P2），PHASE1_VALIDATION_REPORT 補「邊界覆蓋範圍聲明」；**M-2** 測試設施把主機 env 全家傳給 ArcMap/MCP 子行程（矩陣傳全量 os.environ、兩支 MCP 腳本只濾 `LLM_` 前綴）→ 新建 `tests/realmachine_common_env.py` 最小放行集（與產品碼 `sanitized_worker_environment()` 同源 + PATH/APPDATA/PYTHONPATH），三支腳本改用並複驗通過。
- 觀察项：帶絕對路徑的設計使 PATH 未繼承風險可接受；臨時檔同機裸權限可接受；矩陣脆弱點時序使 env 洩漏成「順帶」非穩定利用鏈；stdout 含本機路徑僅內部使用。

### 主理人自查（先行）
- 抓到並修掉一處**違反 AGENTS.md 證據鐵律的假證據 bug**：`realmachine_csv_chinese_acceptance.py` 原本無 `main`、恆 exit 0——真機 workflow 實際被邊界拒絕（success=False）也會被矩陣記成 PASS（第二輪矩陣 [PASS] csv_chinese 是假證據）。已修：補 `ARCGIS_WORKSPACE_ROOT`（修後 read/xy 兩步 success=True、rc=0）+ 依 workflow 成敗決定 exit code。此項若未抓住，Gate 矩陣的可信度整體作廢。

---

## 2. 綜合審查發現（按嚴重度排序）

| # | 嚴重度 | 類別 | 位置 | 問題描述 | 建議 | 來源成員 |
|---|--------|------|------|---------|------|---------|
| 1 | 🔴 | 證據誠信 | `tests/realmachine_csv_chinese_acceptance.py` | 無 main 恆 exit 0，workflow 失敗被記 PASS（假證據） | 補 root + exit code 反映成敗（已修，run5 複驗真 PASS） | 主理人自查 |
| 2 | 🟡 | 安全/邊界 | `arcmap_mcp_server` 鏈（runner→legacy_bridge_worker→adapter） | MCP 鏈 project_path/output_path 不受 workspace root 約束；env 黑名單漏授權路徑變數 | KF-023 OPEN P2；MCP 鏈接 `ensure_path_within_workspace` + env 改放行+root 政策 + 補真機拒絕案例 | 安全官 |
| 3 | 🟡 | 安全/env | 矩陣 + stdio/csv 腳本 env | 主機 sensitive env 傳給第三方子行程 | 最小放行集 `realmachine_common_env.py`（已修並複驗） | 安全官 |
| 4 | 🟡 | 穩健性 | 矩陣 `_run` | TimeoutExpired/FileNotFoundError 穿透 main → 報告 JSON 不落盤、退出碼誤導 | sentinel rc=124/125（已修） | 調查員 |
| 5 | 🟡 | 正確性 | 矩陣 `fail_hits` | 裸字串比對誤中 "0 FAIL" 摘要行；未掃 stderr；只查 FAIL 不查 non-PASS | 引號比對 + 掃 stderr + exit fail-closed（已修；run4→run5 抓到兩個回歸並修復） | 調查員 |
| 6 | 🟡 | 作用域 | `realmachine_stdio_acceptance.py` | result/proposal/commit 預置 None，提前拋例時如實記 None 而非 NameError 蓋因 | 已修 | 調查員 |
| 7 | 🟢 | 觀察 | 矩陣最小 env | APPDATA/LOCALAPPDATA 必須放行（user site-packages 解析）——run4 實測教訓 | 已加入允許清單 | 主理人（調查員建議觸發） |

---

## ✅ 行動清單

| # | 行動 | 負責方 | 緊急度 | 期望完成 |
|---|---|---|---|---|
| 1 | 提交本輪全部改動（正常 pre-commit 三閘） | 主理人 | P0 | 2026-10-15（已完成） |
| 2 | KF-023：MCP 鏈三處觸及點接邊界 + env 改放行 + 真機拒絕案例 | 後續功能工作 | P2 | 待排期 |
| 3 | Gate 剩餘 4 項：add_layer/clip/intersection 真機驗收、Pro runtime（KF-003）、長時 GP 取消（KF-016）、Claude review | 後續 | P2 | 待排期 |
| 4 | MCP 四支腳本（xls/xlsx 亦同）補 propose→commit 模式對齊與 main exit code | 後續 QA | P2 | 待排期 |

---

## ⚠️ 待完善 / 已知局限

- KF-023 修復前，不得以 Gate 矩陣宣稱 MCP 鏈有工作區邊界（PHASE1_VALIDATION_REPORT 已加範圍聲明）。
- 矩陣 `[PASS]` 語義 = 本機探針/腳本跑通；PHASE1_VALIDATION_REPORT 22 項表中環境不可得項（真機取消、跨產品/平台矩陣、Claude review）維持 NOT_TESTED。
- stdio/csv 腳本在 `session.call_tool` 提前拋例時不記部分報告（調查員評估：真機鏈失敗記腳本級 FAIL 可接受，不惡化）。
- csv 腳本斷言「workflow success + seed 未動」，未逐檔斷言輸出存在（調查員觀察）。
- 批評自查：矩陣 run2 曾把「腳本因未設 root 失敗」通過 rc 記成 PASS，run4 的嚴格化又引入兩個回歸（裸 FAIL 計數、APPDATA 缺失）——嚴格化本身也需複驗，run5 為最終乾淨基線（17/17 PASS、exit 0、證據行含 rc 與 FAIL 計數）。

---

## 📚 成員產出索引

- gstack-security-officer（安全官）原始產出：本報告 §1 + KNOWN_FAILURES.md KF-023 + PHASE1_VALIDATION_REPORT.md「邊界覆蓋範圍聲明」+ tests/realmachine_common_env.py
- gstack-investigator（調查員，第三次窄範圍）原始產出：本報告 §1 + tests/realmachine_phase1_gate_matrix.py 的 sentinel/fail-closed/引號比對修訂 + tests/realmachine_stdio_acceptance.py 的 None 預置
- 主理人自查：假證據 bug 修復（realmachine_csv_chinese_acceptance.py）+ 兩個矩陣回歸修復 + PHASE1_VALIDATION_REPORT.md 22 項表 + 賬本更新
- 證據基線：`.tmp/phase1_gate_run5.log`（17/17 PASS）、`.tmp/final_suite.log`（933 passed / 3 skipped / 0 failed）

---

> 本報告由軟體工坊 AI 協作生成，關鍵決策請由工程負責人複核。
