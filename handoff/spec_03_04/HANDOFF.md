# 交接：SPEC 03 / SPEC 04 真機驗證

**交接日期**：2026-09-08
**交接原因**：本機 ArcMap GP 引擎目前卡死（授權子系統間歇性故障），無法繼續驗證。
**這份文件寫給**：接手的另一個 agent／session（可能同一台機器待恢復後執行，也可能換機）。

---

## 0. 一句話狀態

SPEC 01、02 已完整完成並 commit（`2bf5722`、`6b68db6`）。SPEC 03、04
（`specs/03_polygon_to_point_kml_export_realmachine.md`、
`specs/04_add_xy_table_realmachine.md`）**只完成「呼叫 GP 引擎之前」的驗證路徑**，
GP 相關的成功路徑（實際產生點/KML/XY 表格輸出）完全卡在本機環境問題，**不是程式碼
問題**。詳見 `project_state.md` 最新兩節（標題含「SPEC 03/04」）。

## 1. 開工前，第一件事：確認 GP 引擎是否健康

**不要跳過這步、也不要假設「上次卡死這次應該好了」。** 這台機器的故障是間歇性的，
歷史上（2026-08-25、2026-09-07 兩輪）反覆出現同一種模式：`import arcpy`／
`CheckProduct`／`arcpy.mapping.MapDocument` 都可能秒過，但第一個真正呼叫 GP
引擎的工具（如 `CreateFeatureclass_management`）卻無限期卡死。

```bash
cd "C:\Users\Tong\Desktop\Project 2\ArcGIS自動化操控\handoff\spec_03_04"
python probe_gp_health.py
```

- 印出 `[OK]` → GP 引擎健康，跳到第 2 節繼續。
- 印出 `[BLOCKED]` → **不要重試超過 2-3 次**。記錄現象（用同一份 proof 檔手法，
  不要只信 stdout），回報給使用者「GP 引擎仍卡死，需要換機或等機器恢復」，
  更新 `project_state.md` 記一筆再停手。不要嘗試在程式碼裡「修好」——歷史已
  證實這不是程式碼問題（見下方「已知地雷」第 1 條的診斷過程）。

## 2. 準備測試素材

### SPEC 04（add_xy_table）用的 CSV/xlsx——不需要 GP，直接跑

```bash
cd "C:\Users\Tong\Desktop\Project 2\ArcGIS自動化操控\handoff\spec_03_04"
python make_fixtures.py
```

輸出到 `./fixtures/`（已 gitignore，不進版控，依 SPEC 04 §4 決定）：
- `points_wgs84.csv`：3 個台灣地標（台北101/台中公園/高雄85大樓），
  `spatial_reference=4326, x_field=lon, y_field=lat`
- `points_twd97.csv`：同 3 點換算 TWD97 TM2，
  `spatial_reference=3826, x_field=X, y_field=Y`（若環境沒裝 pyproj 會跳過，不影響驗收）
- `xy_table.xlsx`：2 個分頁——`Sheet1` 是干擾用假資料，`座標資料` 分頁才是
  真正座標。**這個設計就是要測「分頁選擇有沒有真的生效」**：如果真機跑出來的
  點位是空的/錯的，代表程式碼把 `Sheet1` 讀成目標分頁了，是 bug。

腳本會印出每個素材對應的 `data_path` 字串，直接複製貼上到 `propose_change` 的
`change_spec` 裡即可，不用自己拼路徑（Excel 分頁路徑語法很容易拼錯）。

### SPEC 03（polygon_to_point/kml_export）用的 mxd——需要 GP 健康後才能跑

```bash
cd "C:\Users\Tong\Desktop\Project 2\ArcGIS自動化操控\handoff\spec_03_04"
python build_fixture_mxd.py
```

輸出 `./fixtures/spec03_fixture.mxd`，內含一個圖層 `polygons`（3 個已知座標的
正方形面，`FeatureToPoint` 應該輸出剛好 3 個點，方便核對）。

⚠️ **這支腳本我沒能在真機上跑過**（寫的時候 GP 已經卡死），語法照 arcpy 文件
寫但沒實測。第一次跑如果報錯，大概率是 `arcpy.da.InsertCursor`／
`CreateFeatureclass_management` 的參數順序或型別問題，照錯誤訊息修過去即可，
這不是核心產品碼，改壞了也不影響 `src/` 底下的東西。

⚠️ **不要用專案根目錄的 `test_project.mxd`** 當 SPEC 03 素材，除非你已經定位
過它為什麼卡死（見下方「已知地雷」第 2 條）——用乾淨的 fixture 能把變因降到最低。

## 3. 驗證步驟

照 `specs/03_polygon_to_point_kml_export_realmachine.md` §5 與
`specs/04_add_xy_table_realmachine.md` §5 的步驟做，走**真實**
`ArcMapLegacyBridgeAdapter`（Python 3 → Python 2.7 bridge，不要 mock）。
可以參考 `project_state.md` 裡「SPEC 03/04」那節記錄的 6 個已驗證案例
的呼叫方式（`store.create_job` → `mcp_tools.propose_change(job_id, change_spec)`），
用同樣的模式接著跑 GP 相關的成功路徑：

