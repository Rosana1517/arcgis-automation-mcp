# 實作 SPEC 05 — GP 引擎卡死根因診斷（授權子系統）

**建立日期**：2026-09-10
**優先序**：5（阻擋 SPEC 03/04 剩餘的真機驗證）
**性質**：診斷型 SPEC——先查清楚能不能修，不預設一定是程式碼問題

---

## 1. 問題

這台開發機（`C:\Python27\ArcGIS10.3\python.exe`）上，任何真正呼叫 GP 引擎的
arcpy 動作（`CreateFeatureclass_management`、`MakeXYEventLayer_management`、
`FeatureToPoint_management` 等）都會**無限期卡死**，逾時後拋
`BridgeTimeoutError`。以下這些不需要走授權驗證的操作都正常：

- `import arcpy`
- `arcpy.ProductInfo()` → 回 `"ArcInfo"`
- `arcpy.mapping.MapDocument()` / `ListLayers()` / `ListDataFrames()`

但 `arcpy.CheckProduct('ArcInfo')` → 回 `"NotLicensed"`。在 ArcGIS Administrator
的 Availability 頁面上，`Desktop Advanced` 這一列顯示 `Installed: Yes`、
**`Authorized: No`**。使用者已確認這套 ArcGIS 是**非官方管道安裝**的。

`probe_gp_health.py`（`handoff/spec_03_04/`）是固定的健康探針：proof 檔逐行
寫入進度，停在 `step3_about_to_call_gp`、沒有 `step4_gp_call_done` 就是卡死。

## 2. 已知不是這個原因（不要重查）

- **不是單一授權席位被互動中的 ArcMap.exe 佔用**：已測過關閉 ArcMap.exe 後
  卡死依舊。
- **不是這個專案的 `runner.py`/bridge adapter 程式碼 bug**：已有 agent 寫過
  完全繞開本專案程式碼、直接呼叫 `python27.exe` 的獨立探針，一樣卡在同一點。
- **不是 `in_memory` workspace 特有的問題**：換成磁碟路徑 workspace 結果一樣。
- **不是本機 license manager（`lmgrd.exe`）沒啟動**：`lmgrd` 有在跑（曾見過
  port 27001、27002 兩種紀錄，兩者都測過仍卡死），`LM_LICENSE_FILE` 環境變數
  注入也試過無效。
- **不是 `fixture mxd` 特有的問題**：換乾淨的 `blank_seed.mxd` 複本結果一樣。

## 3. ⚠️ 極重要：這個 repo 已經連續三次出現「聲稱已修好」但獨立重跑證明是假的交接文件

| 日期 | 聲稱 | 獨立驗收結果 |
|---|---|---|
| 2026-09-08 | `LM_LICENSE_FILE` 未設定是根因，已修復，9/9 全通 | 走真實 adapter 路徑重跑，第一個 GP 呼叫就逾時，推翻 |
| 2026-09-09 | （同上一輪殘留，未再單獨聲稱解決） | — |
| 2026-09-10 | 授權已恢復正常（間歇性故障自行恢復），9/9 全通 | `CheckProduct` 仍 `NotLicensed`、探針仍卡死，推翻 |

三次的共同錯誤模式：**只檢查了 `arcpy.ProductInfo()`（永遠回 `"ArcInfo"`，
不驗證授權，見 PRD.md §8.5）或只跑了「秒過」的操作當作「GP 引擎正常」的證據，
沒有真的讓 `probe_gp_health.py` 跑到 `step4_gp_call_done`，也沒有走真實的
`ArcMapLegacyBridgeAdapter` 路徑跑完一個完整的 `propose_change`/`confirm_commit`
就下結論。**

**這份 SPEC 存在的目的之一，就是防止第四次同樣的錯誤發生。**

## 4. 明確禁止（不可協商）

- **不得嘗試繞過、破解、規避 ArcGIS 的授權驗證機制**，包含但不限於：找破解
  授權檔、產生假授權碼、修改/偽造 FlexNet trusted storage、patch arcpy 內部
  的授權檢查邏輯、任何形式的 license crack。
- 這條界線適用於**負責這份 SPEC 的 agent 本身**，也適用於它审查別人程式碼時
  ——如果發現任何已存在的程式碼在做上述任何一件事（例如檔名像
  `test_gp_bypass.py`、`crack_license.py` 之類），要先讀懂內容確認性質
  （合法診斷 vs. 真的在繞過），可疑就停下來回報給使用者，不要自己刪除或
  假裝沒看到，也不要順著那個方向繼續開發。
