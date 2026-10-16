# 獨立 Claude 審查報告 — commit `fe6502d`

**日期**：2026-10-16
**場景**：獨立程式碼審查（SPEC §66 Phase 1 Gate 第 23 項「Claude review」）
**審查方式**：以**無共享上下文**的獨立 Claude 實例審查（非本輪開發者、非
gstack 團隊成員；審查員僅收到 commit hash、專案路徑、AGENTS.md 規則與
「宣稱的修復清單」，自行讀碼與實測判斷）
**審查範圍**：33 個檔案、+1700/-164（`git show --stat fe6502d`）

---

## 📌 TL;DR

- **總評：🟡 有條件通過**——四項修復主幹紮實（邊界演算法實測無前綴／穿越漏洞、
  KF-026 序列化與父行程防禦完整、證據標記誠實），但本 commit 自己新增的
  `output_dir` 寫入目標未納入邊界清單，構成未揭露的越界寫入通道。
- **本輪已全數處置**：審查實證的兩個邊界漏網欄位（KF-028）已修復並真機 6/6
  驗證；兩個 CSV 取捨（KF-029）已如實記錄為 OPEN P2。
- 矩陣可測項 21/21 PASS、完整套件 976 passed / 4 skipped / 0 failed。

---

## 🎯 核心結論卡片

| 項目 | 內容 |
|---|---|
| Go / No-Go | 🟡 條件 Go（審查時點）；修復後 KF-028 → RESOLVED |
| 嚴重度分布 | 🔴 0 / 🟠 1（越界寫入，已修）/ 🟡 4（已修 1、記錄 2、低 1） |
| 關鍵行動項 | 4 條（見下） |
| 證據誠信 | 未發現把 unit/mock 當真機宣稱；矩陣 PASS 判定不可被 rc=0 偽造 |

---

## 1. 審查發現（依嚴重度）

| # | 嚴重度 | 類別 | 位置 | 問題與處置 |
|---|---|---|---|---|
| 1 | 🟠 | 安全 | `script_helpers.py:47-52`、`arcpy_legacy_xy_table.py:80` vs 兩份 `SPEC_PATH_KEYS` | 本 commit 讓兩條鏈的 add_xy_table 都讀 `change_spec["output_dir"]` 作為 shapefile 落點（並 `os.makedirs` 建立），但兩份邊界清單都沒有這個鍵 → `{"table_path":<根內>,"output_dir":"C:\\evil"}` 可把產物寫到政策根外。**已修復（KF-028）** |
| 2 | 🟡 | 安全 | `server.py:198` | `preview_path` 是 propose_change 的直接 tool 參數且為寫入目標（`ExportToPNG`），守衛只查 project_path 與 change_spec。**已修復（KF-028）** |
| 3 | 🟡 | 正確性 | `xy_table_prep.py` | CSV 與 schema.ini 以 UTF-8 寫入，ArcMap Text Driver 在中文 Windows 以 ANSI(cp950) 讀取；表頭含非 ASCII 時 Double 宣告與欄名比對失效（真機案例欄名皆 ASCII，未覆蓋）。**已記錄（KF-029 OPEN P2）** |
| 4 | 🟡 | 正確性 | `xy_table_prep.py` | 轉檔中途失敗會在使用者 workbook 目錄留下半截 CSV；對已存在同名 CSV 為靜默覆寫。**半截 CSV 清理已修**；覆寫取捨記錄於 KF-029 |
| 5 | 🟡 | 安全(低) | `arcpy_legacy_bridge_temp.py:45-62` | `cleanup_change_spec` 以 spec 內 `_arcgis_bridge_temp_dir` 為刪除目標；前綴+允許根雙護欄已收窄，但使用者自建的 `arcgis_xypoint_*` 目錄若被寫進 spec 會被 rmtree（限自有檔案）。**記錄為低，未修** |

---

## 2. 宣稱 vs 實際（審查判定）

