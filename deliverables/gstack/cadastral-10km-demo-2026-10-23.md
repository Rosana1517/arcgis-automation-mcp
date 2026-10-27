# 軌道 KML × 地籍圖 10 公里框選——真機示範與途中修復的兩個產品 bug

- 日期：2026-10-23（真機 ArcMap 10.4.1，Py2.7 arcpy 實跑）
- 提問：匯入軌道路線 KML 及地籍圖資訊，可以依照路線周邊 10 公里的範圍去框出地號、用地面積嗎？
- 結論：**可以**。本檔用系統自身已驗證的能力在真機上完整跑一次，逐字留證；示範資料皆為系統自造（`demo_` 前綴，非使用者資料）。

## 1. 能力路徑（複習）

| 步驟 | 路徑 | 動作 | 憑證 |
|---|---|---|---|
| KML 匯入 | MCP confirm_commit | `add_layer`（.kml → KMLToLayer → gdb FC＋.lyr 群組圖層） | fmt1、當日實跑 |
| 地籍（.shp/.gdb/.mdb FC）匯入 | MCP confirm_commit | `add_layer` | mdb1/mcp1 6/6、當日實跑 |
| 10km 緩衝 | 橋接兩段式（plan→execute） | `buffer`（digest 護欄＋服務端風險重算） | audit 30＋bridge 15＋當日實跑 |
| 交集取地號 | MCP confirm_commit | `intersection`（parcels × buffer） | audit 42、當日實跑 |
| 面積驗算 | 獨立 Py2.7 複核 | `SHAPE.area`（投影系＝平方公尺） | 當日實跑 6/6 PASS |

## 2. 示範設計（含負對照）

- `demo_parcels.shp`：TWD97 TM2（EPSG:3826）投影，4 筆 100m×100m 多邊形；欄位 `SECNAME`/`PARCELNO`/`REG_AREA`（登記面積 10000 m²）。
  - `1-1`/`1-2`/`1-3` 緊貼軌道（應被框入）；`9-9` 在軌道東方 20km（**應被排除＝負對照**）。
- `demo_track.kml`：WGS84 LineString，4 頂點，從地籍簇附近經過。
- 預期：intersection 產出 3 筆、每筆面積≈10000 m²、CRS 為投影系、9-9 不存在、buffer dissolve 成 1 面。

## 3. 逐階段留證（本輪重跑，2026-10-23）

種子 mxd 為清洁後的 `blank_seed.mxd`（見 §4.2）。

### prep（Py2.7 arcpy）
```
[prep] KML written: ...\workspace\demo_track.kml (359 bytes)
[prep] seed mxd: ...\workspace\demo_seed.mxd
[prep] prep status=success data={"count": 4, "sr_type": "Projected", "center_tm2": [248252.7166390874, 2504530.997892852]}
```

### import（MCP add_layer ×2）
```
[import] layers before: []
[import-kml] status=success
[import] layers after KML: ['demo_track', 'Polylines']
[import-parcels] status=success
[import] layers after parcels: ['demo_track', 'Polylines', 'demo_parcels']
[kml-gdb] fcs: ["Placemarks"]
```

### discover（gdb 兩層走訪）
```
[discover] track FC: ...\demo_track.gdb\Placemarks\Polylines
```

### buffer（橋接兩段式，10000 meter）
```
[buffer] plan HTTP=200 digest=f6b08405d09e32f4 risk=info reasons=[]
[buffer] execute HTTP=200 run_id=41d75dc0-8372-40a8-adc4-1c16d6d866a9 accepted
[buffer] run 41d75dc0-... -> succeeded events=['RunAccepted','RunStarted','Progress','Result','RunFinished']
```
審計勾稽（`bridge_audit.log` 同 digest 兩筆）：
```json
{"at":"2026-10-22T18:27:06Z","event":"plan","digest":"f6b08405d09e32f4...","risk_level":"info","rules_version":"1.1","rules_sha256":"4e201214a035a723"}
{"at":"2026-10-22T18:27:06Z","event":"execute","run_id":"41d75dc0-...","approved_by":"cadastral-demo-2026-10-23","digest":"f6b08405d09e32f4...","risk_level":"info","rules_version":"1.1","rules_sha256":"4e201214a035a723"}
```

