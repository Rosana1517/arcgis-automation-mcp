# ArcGIS 操控能力矩陣（ArcMap 10.4.1 真機）

- 日期：2026-10-20（v4：MDB/ACCDB 根因修復後更新）
- 目的：回答「ArcMap 所有功能／工具／格式匯入匯出是否都能使用」，區分**真機已證**與**僅有程式碼**。
- 證據等級鐵律（AGENTS.md）：`real_machine > integration > unit > mock > documentation`。本表 ✅ 僅代表真機 run／審計日誌有紀錄；🟡 代表只有程式碼路徑，**不得宣稱可用**。

## 證據來源與口徑

| 來源 | 內容 | 口徑說明 |
|---|---|---|
| `logs/arcmap_audit.log` | MCP 鏈 propose/confirm 審計（805 次 action 提及） | 計數為 propose+confirm **提及次數**，非去重操作數；有紀錄=曾在真機被呼叫 |
| `gui-redesign/bridge/run_specs.json` | v2.5 橋接鏈 18 筆規格 | buffer 15、kml_export 3（2 成功 + 1 首跑 ImportError） |
| `gui-redesign/bridge/runs.db` | 54 runs（succeeded 38 / cancelled 13 / failed 3） | 含 buffer 與 kml_export |
| `deliverables/gstack/kml-verification-2026-10-18/` | KML 真機驗收 11/11 | .kml fallback、.kmz 原生 |
| `tests/realmachine_hf_verify.py` | **高頻＋編輯項真機驗收 8/8** | hf1-hf5、ed1-ed2（2026-10-18 執行） |
| `tests/realmachine_format_verify.py` | **格式項真機驗收 6/6** | fmt1-fmt5（2026-10-18 執行） |
| `tests/realmachine_ops_verify.py` | **剩餘項真機驗收 8/8** | op1-op4、op2b、op3b、fmt6（2026-10-19 執行；版面三項已移出） |
| `tests/realmachine_layout_verify.py` | **版面三項真機驗收 6 案：6 PASS / 0 NOT_RUN / 0 FAIL** | op5、op5b、op6、op7、op7b（2026-10-19 執行，種子 `test_assets/layout_seed.mxd`） |
| `tests/realmachine_mdb_verify.py` | **MDB/ACCDB 真機驗收 6/6（適配器路徑）** | mdb1-mdb5（2026-10-20 執行，含根因證據 mdb5） |
| `tests/realmachine_mcp_add_layer_verify.py` | **MDB/ACCDB 真機驗收 6/6（MCP 腳本路徑）** | mcp1-mcp5（2026-10-20 執行，跑的是 `build_confirm_commit_code()` 生成的原始 Py2.7 腳本） |

審計日誌副檔名分佈（真機）：`.shp 376`、`.xlsx 14`、`.xls 34`、`.pdf 88`、`.png 130`、`.mxd 808`；`.kml/.kmz/.gdb/.lyr/.jpg/.tiff/.csv` 皆 **0**（KML 由獨立驗收腳本與橋接 run 另行證實；其餘由 2026-10-18 驗收腳本補齊）。

## 1. 22 個 action 能力表（`_SUPPORTED_ACTIONS`，arcpy_legacy_adapter.py:45-52）

