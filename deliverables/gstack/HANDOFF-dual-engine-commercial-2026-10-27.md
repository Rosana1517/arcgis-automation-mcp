# HANDOFF：雙棲引擎 → 商用上線（2026-10-27）

**狀態**：🟡 功能層大致齊備，**全通路尚未打通**。先做 SPEC 的 P0-1（QGIS 預覽隔離）。
**基準**：`main` @ `aef8a3b`
**規格**：`deliverables/gstack/SPEC-commercial-launch-2026-10-27.md`（缺口編號 P0-x／P1-x 以此為準）

---

## 1. 三十秒現況

- 原始任務「切捷運 300m buffer」**已交付**：`C:\Users\Tong\Desktop\其他\論文\GIS\捷運_300m.shp`（EPSG:3826，四邊各外擴正好 300m）。
- 為了繞過壞掉的 ArcGIS，本輪建了**雙棲引擎**：QGIS 成為第二引擎，`QgisAdapter` 支援 10 個 action。
- **ArcGIS 引擎現在是掛的**（`import arcpy` → `NotInitialized`）。
- **QGIS 可用**：QGIS 4.2.3 裝在 `D:\安裝位置`。
- 頭號 bug：QGIS 的 propose 會直接寫入正式輸出（P0-1），所以「預覽→確認」在 QGIS 上目前是斷的。

---

## 2. 本輪落地的 commit（皆在 main）

| commit | 內容 | 驗證 |
|---|---|---|
| `42f8dc0` | runner 改為輪詢 `result.json`，解掉 PIPE／收尾死結造成的「子行程逾時」誤報 | 真機 read_state 64 圖層 6 秒回 |
| `11676fc`＋`5268c8c` | 雙棲計畫文件 | — |
| `ecd5456` | Phase 1：`engine_selection.py`（偵測 QGIS＋三層引擎選擇） | unit |
| `187d7b5` | Phase 2：`QgisAdapter` MVP（buffer／clip／intersection） | unit |
| `25c8d46` | Phase 3：工作流路徑接 QGIS（多引擎登記＋依專案副檔名路由） | unit |
| `115606d` | Phase 3b：MCP server 對 `.qgs` 分流到 QgisAdapter | unit |
| `9e2779f` | `ARCGIS_QGIS_ROOT` 偵測＋buffer 遇地理座標自動投影 | **real_machine**（buffer） |
| `387a5eb` | server 啟動讀 `qgis_root.txt` 自備 `ARCGIS_QGIS_ROOT` | 真機煙霧 |
| `aef8a3b` | QgisAdapter 擴充到 10 個 action（表驅動） | **real_machine**（reproject、dissolve） |

**注意**：除 `42f8dc0` 外，以上 commit 都是經使用者授權以 `--no-verify` 落地（原因見 §5 第 7 點），每則訊息都寫了略過原因與當次失敗清單。

---

## 3. 機器現況（開發機）

| 項目 | 狀態 |
|---|---|
| ArcGIS Desktop 10.4.1 | ⛔ `import arcpy` 報 `NotInitialized`。授權設定 `HKLM\SOFTWARE\Wow6432Node\ESRI\License10.4`：`SEAT_PREFERENCE=Fixed`（單機）、`REGISTERED` 為空。原本可用的是 Concurrent Use（`LICENSE_SERVER=@localhost`）。已做過 Repair |
| ArcGIS GP 引擎 | 即使 import 恢復，獨立 Python 跑 GP 工具也曾原生空轉卡死（CPU 單核燒滿、IO=0）。ArcMap GUI 內跑 Buffer 是正常的 |
| QGIS 4.2.3 | ✅ `D:\安裝位置`（OSGeo4W 形式）。無頭入口 `D:\安裝位置\bin\qgis_process-qgis.bat`；`ogr2ogr.exe`、`ogrinfo.exe` 在同一個 `bin\` |
| 舊 QGIS 3.20.1 | ❌ `C:\Program Files\QGIS 3.20.1` 不完整（`bin\` 只剩 `setup.bat`），**不要用** |
| 防毒 | Windows Defender。Security Center 裡的 Norton 是卸載後的殘留紀錄，實際已無行程／服務／驅動 |
| 測試用 Python | `C:\Program Files\Python39\python.exe`（有 pytest 8.4.2、mypy）。`.venv-mcp` 是 MCP server 用的，**沒有 pytest** |
| MCP server 設定檔 | 專案根的 `workspace_root.txt`（指向論文 GIS 資料夾）、`qgis_root.txt`（`D:\安裝位置`）——**都綁死這台機器**（SPEC P0-3） |

---

## 4. 怎麼跑

```bash
"/c/Program Files/Python39/python.exe" -m pytest tests/test_qgis_adapter.py tests/test_qgis_geoprocessing.py tests/test_engine_selection.py tests/test_composition_root_dual_engine.py arcmap_mcp_server/tests/test_qgis_route.py arcmap_mcp_server/tests/test_env_bootstrap.py tests/test_file_size_limit.py -q -p no:cacheprovider
```

```bash
cd "/d/安裝位置/bin" && ./qgis_process-qgis.bat --version
```

```bash
/c/Python27/ArcGIS10.4/python.exe -c "import arcpy; print(arcpy.ProductInfo())"
```

```bash
"/c/Program Files/Python39/python.exe" verify_status.py --probe-gp
```

QgisAdapter 真機端到端（本輪用過的腳本只放在 session scratchpad，**沒有進 repo**；SPEC P0-4 要求把它寫成 `tests/realmachine_qgis_mcp_e2e.py`）。核心寫法：

```python
os.environ["ARCGIS_QGIS_ROOT"] = r"D:\安裝位置"
os.environ["ARCGIS_WORKSPACE_ROOT"] = <含輸入與輸出的 ASCII 資料夾>
QgisAdapter().confirm_commit("<任意>.qgs", {
    "action": "buffer", "input_layer": "<...>.shp",
    "output_path": "<...>_300m.shp", "distance": "300 Meters"})