- SPEC 03 §5 步驟 2-5：`polygon_to_point`（CENTROID/INSIDE）、
  `kml_export`（.kml/.kmz）——這些是**這輪唯一還沒驗證到**的部分
- SPEC 04 §5 步驟 1-3：CSV 真機跑通 + 座標值抽查、Excel 分頁路徑、
  Excel 多分頁選擇生效——**這是 SPEC 04 最關鍵的問號，完全還沒驗證**

驗證時務必：
- **每步都用 proof 檔或讀輸出檔案確認**，不要只信 `propose_change`/
  `confirm_commit` 回傳的 `success: True`——這輪 session 中段曾發生過一次
  工具回傳結果被環境污染／捏造的事故（詳見 `project_state.md` 相關記錄，
  搜尋「捏造」），從那之後養成的習慣是任何真機驗證都要有磁碟上的獨立證據。
- 座標值抽查：真機輸出的點位跟 `make_fixtures.py` 印出的已知座標比對，
  誤差應該在浮點精度範圍內，明顯偏移就是 bug（座標系統可能傳錯了）。
- 找到任何 bug 就照專案慣例修（`arcpy_legacy_geoprocessing.py` 或
  `arcpy_legacy_data_sources.py`），補上釘住的 pytest 測試，跑
  `sh verify.sh` 全綠。

## 4. 完成後

1. 勾完 SPEC 03/04 的驗收標準清單。
2. 更新 `project_state.md`：新增一節記錄這輪驗證結果（哪些通過、真機的
   `FeatureToPoint`/`LayerToKML`/`XYTableToPoint` 行為細節、Excel 分頁路徑
   到底能不能吃），格式比照既有的 SPEC 01/02/03-04 那幾節。
3. 若有程式碼變更：`sh verify.sh` 全綠後 commit。
4. 若沒有程式碼變更（純驗證通過）：只 commit `project_state.md` 更新。
5. 建議找一個 agent 交叉檢核一次（本輪 SPEC 01/02/03-04 都是這樣做的，
   抓到過 2 次真的回歸），不要自己審自己。
6. 這份 `handoff/spec_03_04/` 資料夾在驗證完成後可以整個刪掉（連同這份
   HANDOFF.md），它的使命就是接手這一輪，不是長期文件。

## 已知地雷

1. **GP 引擎間歇性卡死**：見上方第 1 節。診斷方法（proof 檔逐行寫入 +
   逾時偵測）已經被兩輪 session 獨立驗證過有效，`probe_gp_health.py`
   就是把這套手法包成可重複跑的腳本。這不是我瞎猜的藉口——曾經有 agent
   完全繞開本專案程式碼、直接呼叫 `python27.exe` 獨立重現同一個卡死點，
   排除了是 `runner.py`/`bridge adapter` 本身 bug 的可能性。也測過磁碟路徑
   workspace（排除 `in_memory` 這個變因）結果一致。

2. **`test_project.mxd`（專案根目錄，64 個圖層）列圖層列到一半卡死**：
   2026-09-08 用 `arcpy.mapping.ListLayers` 走過一次，proof 檔顯示成功開啟
   mxd、拿到 1 個 data frame、64 個圖層，但接著逐一存取圖層屬性時卡死，
   沒查出是哪個圖層、哪個屬性。**這跟 GP 引擎卡死可能是兩個不同問題**
   （這次測的是 `arcpy.mapping`，不是 GP 工具）——沒有進一步深挖，因為
   `build_fixture_mxd.py` 提供的乾淨 fixture 已經能繞開這個地雷。如果之後
   有需要用到 `test_project.mxd`，先預期它可能有一兩個壞掉的圖層資料來源。

3. **Windows bash 終端顯示中文亂碼是顯示問題，不是檔案問題**：這個環境的
   bash 主控台 code page 顯示中文字串（含 `print()` 輸出、`git commit`
   訊息）常會亂碼，但實際寫入磁碟的檔案內容（UTF-8）是對的。判斷素材/檔案
   正確性要用 Read 工具或程式碼讀取比對，不要只看 bash 終端印出來的字。

4. **Python 2.7 + `unicode_literals` 對 raw string 裡的 `\U`/`\u` 敏感**：
   如果要手寫臨時診斷腳本組 arcpy code 字串，路徑裡含 `\Users` 這種字樣時，
   organic的 raw string（`r"C:\Users\..."`）在 `from __future__ import
   unicode_literals` 生效的環境下會被當成 unicode escape 解析而報錯
   （`rawunicodeescape codec... truncated \uXXXX`）。改用正斜線路徑
   （`"C:/Users/..."`）就沒事，本交接包裡的腳本都已經這樣寫。production
   程式碼不受影響（路徑一律經 `_safe_repr`/json 跳脫，不是手寫 raw string）。

## 檔案清單

| 檔案 | 用途 |
|---|---|
| `HANDOFF.md` | 這份文件 |
| `probe_gp_health.py` | 開工前必跑：確認 GP 引擎健康 |
| `make_fixtures.py` | 產生 SPEC 04 用的 CSV/xlsx（不需要 GP） |
| `build_fixture_mxd.py` | 產生 SPEC 03 用的 mxd（需要 GP 健康，未實測過） |
| `.gitignore` | 排除 `fixtures/`（產生的素材不進版控） |