### intersect（MCP add_layer buffer ＋ intersection）
```
[add-buffer-layer] status=success
[intersection] status=success
[intersect] output exists: True
```

### verify（獨立 Py2.7 複核，6/6 PASS）
```
[verify] intersection: count=3 sr=TWD_1997_TM_Taiwan(Projected) wkid=3826
[verify]   parcel 1-1 reg=10000.0 area=10000.000 m2
[verify]   parcel 1-2 reg=10000.0 area=10000.000 m2
[verify]   parcel 1-3 reg=10000.0 area=10000.000 m2
[verify] buffer: count=1 extent=[120.8777, 22.5487, 121.0893, 22.7343]
[verify] PASS intersection count == 3 / far parcel 9-9 excluded / SR is Projected /
         SR wkid == 3826 / each area within 0.5% of 10000 m2 / buffer dissolved to 1 polygon
```
精確面積 `10000.00000000291 m²`（IEEE754 浮點尾差）。buffer 產出為 WGS84（軌道 FC 的 CRS，10km 測地緩衝）；intersection 輸出回到 3826，面積可實務解讀。

## 4. 途中發現並修復的兩個產品 bug（本輪最大增量）

### 4.1 risk.py v1.1：地理資料庫內 FC 被誤升 danger

- 現象：buffer plan 對 `...\demo_track.gdb\Placemarks\Polylines` 回 `risk=danger`，理由「輸入圖層檔案不存在或尚未暫存至工作區」。
- 根因：`risk.py` 用 `os.path.exists` 判輸入存在性——它對**庫根目錄**為 True、對**庫內要素類**恆為 False（`arcpy.Exists` 兩者皆真）。凡走 KML 匯入（產物就是 gdb 內 FC）再接 buffer 的使用者都會撞上。
- 修復（`gui-redesign/bridge/risk.py`）：新增 `_input_layer_missing()`——庫內路徑只驗庫根，FC 級存在性交回執行期 arcpy（worker 的 Buffer_analysis 把關，缺 FC 即 `ARCPY_EXECUTION_ERROR`，不會靜默放行）；庫根缺失一樣升 danger。規則語義變更如實反映在版本與指紋：`RISK_RULES_VERSION` 1.0→**1.1**，指紋 basis 新增 `input_missing:library_root_only`（sha `aa2a0164…`→`4e201214…`），歷史審計記錄仍可重現。
- 測試：`tests/test_bridge_risk.py` 18 passed（原 14＋新增 4：gdb FC 不誤報／庫根缺失仍 danger／.mdb＋斜杠混寫／庫根本身放行）。

### 4.2 mxd 儲存污染：saveACopy 到暫存目錄 → dataSource 全壞

- 現象：intersection 報 `ERROR 000732`，dataSource 是 `C:\Users\Tong\Desktop\Project 2\Desktop\Project 2\Desktop\Project 2\ArcGIS自動化操控\...` 這種路徑重複形態。
- 根因：產品三處保存點（`script_confirm_commit.py`、`arcpy_legacy_adapter.py`、`arcpy_pro_adapter.py`）都是 `saveACopy(暫存目錄)` 再 rename 回原位。ArcMap 在 saveACopy 時按**暫存檔位置**重算相對路徑，rename 回原位後所有圖層 dataSource 被污染成 `..\..\..\..\Desktop\Project 2\...` 形態，且每輪開+存再累加一層。後續 GP action 走 `ListLayers→dataSource` 即 000732。
- 對照實驗（真機 Py2.7，`.tmp/cadastre-demo/relpath_experiment.py`）：A 組現狀一輪往返即污染；B 組 saveACopy 前 `mxd.relativePaths = False`，dataSource 完全正確。
- 關鍵憑證：`tests/realmachine_*.py` 七處驗收腳本**早已一律** `relativePaths=False`——所以審計測試全綠、產品路徑卻在腐化。修復把這個已知做法補進產品：
  - `arcmap_mcp_server/script_confirm_commit.py`（模板，開檔後即設）；
  - `src/arcgis_automation/adapters/arcpy_legacy_adapter.py`（saveACopy 前）；
  - `src/arcgis_automation/adapters/arcpy_pro_adapter.py`（同上；⚠️ 本機無 Pro 授權，僅 mock 單測覆蓋、尚未真機驗證——已在註解明示）。
  - `ensure_pro_aprx_path`（新建空白專案直存最終路徑）無此问题，未改。