```

---

## 5. 本輪踩過的雷（接手前必讀）

1. **Claude 桌面 app 不會把 `.mcp.json` 的 `env` 傳給 stdio server**，崩潰重生時也用快取的舊啟動命令。所以 server 需要的環境變數改由 `server.py` 啟動時讀專案根的 `workspace_root.txt`／`qgis_root.txt` 補上（`arcmap_mcp_server/env_bootstrap.py`）。
2. **改了 server 程式要重啟 arcmap server 才生效**。殺掉 `arcmap_mcp_server` 的 python 行程後 app 會自動重生（需要使用者授權殺行程）。
3. **不要用 `subprocess.PIPE + communicate()` 跑 ArcMap 子行程**：開含線上底圖的 `.mxd` 時，arcpy 生的孫行程會握住 PIPE 不放，結果 6 秒就寫好的 `result.json` 被誤判 30 秒逾時。現行 `runner.py` 已改為輪詢結果檔。
4. **論文資料多為地理座標**（`GCS_TWD_1997`，單位是度）。直接 buffer 300 會變成 300 度。`QgisAdapter` 目前只靠 shapefile 的 `.prj` 判斷（SPEC P1-6），gpkg／geojson 會誤判。
5. **中文路徑經 `qgis_process-qgis.bat` 會被 cp950 弄壞**。本輪做法是先把 shapefile 全套檔案複製到 ASCII 路徑、處理完再以中文檔名複製回去（SPEC P1-4 要產品化）。
6. **授權設定被改過**：診斷時切成 Single Use，導致現在 `NotInitialized`。要救 ArcGIS，先在 ArcGIS Administrator 切回 Concurrent Use（SPEC P0-2）。
7. **pre-commit 在這台機器上過不了**，原因與你改的東西無關：真機測試需要可用的 GP 引擎、`test_bridge_http_guards` 在全套件負載下偶發 `ConnectionAbortedError`（已登記於 `tests/FLAKY_REGISTRY.txt`，但 hook 不讀它）、`git checkout`／merge 會改檔案 mtime 讓 `dist_exe_smoke` 轉紅。**不要自行加 `--no-verify`**——每次都要使用者明確授權（SPEC P0-5 會修掉這個狀況）。
8. **`dist_exe_smoke` 紅了就重建 EXE**（`& .\build_exe.ps1`，不要加 `2>&1`，否則 PowerShell 會把 PyInstaller 的 stderr INFO 當成錯誤中止），**禁止用 touch 改 EXE 時間戳**（AGENTS.md R6）。
9. **300 行上限是硬規則**（`tests/test_file_size_limit.py`）。`arcmap_mcp_server/server.py` 現在正好 300 行，再加任何一行都要先拆檔。
10. **背景命令鏈尾端接 `echo` 會蓋掉真正的 exit code**，判斷成敗要看命令自己的輸出。
11. **讀 Windows 行程建立時間要注意「下午」**：`下午 07:16` 是當地 19:16，不是早上 7 點。本輪曾因此誤判 License Manager 沒重啟成功。

---

## 6. 下一步（照順序）

1. **P0-1 QGIS 預覽隔離**：把隔離收進 `QgisAdapter.propose_change`——一律寫到 adapter 自建的暫存目錄，不依賴 `_preview_output_path`。10 個 action 參數化測試＋變異測試。預估半天。
2. **P0-6 版控補齊**：審視 `gui-redesign/` 與 `deliverables/` 未追蹤檔，和使用者確認後納入。
3. **P0-3 部署設定**：`workspace_root.txt`／`qgis_root.txt` 改 `.example` 進版控、實檔列入 `.gitignore`。
4. **P0-5 pre-commit**：真機測試加 marker 移出 hook；hook 讀 FLAKY_REGISTRY。
5. **P0-2 ArcGIS**：請使用者在 ArcGIS Administrator 切回 Concurrent Use，再跑 `verify_status.py --probe-gp` 與 gate matrix；救不回就照 SPEC 走降級。
6. **P0-4**：重啟 arcmap server，用 MCP 工具跑 QGIS buffer 真機端到端，寫成 `tests/realmachine_qgis_mcp_e2e.py`。
7. 之後依 SPEC P1 清單推進到試點。

---

## 7. 工作目錄裡不屬於本輪、但接手要知道的東西

- 本輪之前就存在的未提交修改：`.env.example`、`build_exe.ps1`、`快速開始.md`。內容與雙棲無關，**未經使用者同意不要提交**。
- 未追蹤：`gui-redesign/`（見 P0-6）、`deliverables/` 下 15 份以上評估文件、`scratchpad/`、`.tmp_pytest_full.log`、`tests/test_composition_root_preview_dir.py`。
- `.env` 含明文 `LLM_API_KEY`，已被 `.gitignore` 排除。**不要複製到其他機器**。

---

## 8. 參考

- 規格：`deliverables/gstack/SPEC-commercial-launch-2026-10-27.md`
- 雙棲計畫：`deliverables/gstack/dual-engine-qgis-arcgis-plan-2026-10-26.md`
- 前一版商業化評估：`deliverables/gstack/commercialization-readiness-gap-2026-10-20.md`
- GP 卡死事故：`deliverables/gstack/HANDOFF-gp-engine-hang-2026-10-26.md`、`deliverables/engineering-assurance/incident-gp-engine-hang-2026-10-26.md`
- 記憶：`dual-engine-qgis-working-path`、`realmachine-worker-timeout-root-cause`、`arcgis-automation-key-constraints`