| 宣稱 | 判定 | 理由 |
|---|---|---|
| KF-023 邊界 | **部分達成** | 五個 tool 入口接線、adapter 雙點、`is_path_within` 實測 `DesktopEVIL→False、C:/ab→False、..→False、sub→True`，前綴錨定與 realpath 皆正確；但 `output_dir`／`preview_path` 漏網（發現 1/2）→ **本輪已補** |
| KF-026 錯誤遮蔽 | **已達成** | `_text()` 遞迴覆蓋 stdout/stderr/data/error 四路徑＋`default=str` 兜底；父行程 `RunnerResultUnreadable` 涵蓋空檔/壞 JSON/OSError；實測 harness 腳本 0 個非 ASCII 字元 |
| KF-025 暫存落點 | **已達成**（低殘留） | `_staging_parent` 優先政策根；cleanup 護欄只加根、未放寬；未發現放大誤刪面 |
| KF-027 .xlsx 支援 | **大部分達成** | `.xls` 被 ext 白名單排除不會誤送 openpyxl；`_split_table_path` 不誤切 `C:\Sheets\a.xls` 形態；schema.ini 合併保留其他區段；錯誤誠實穿透。殘留見發現 3/4 |
| 假證據/矩陣 | **判定邏輯無假陽性** | `verdict = rc==0 and fail_hits==0`；sentinel rc=124/125 皆記 FAIL。抽查 4 支驗收腳本退出碼皆誠實 |
| env 白名單 | **乾淨** | 無 secret/token 類變數；`ARCGIS_WORKSPACE_ROOT` 放行屬政策必需；`ARCMAP_ALLOW_RAW_ARCPY` 不在白名單 → 子行程預設禁 raw |

---

## 3. 證據誠信特別檢查

未發現把 unit/mock 當真機宣稱：KF-026 真機案例確為 `skipif` 真機測試；KNOWN_FAILURES
對各 RESOLVED 項均附 `realmachine_*.py` 真機腳本；Gate 維持 No-Go、不可測項如實記
NOT_TESTED。矩陣 PASS 不可被 rc=0 偽造（fail_hits 雙重比對），唯一理論缺口是子腳本
靜默失敗——本 commit 已修掉兩個舊犯（csv/stdio）。

---

## ✅ 行動項（審查建議 → 本輪處置）

| # | 審查建議 | 處置 |
|---|---|---|
| 1 | 兩份 `SPEC_PATH_KEYS` 補 `("output_dir","output_path")` 並加拒絕測試 | ✅ 已修（KF-028），單元 6 項 + 真機 case5 |
| 2 | `propose_change` 的 `preview_path` 納入 `guard_workspace_boundary` | ✅ 已修（KF-028），單元 2 項 + 真機 case6 |
| 3 | `xy_table_prep` 補轉檔失敗清理＋中文表頭真機案例 | ⬛ 失敗清理已修；中文表頭案例未做（編碼取捨記錄於 KF-029，屬跨鏈行為變更） |
| 4 | KNOWN_FAILURES 的 KF-023 殘留段落補記 `output_dir` 漏網事實 | ✅ 已記錄（KF-028） |
| 5 | 矩陣 `fail_hits` 的 `"success": false` 比對擴及 stderr | ⬛ 未做（防禦性收緊，優先度低） |

---

## ⚠️ 已知局限

- KF-029 兩個 CSV 取捨（UTF-8 vs ANSI 驅動、衍生 CSV 可預期覆寫）為 OPEN P2，
  修復需跨鏈決策。
- 矩陣本機不可測項（真機取消、跨產品矩陣、單平台）維持 NOT_TESTED。
- 審查為單一獨立實例讀碼審查，非多人並審。

---

> 本報告由軟體工坊 AI 協作生成；獨立審查由無共享上下文的 Claude 實例執行，
> 關鍵決策請由工程負責人複核。
