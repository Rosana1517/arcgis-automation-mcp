# 雙棲引擎（QGIS + ArcGIS）架構與分階段計畫

- 日期：2026-10-26
- 狀態：計畫（待定案）
- 範圍：讓本專案的 MCP bridge 同時支援 ArcGIS（arcpy）與 QGIS（GDAL / qgis_process / PyQGIS），ArcGIS 既有功能不動。

---

## 1. 背景與動機

2026-10-26 真機排查確認：本機 ArcGIS 10.4.1 的**獨立 Python GP 引擎冷啟動卡在原生 C/COM 無限迴圈**（CPU 單核燒滿、IO=0、無子行程），`import arcpy` 與 `arcpy.mapping`（read_state）正常，但任何 geoprocessing 工具（含 `in_memory CreateFeatureclass`）無限卡。已排除：授權（`CheckProduct=Available`）、防毒（Norton 已卸載無殘留、Defender 由空轉特徵排除）、浮動/單機授權切換、License Manager 重啟、64 位元背景 GP（未安裝）。結論為機器層 ArcGIS 元件損毀，需 Repair/重裝。

這暴露了單一引擎（arcpy）的脆弱：授權子系統與 GP 引擎是揮發性的外部相依。引入 QGIS（開源、零 FlexNet 授權、GDAL 為運算核心）作為**第二引擎**，可在 ArcGIS 不可用時仍完成資料類地理處理，並作為長期去風險方向。目標是「雙棲」：依環境/專案自動選擇引擎，而非二選一取代。

相關：`deliverables/engineering-assurance/incident-gp-engine-hang-2026-10-26.md`、`reset_gp_engine.py`、記憶 `realmachine-worker-timeout-root-cause`。

## 2. 現狀架構（本來就多引擎）

- `src/arcgis_automation/adapters/protocol.py`：`GISAdapter` 契約僅 3 方法——`read_state(project_path)`、`propose_change(project_path, change_spec, preview_path)`、`confirm_commit(project_path, change_spec)`。引擎無關。
- `src/arcgis_automation/engine_router.py`：`detect_environment()` 掃描候選直譯器並探測，回傳 `ADAPTER_ARCPY_LEGACY` 或 `ADAPTER_ARCPY_PRO`。
- `src/arcgis_automation/adapters/`：`arcpy_legacy_*`（ArcMap，23 個 action）、`arcpy_pro_*`（Pro，7+ action）。
- `change_spec` 契約：action 名稱＋參數為三方契約（legacy / pro / plan prompt），由 `tests/test_supported_actions_contract.py` 綁定；`read_state` 回報 `supported_actions`，prompt 以該清單為準。
- **重點重複**：`arcmap_mcp_server/{server.py, scripts.py, script_actions.py, runner.py, runner_template.py}` 另有一條「產 arcpy 程式碼字串 → 丟 ArcMap Python 2.7 子行程執行」的路徑，MCP tools（read_state/propose_change/confirm_commit）走這條，**與 adapter 層平行**。雙棲整併時需處理。

→ 「加第三個引擎」是既有設計的自然延伸，ArcGIS 側 0 改動。

## 3. 目標

單一 MCP bridge、單一 change_spec 契約，依環境/專案在 **arcpy_legacy / arcpy_pro / qgis** 間選擇引擎；QGIS 以 GDAL/qgis_process 為運算核心，零授權、不受 GP 引擎卡死影響。資料成果（shp/gpkg/kml/geojson/PDF）兩棲互通。

## 4. 設計

### 4.1 引擎選擇（三層優先序）
1. **明確指定**：MCP 工具參數 / `change_spec.engine` / 環境變數 `ARCGIS_ENGINE=qgis|arcpy_legacy|arcpy_pro`。
2. **依專案副檔名**：`.mxd` → arcpy；`.qgs`/`.qgz` → qgis（使用者開什麼就用什麼，最自然）。
3. **自動偵測已安裝引擎**：兩者皆在 → 依設定偏好（`ARCGIS_ENGINE_PREFERENCE`）；皆無 → 明確報錯（維持現有 fail-closed，不靜默預設）。

### 4.2 契約不變、能力各報各的
- `change_spec`（action 名稱＋參數）三引擎共用一套；各 adapter 各自實作。
- 能力差異沿用現成機制：`read_state → supported_actions`。QGIS adapter 回報自己的清單；ArcGIS 專有 action（`.mxd` 版面元素 `set_legend`/`set_north_arrow`/`set_scale_bar`）不在 QGIS 清單 → prompt/GUI 自然不產生。
- 需擴充 `test_supported_actions_contract.py`：納入 QGIS adapter 的 `_SUPPORTED_ACTIONS`，確保 prompt 覆蓋所有引擎的 action。

### 4.3 專案格式
- `.mxd`（ArcMap 專有二進位）↔ `.qgs`/`.qgz`（QGIS XML）**不互轉**，不在範圍。工具依專案型別選引擎。
- 「資料層」shp/gpkg/kml/geojson 兩棲皆可讀寫（GDAL/OGR 與 arcpy 都支援）→ 成果天然互通。