| Action | 實作位置 | 真機證據 | 狀態 |
|---|---|---|---|
| add_layer | adapter.py:215-220 | audit 428；.shp 376 | ✅ |
| add_xy_table | adapter.py:223 → data_sources.add_xy_table | audit 34 | ✅ |
| set_symbology | adapter.py:282 → adapter_ops.py:28 | hf5（.lyr 作符號來源，success） | ✅ |
| set_label | adapter.py:291-299（需 labelClasses 非空） | op1（重開 mxd 讀回 `expression="[name]"`、`showLabels=true`） | ✅ |
| export_layout | adapter.py:261-271（.pdf/.png/.jpg/.tiff） | audit 227；.pdf 88 / .png 130 / fmt4 JPG 54926 B / fmt5 TIFF 51748 B | ✅ |
| calibrate_raster | adapter.py:285 → adapter_ops.py:43 | op2（factoryCode=3826 TWD_1997_TM_Taiwan）；op2b 缺 spatial_reference 正確拋錯 | ✅ |
| definition_query | adapter.py:288 → data_sources.py:100 | op3（重開 mxd 讀回 `Id = 0`）；op3b 注入子句被拒 | ✅ |
| buffer | geoprocessing.py:31 | audit 30；bridge 15 specs；fmt3 輸出進 out.gdb | ✅ |
| clip | geoprocessing.py:63 | audit 42 | ✅ |
| intersection | geoprocessing.py:81 | audit 42 | ✅ |
| polygon_to_point | geoprocessing.py:99 | op4（Point，要素數 1 = 來源多邊形 1） | ✅ |
| kml_export | geoprocessing.py:122 | 驗收 11/11；bridge .kml/.kmz 成功 | ✅ |
| set_legend | geoprocessing.py:239 | op5（重開 mxd 讀回 x=3.0/y=14.0、`title="圖例測試"` 含中文）；op5b 元素不存在誠實回報 | ✅ |
| set_north_arrow | geoprocessing.py:254 | op6（關鍵字比對命中 `North Arrow`，x=30.0/y=19.0 持久） | ✅ |
| set_scale_bar | geoprocessing.py:254 | op7（指定 `element_name` 命中，x=20.0/y=1.5 持久）；op7b 回報可用整飾清單 | ✅ |
| create_feature_class | editing.py:140 | hf2（exists=True） | ✅ |
| start_editing | editing.py:183 | ed2（明示不支援） | ❌ **明確不支援**（回 `edit_session_requires_arcmap_application`） |
| add_feature | editing.py:203 | ed1（要素數 2→3） | ✅ |
| add_field | editing.py:65 | audit 1；hf3（VERIFY_FLD 出現） | ✅ |
| calculate_field | editing.py:102 | hf4（2 筆值皆 "ok"） | ✅ |
| export_to_excel | editing.py:18 | .xlsx 14 / .xls 34；hf1（5632 B） | ✅ **僅 .xls** |
| add_legend | adapter.py:258-259 | 0 | ❌ **明確不支援**（回 `arcpy_mapping_no_add_legend`） |

小計：✅ 20、🟡 0、❌ 2。

## 2. 格式匯入／匯出矩陣

### 匯入（讀取）
| 格式 | 入口 | 證據 | 狀態 |
|---|---|---|---|
| SHP | add_layer（data_sources.py:35） | .shp 376 | ✅ |
| KML | add_layer → `KMLToLayer_conversion`（data_sources.py:31,36） | fmt1（圖層 3→5，新增 `import_kml`/`Points`） | ✅ |
| KMZ | 同上 | fmt2（圖層 5→7） | ✅ |
| LYR | set_symbology 的 `symbology_layer_file`（data_sources.py:34） | hf5（trace.lyr 套用成功） | ✅ |
| GDB 要素類 | add_layer（data_sources.py:37，folder-style FC） | fmt6（圖層數 8→9，`buf_gdb` 入列） | ✅（本輪修復，見 §3 地雷 5） |
| MDB 要素類 | add_layer（`...\pg.mdb\pts`） | mdb1（圖層數 2→3，`pts` 入列）；mdb2 根目錄被拒並列出庫內要素類 | ✅（本輪修復，見 §3.8） |
| ACCDB | 不支援 | mdb3/mdb4（明確拒絕）；mdb5（要求 .accdb 實際產出 .mdb） | ❌ **平台沒有這格式** |
| Excel .xlsx/.xls | add_xy_table（preprocess 轉 CSV，含 `\SheetN$`） | .xlsx/.xls 有紀錄 | ✅（動作層） |
| MXD 專案 | read_state / add_layer / export_layout | .mxd 808 | ✅ |