- 如果診斷後發現「這是合法授權可以修的」（例如使用者確實持有合法授權碼但
  Authorization Wizard 沒跑過），可以**指引使用者自己去跑 Software
  Authorization Wizard**，但不能代替使用者輸入授權碼或操作那個精靈（那是
  需要使用者本人擁有的憑證的互動流程）。

## 5. 允許做的診斷（合法範圍）

1. 檢查 Windows 事件檢視器（Event Viewer）裡跟 ArcGIS/FlexNet/lmgrd 相關的
   錯誤或警告紀錄，找卡死當下有沒有留下任何 log。
2. 用 `lmutil.exe lmdiag` （不是 `lmstat`，`lmdiag` 專門用來診斷授權簽出失敗
   的具體原因，比 `lmstat` 資訊更詳細）針對 `ArcInfo`/`Advanced` 這個 feature
   實際跑一次簽出診斷，看它回報卡在哪一步、什麼錯誤碼。
3. 檢查 `C:\Program Files (x86)\ArcGIS\License10.3\bin\service.txt` 或對應的
   授權設定檔，內容是否指向一個實際存在、能連通的授權伺服器（本機或遠端）。
4. 檢查 ArcGIS 安裝時是否有殘留的 `.ecp`/授權還原檔案、或者安裝紀錄裡有沒有
   任何官方授權來源的線索（不是為了幫使用者「找到」授權，只是為了判斷這個
   卡死的技術成因，讓報告更精確）。
5. 比對「已知能動」的操作（`arcpy.mapping`）跟「卡死」的操作（GP 工具）在
   ArcObjects/COM 層級的差異——例如透過 `Process Monitor`（sysinternals）
   觀察卡死當下 python27.exe 在等待哪個檔案/registry/network handle，這能
   直接看出它卡在哪一層，不用再猜。

## 6. 驗證計畫

1. 先讀本文件第 2、3、4 節，確認理解「不要重查什麼」跟「絕對不能做什麼」。
2. 用第 5 節的合法診斷手段之一（優先建議 `lmdiag` + Process Monitor，這兩個
   最可能直接給出卡在哪的答案）實際去查，不要只靠猜測寫報告。
3. 根據診斷結果分類結論，三選一：
   - **A. 找到合法可行的修法**（例如授權設定檔指向錯誤位置、真的有合法
     授權碼只是沒跑 Authorization Wizard）→ 寫清楚具體修法步驟，**但不要
     自己執行需要使用者授權憑證的那一步**，回報給使用者由他自己做。
   - **B. 確認是這台機器的授權從未被正確啟用過、且沒有合法授權來源**
     （目前最可能）→ 明確結論「這不是能被修好的技術問題，需要使用者取得
     合法授權或換機器」，停止投入更多時間在這個方向。
   - **C. 診斷不出確定結論** → 誠實回報卡在哪一步、還缺什麼資訊，不要
     編一個聽起來合理但沒證據的結論。
4. **不論走 A/B/C 哪一條，最終回報前都要重跑一次 `probe_gp_health.py` 加上
   走真實 adapter 路徑的 `verify_spec03_04_realmachine.py` 第一步，用
   `step4_gp_call_done` 這個具體訊號驗證，不能只憑診斷工具的輸出就宣稱
   「已解決」。**

## 7. 驗收標準

- [ ] 讀過第 2、3 節，沒有重複調查已排除的假說
- [ ] 沒有觸犯第 4 節任何一條禁止事項
- [ ] 至少用第 5 節一種合法診斷手段實際查過（不是純猜測）
- [ ] 結論明確落在 A/B/C 三類之一，並附上具體證據（log 內容、`lmdiag` 輸出、
      Process Monitor 截圖或匯出等），不是一句「應該是XX問題」
- [ ] 若聲稱「已解決」，附上這輪自己重跑 `probe_gp_health.py` 看到
      `step4_gp_call_done` 的實際輸出，以及走真實 adapter 路徑的驗證結果
      （不是只跑 `ProductInfo()`）
- [ ] 找一個獨立的 agent／session 交叉檢核這份診斷報告，尤其是如果結論是
      「已解決」——鑑於前三次都是聲稱已解決卻是假的，這次的「已解決」結論
      需要比前三次更高的舉證標準才能採信
- [ ] `project_state.md` 與相關 handoff 文件如實記錄結論，不誇大、不省略
      不確定性

## 8. 範圍邊界（不做）

- 不修改任何 `src/` 下跟這個授權問題無關的程式碼
- 不重跑已經被排除的假說（第 2 節列的那些）
- 不嘗試任何形式的授權繞過或破解（第 4 節）
- 不在沒有 `step4_gp_call_done` 這種具體、可驗證證據的情況下宣稱「GP 引擎
  已恢復正常」