### 4.4 MCP tools 統一走 adapter（整併重複）
將 `arcmap_mcp_server` 的 read_state/propose_change/confirm_commit 從「arcpy codegen + runner 子行程」改為**統一 dispatch 到 adapter 層**，QGIS 才能用同一組 MCP 工具無縫插入，並消除平行重複。arcpy 側的 codegen/runner 可收斂為 legacy adapter 的內部實作細節。

### 4.5 QGIS 後端選型（Phase 0 定案）
- **GeoPandas/Shapely/Fiona + GDAL**：最輕、純 Py3、易測，適合資料類 GP（buffer/clip/intersection/欄位）。
- **`qgis_process` CLI**：用 QGIS 原生 processing 演算法，涵蓋廣，無頭可跑。
- **PyQGIS（QGIS 內嵌 Python）**：最完整（符號、Print Layout、.qgs 專案），但最重、需 QGIS 執行環境。
- 建議：資料類走 GDAL/GeoPandas；專案/版面/符號走 PyQGIS 或 `qgis_process`。

## 5. Action → QGIS 對應

| arcpy action | QGIS / GDAL 對應 |
|---|---|
| buffer | `native:buffer` 或 GeoPandas `.buffer()` |
| clip | `native:clip` / `ogr2ogr -clipsrc` |
| intersection | `native:intersection` |
| polygon_to_point | `native:centroids` / `native:pointonsurface` |
| kml_export | `ogr2ogr` → KML |
| create_feature_class | OGR 建層 / processing |
| add_field / calculate_field | OGR / `native:fieldcalculator` |
| export_to_excel | pandas / openpyxl |
| add_layer | 加入 .qgs 專案（PyQGIS `QgsProject`） |
| export_layout | `QgsLayoutExporter`（PDF/PNG） |
| set_symbology / set_label | `QgsSymbol` / labeling（PyQGIS） |
| set_legend / set_north_arrow / set_scale_bar | QGIS Print Layout 元素（PyQGIS） |
| definition_query | layer subset string / SQL where |
| calibrate_raster | GDAL georeference（gdal_translate/gdalwarp GCP） |

## 6. 分階段計畫與工量

| 階段 | 內容 | 工量 |
|---|---|---|
| **Phase 0** | 乾淨重裝 QGIS（本機安裝疑似不完整）、後端選型定案 | 0.5 天 |
| **Phase 1** | `engine_router` 加 QGIS 偵測＋`ADAPTER_QGIS` 常數＋副檔名/override 引擎選擇；composition_root 接線；ArcGIS 照舊 | 1–2 天 |
| **Phase 2** | QGIS adapter MVP：buffer/clip/intersection/polygon_to_point/建檔/欄位/kml/add_layer（GDAL/qgis_process）→ 資料類操作達成雙棲 | 2–3 天 |
| **Phase 3** | MCP tools 統一走 adapter，拔掉 arcpy codegen 平行路徑 | 2–3 天 |
| **Phase 4** | QGIS 專案/版面對等：`.qgs` read_state、export_layout、符號/標註/版面元素（PyQGIS） | 2–4 天 |
| **Phase 5** | 跨引擎驗收測試＋能力矩陣＋prompt 接線＋supported-actions 契約擴充 | 2–4 天 |

- **雙棲 MVP（資料操作、兩引擎、副檔名路由）**：約 **1.5–2 週**
- **完整對等**：約 **3–5 週**
- ArcGIS 側改動：**0**（Phase 3 的整併屬重構，不改行為）

## 7. 風險與需決策項

- **R-1 QGIS 版本/安裝**：本機 QGIS 3.20.1 `bin\` 僅餘 `setup.bat`，疑似不完整 → 需乾淨重裝才能動工。
- **R-2 後端一致性**：GDAL vs PyQGIS 在座標系處理、欄位型別、幾何修復上行為不同 → 需驗收測試固定行為。
- **決策 D-1**：引擎偏好政策（兩者皆裝時的預設）。
- **決策 D-2**：QGIS 專案模型——是否支援 `.qgs` 讀寫，或 QGIS 側只做「資料成果」不碰專案檔（MVP 可先只做資料）。
- **決策 D-3**：符號/版面對等深度（完整 round-trip 很貴；可先只支援匯出）。

## 8. 不在範圍

- `.mxd ↔ .qgs` 專案互轉。
- 兩引擎符號設定的完整 round-trip。
- 修復本機 ArcGIS GP 引擎（屬機器層，另見事故文件）。

## 9. 驗收（對齊 verdict hygiene）

- 每個 action 在 QGIS 側需有**真機驗證**（實際跑出成果檔），不得只憑單元測試宣稱完成。
- 狀態宣稱綁定三件套（取證時間＋命令＋原始輸出）；跨引擎測試產出帶時間戳快照。
- `dist_exe_smoke`、`test_file_size_limit`（300 行上限）等既有護欄維持綠燈。

## 10. 立即可做的橋接（與本計畫相容）

在全套雙棲完成前，可先做 **Hybrid**：ArcGIS adapter 內把會卡死的 geoprocessing（buffer/clip/create_fc）改用 GDAL/GeoPandas 運算，算完再用**能動的** `arcpy.mapping` 寫回 `.mxd`。此舉保留 `.mxd` 交付、繞過 GP 引擎卡死，且所用 GDAL 運算與 Phase 2 的 QGIS adapter 可共用，約 2–4 天，是雙棲路線的前段子集。