### 匯出（寫出）
| 格式 | 入口 | 證據 | 狀態 |
|---|---|---|---|
| SHP | buffer / clip / intersection | .shp 376；hf2 | ✅ |
| GDB 要素類 | buffer/clip 輸出進 .gdb / create_feature_class | fmt3（`out.gdb/buf_trace` exists=True） | ✅ |
| KML | kml_export（fallback） | 驗收 11/11 + bridge | ✅ |
| KMZ | kml_export（原生 LayerToKML） | bridge 成功（ZIP+doc.kml） | ✅ |
| Excel .xls | export_to_excel（editing.py:36） | hf1 5632 B | ✅ **僅 .xls** |
| Excel .xlsx | — | ERROR 000814（見 §3 地雷 1） | ❌ **ArcMap 10.4.1 不支援**（需 ArcGIS Pro 後端） |
| PDF | export_layout（adapter.py:54-61） | .pdf 88 | ✅ |
| PNG | export_layout | .png 130 | ✅ |
| JPG | export_layout | fmt4（54926 B） | ✅ |
| TIFF | export_layout | fmt5（ArcGIS 將 `.tiff` 正規化為 `.tif`，51748 B） | ✅ |
| CSV | 無專用匯出器 | — | ❌ |

## 3. 本輪真機發現的 4 個平台地雷（已修／已記錄）

1. **`TableToExcel` 只吃 `.xls`**：同一資料集寫 `.xls` 成功（5632 B），寫 `.xlsx` 一律 `ERROR 000814 Invalid file type`（`.xlsx` 是 ArcGIS Pro 的能力）。已改為 legacy 後端明確拒絕 `.xlsx`（不靜默改名，否則會產出 Excel 打不開的檔案）。
2. **`arcpy.da.*Cursor` 只吃 bytes 路徑**：unicode 路徑必 `RuntimeError: cannot open`；`ListFields`/`Describe`/`Exists` 則接受 unicode。runner 會注入 `unicode_literals`，payload 內的路徑字面值必成 unicode → 需 `.encode('ascii')`（8.3 短路徑）或 `.encode('mbcs')`。
3. **`da.*Cursor` 不能是行程的第一個 arcpy 呼叫**：冷啟動時同樣回 `cannot open`；先跑一次 `arcpy.Exists`/`ListFields` 即正常（`arcpy.env.workspace` 不算暖機）。已加 `_warm_up_arcpy()` 並在 KML fallback / add_feature 前呼叫。
4. **`MapDocument("CURRENT")` / `MapDocument("")` 在獨立子行程必失敗**：分別是 `CreateObject cannot open map document` 與 `AssertionError: Invalid MXD filename`。這是 `calculate_field`（原本 2/6 失敗之一）與 `add_feature`／`start_editing` 的共同病根；已改為不需要編輯階段的做法。
5. **`add_layer` 用 `os.path.exists` 判 GDB 要素類存在性（2026-10-19 修）**：file GDB 的要素類在磁碟上不是獨立檔案（內容存在 `a0000000X.gdbtable`），`os.path.exists("out.gdb/roads")` 永遠回 False，於是 `.gdb\FC` 這種 folder-style 路徑**完全無法匯入**——而同一支函式的 docstring 卻明說支援 `.gdb\roads`。真機證據：buffer 寫出 `out.gdb/buf_gdb` 後 `arcpy.Exists()` 為 True，`add_layer` 卻回「data_path 不存在」。已改為 `os.path.exists() or arcpy.Exists()`。
   - 這個 bug 之所以能存活，是因為 `tests/test_gdb_fc_path_resolution.py` 用 `fc.mkdir()` 造出一個**目錄**來冒充要素類，讓 `os.path.exists` 在單測裡為真。已補上「不建目錄、只靠 arcpy.Exists」的真機形狀測試。

## 3.5 一個正面結論：in-place 變更確實會持久化

`set_label`、`definition_query`、`set_symbology` 都是純記憶體改圖層物件，先前懷疑可能「回 success 但沒存檔」。本輪用真機定論：`confirm_commit`（`arcpy_legacy_adapter.py:142-196`）在套用變更後執行 `mxd.saveACopy(tmp)` → 備份原檔 → `os.rename` 原子覆蓋。op1/op3 重新開啟 mxd 都讀回變更值（`expression="[name]"`、`definitionQuery="Id = 0"`），**不存在假成功**。

## 3.6 架構註記：兩套平行的 action 實作