- 測試：`test_scripts.py` 新增生成碼斷言、legacy/pro adapter 各新增 mock 斷言（保存前 relativePaths 必須為 False）。依 300 行上限拆分後：`tests/test_arcpy_legacy_adapter_commit_recovery.py`（legacy 斷言）與 `tests/test_arcpy_pro_adapter_commit_save.py`（pro 斷言）為新宿主的兩個產品文件壓回 299/300 行；相關七檔合跑 75 passed。
- 附帶清潔：`test_assets/blank_seed.mxd` 內含 10 月舊測試遺留的兩個壞圖層（TRACE_~1／audit_points_ascii，dataSource 同為污染相對路徑），已移除並設 `relativePaths=False`；重開驗證 0 圖層。

### 4.3 過程中排掉的兩個偽 defect

- 橋接「舊代码應答」：重啟橋接後 plan 仍回 v1.0——實為上一會話的舊橋接行程沒被 TaskStop 殺乾淨，兩個傾聽者競爭 8765。殺掉孤兒行程、單一實例後恢復。（教訓：重啟服務後要驗證「版本/指紋」而不只 health 200。）
- KMLToLayer 輸出路徑：適配器路徑寫 `_kml_converted/`，MCP 路徑寫 workspace 直下；run_demo.py 的 import 探針已改探 MCP 位置（FC 定位以 discover 為準）。

## 5. 證據與檔案

- 示範腳本：`.tmp/cadastre-demo/run_demo.py`（prep/import/discover/buffer/intersect/verify 六 phases；.tmp 不受 300 行上限掃描）。
- 對照實驗：`.tmp/cadastre-demo/relpath_experiment.py`；清潔腳本：`.tmp/cadastre-demo/clean_blank_seed.py`。
- 複核明細：`.tmp/cadastre-demo/verify.json`（6/6 PASS＋raw）。
- 審計：`gui-redesign/bridge/bridge_audit.log` digest `f6b08405…` plan/execute 兩筆。
- 產出（workspace，皆 demo_ 前綴）：`demo_track.kml`、`demo_track.gdb\Placemarks\Polylines`、`demo_parcels.shp`、`demo_buffer_10km.shp`、`demo_parcels_10km.shp`、`demo_seed.mxd`。

## 6. 限制與後續

- 本示範用地籍為自造 .shp；真實地籍多為 .mdb/.gdb FC（存在性與欄位語意相同，匯入路徑 mdb1/mcp1 已真機驗證 6/6），實務前建議先跑 `preflight_cadastral.py check <路徑>` 做格式/CRS/欄位體檢。
- 面積口徑：投影系下 `SHAPE.area` 為平方公尺；WGS84 下為平方度（無實務意義）——地籍與軌道 CRS 不一致時，交集產出會落在輸入之一的 CRS 上（本示範為 3826），實務上應確認最終輸出 CRS 再解讀面積。
- EXE 全鏈的 LLM 規劃段仍受上游通道故障影響（NOT_RUN，見 full-flow-verification-2026-10-21.md）；本檔的 MCP/橋接兩段式鏈條不經過 LLM 段，不受影響。

## 7. 全量迴歸與 EXE 重建（修復後）

`pytest tests/`：**1039 passed / 4 skipped / 0 failed（170.11s）**——含 dist_exe_smoke 冒煙護欄在 EXE 二度重建後轉綠（詳 `deliverables/gstack/exe-rebuild-acceptance-2026-10-23.md`）。

- 兩顆 EXE 已於 2026-10-23 以含本輪修復的現碼多次重建（PyInstaller 日誌記載 `arcpy_legacy_adapter.py changed`／`arcpy_adapter_utils.py changed`／`structured_logger.py changed` 觸發 PYZ 重建，修復確進 bundle）；冒煙 8 passed。
- **LLM 段當日下午已全鏈跑通**：使用者提供之測試檔有兩個較新模型（`agnes-2.5-flash`／`agnes-3.0-flash`）可用（`agnes-2.0-flash` 仍 500/429）；以 2.5-flash 跑 EXE 全鏈 ALL GREEN exit 0（提交 revision 9、Py2.7 獨立複核圖層確落 mxd）。途中另修兩個真 bug（`disk_available_layers` 恆空、cp950 emoji 崩潰）與一個測試飄動，詳验收報告 §5。