同一批 action 有兩份手寫實作，容易漂移：
- **適配器路徑**（`src/arcgis_automation/adapters/arcpy_legacy_*.py`）— 本輪所有驗收走這條，經 `ArcMapLegacyBridgeAdapter` 的 worker。
- **MCP 腳本路徑**（`arcmap_mcp_server/script_confirm_commit.py` 的 `_generate_action_body`）— 只內聯 `add_layer`/`add_xy_table`/`set_symbology`/`set_label`/`export_layout` + 6 個 GP action（buffer/clip/intersection/set_legend/set_north_arrow/set_scale_bar），其餘 action 會拋 `unknown action`。

新增 action 時兩邊都要改，否則會出現「MCP 可用但適配器不可用」或反向的落差。

## 3.7 版面三項的解鎖過程與尺寸契約（2026-10-19）

`arcpy.mapping` 沒有 `AddElement`，圖例／指北針／比例尺只能修改**已存在**的元素，所以這三項過去一直卡在「缺前提」而非「缺實作」。解鎖路徑如下：

1. 先掃遍專案內 133 個 `.mxd`：`legend 0 / mapsurround 0 / text 0`，全部不合格（其中 59 個是 pytest 產生的空種子，開檔即 `CreateObject cannot open map document`）。**專案內沒有任何可重用種子。**
2. 改掃 ArcGIS 安裝目錄的官方範本 `C:\Program Files (x86)\ArcGIS\Desktop10.4\MapTemplates\Traditional Layouts\`（8 個 `.mxd`，在 repo 外，前一輪漏掉）。其中 `LandscapeClassic.mxd` 含 `Legend` + `North Arrow` + `Double Alternating Scale Bar`，且 `relativePaths=False`、0 圖層，自包含可直接當種子。
3. 複製為 `test_assets/layout_seed.mxd`（294912 B），測試時加入 `trace_points3` 讓圖例有內容，三項即全部通過。

**尺寸契約（重要，四組對照實證）**：`x` / `y` / `title` 存檔重開後 100% 保持；但 `width` / `height` 只有「最後設定的那一個」會保留，另一個由 ArcGIS 依內容重推導。同一個 `width=3.0, height=4.0` 請求，在 0 圖層版面存成 `width=12.73, height=4.0`，在 1 圖層版面存成 `width=6.62, height=4.0`；`save()` 與 `saveACopy()` 結果完全一致（不是存檔路徑造成的）。

因此驗收腳本**只斷言位置與文字，尺寸僅記錄不斷言**——否則會把「元素自己會重排」誤判成 FAIL。若要精準控制大小，應以 `title`／`width` 為控制維度，並在改完後重開確認，不要假設 `height` 會被尊重。

## 3.8 MDB / ACCDB 的根因（2026-10-20）

這一項先前記為「🟡 零證據」，實際去造檔驗證後發現**不是缺驗收，是兩個真缺陷**。

**根因 A：`.accdb` 在 ArcGIS Desktop 10.4.1 根本不存在。**
`CreatePersonalGDB_management(root, "coerce.accdb")` 回報成功，但磁碟上產出的是 **`coerce.mdb`**——副檔名被靜默改寫（`accdb_test.accdb`、`pgdb_test.pgdb` 全都變成 `.mdb`）。所以任何 `.accdb` 路徑都永遠解析不到資料集。舊版把 `.accdb` 列進支援清單，等於承諾了做不到的事。

**根因 B：地理資料庫「根目錄」不是圖層。**
四組對照（真機）：

| 路徑 | `os.path.exists` | `arcpy.Exists` | `Layer()` |
|---|---|---|---|
| `...\mdb_test.mdb`（根） | True | True | ❌ invalid data source |
| `...\mdb_test.mdb\pts`（FC） | **False** | True | ✅ name=`pts` |
| `...\ref.gdb`（根） | True | True | ❌ invalid data source |
| `...\ref.gdb\pts`（FC） | **False** | True | ✅ name=`pts` |

舊版 `_gdb_dir_name()` 命中就把路徑原樣回傳，於是「傳庫根目錄」這條路必定失敗，使用者只看到 arcpy 的 `Object: CreateObject Layer invalid data source`，完全不知道該改成 `<庫路徑>\<要素類名>`。**這條 bug 對 `.gdb` 同樣成立**，只是先前的 fmt6 用的是 `out.gdb\buf_gdb`（FC 路徑），所以照不到。

**修法**（兩條平行實作都補，避免漂移）：
- `arcpy_legacy_data_sources.py`：`.accdb` 在存在性檢查**之前**拒絕（否則 `foo.accdb\towns` 會變成誤導的「不存在」）；`.gdb`/`.mdb` 若 `os.path.exists` 為真（＝根目錄）則拋 IOError，並用 `arcpy.Describe(root).children` 列出庫內可用要素類。
- `arcmap_mcp_server/script_helpers.py`（內嵌 Py2.7 生成碼）：同一組守衛。訊息刻意用 ASCII——中文 bytes 在錯誤回傳的 JSON 序列化會炸（踩過 `'ascii' codec can't decode`）。
- `gui_widgets.py` 的檔案篩選器移除 `*.accdb`；`arcpy_pro_data_sources.py` 同步拒絕 `.accdb`（Pro 端本機無安裝，僅契約一致，未真機驗證）。

**驗收**：兩條平行實作各自在真機跑過，不只跑單元測試。
- 適配器路徑 `tests/realmachine_mdb_verify.py` **6/6 PASS**——mdb1 匯入成功（2→3 層）、mdb2 根目錄被拒且訊息含 `[u'pts']`、mdb3/mdb4 `.accdb` 被拒、mdb5 釘住「要求 .accdb 產出 .mdb」這個平台行為。
- MCP 腳本路徑 `tests/realmachine_mcp_add_layer_verify.py` **6/6 PASS**——直接呼叫 `build_confirm_commit_code()` 取得真正要下發的 Py2.7 原始碼，丟進 `run_in_arcmap` 執行（與 MCP server 同一支 builder、同一個 runner）：mcp1 `.mdb\pts` 匯入成功（2→3 層）、mcp2 根目錄被拒（`geodatabase root`）、mcp3 `.accdb` 被拒、mcp4 `.gdb\pts` 回歸成功（3→4）、mcp5 `.shp` 回歸成功（4→5）。

**本機環境實測**（2026-10-20）：ArcMap **10.4.1**、ProductName `Desktop`、`arcpy.ProductInfo()` = `ArcInfo`、`CheckProduct("ArcInfo")` = `Available`、`arcpy.mapping` 與 GP 工具均可用、子行程 Python 2.7.14。授權正常，不是靠 mock 或文件宣稱。

## 4. 剩餘缺口（優先級）

1. **Pro 端 geodatabase 路徑語意未驗證（本輪明確不處理）**：`arcpy_pro_data_sources.py` 只有 `os.path.exists` 可用，無法區分「庫根目錄」與「庫內要素類」（真實 FC 在磁碟上不存在，連存在性檢查都過不了）。本機沒有 ArcGIS Pro，依指示先不動 Pro 的根目錄語意，只同步了 `.accdb` 拒絕；缺口留在此處待有 Pro 機器時處理。
2. **CSV 匯出缺失**：無專用匯出器；若需求存在需新增。
3. **兩個明確不支援需在 UI／文件標示**：`add_legend`、`start_editing`。

## 5. 結論

- **真機可交付**：20 個 action（含版面三項）＋ SHP/KML/KMZ/LYR/MDB/GDB 匯入 ＋ JPG/TIFF/GDB 匯出。
- **平台不支援**：`.accdb`（ArcGIS 全系列都沒有這格式，實測會被靜默改名成 `.mdb`）。
- **待驗**：Pro 端的 geodatabase 路徑語意。
- **不支援**：`add_legend`、`start_editing`、CSV 匯出、`.xlsx` 匯出（ArcMap 10.4.1）。

> 累計已修正 7 個真實產品缺陷：`export_to_excel` 參數簽名、`.xls` 限制、`calculate_field` 編輯階段、`add_feature` 編輯階段、`add_layer` 的 GDB 要素類存在性檢查、`.accdb` 假支援、geodatabase 根目錄誤當圖層；並新增 `start_editing` 的明示不支援。單元測試 954 passed / 3 skipped / 0 failed，真機驗收 40 案（8 高頻/編輯 + 6 格式 + 8 剩餘項 + 6 版面 + 6 MDB 適配器 + 6 MDB MCP）**0 FAIL、0 NOT_RUN**。
