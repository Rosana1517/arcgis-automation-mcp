# B2 二次驗收：EXE 以含兩項修復的現碼重建＋真機非 LLM 全鏈通過

- 日期：2026-10-23（真機 ArcMap 10.4.1；建置機 Py3.9.6＋PyInstaller 6.22.2）
- 背景：2026-10-23 凌晨的示範鏈（`deliverables/gstack/cadastral-10km-demo-2026-10-23.md`）修掉兩個產品 bug——`risk.py` v1.1（庫內 FC 誤升 danger）與 `saveACopy` 相對路徑污染（MCP 模板＋legacy/pro 兩適配器）。這些源碼都會進 EXE bundle，故 10-21 的兩顆 EXE 已過期，`test_dist_exe_smoke` 新舊度護欄如實報紅（2 failed）。本檔記錄重建與重驗。
- 結論：**兩顆 EXE 已以含修復的現碼重建；真機非 LLM 段（授權→環境→GP 健檢）全鏈通過；LLM 段當日一度仍 NOT_RUN（外部通道 500/429），已於同日下午換用新模型全鏈跑通（見 §5）。**

## 1. 重建

- 指令（對齊 10-21 形態）：`$env:PATH="C:\Program Files\Python39;$env:PATH"; & .\build_exe.ps1`
- 歷時 1m31s，exit 0。PyInstaller 日誌明確記載 `Building because ...\src\arcgis_automation\adapters\arcpy_legacy_adapter.py changed`——今日修復確實進入 PYZ/bundle，非快取舊產物。
- 產物：

| 檔案 | 位元組 | 時間戳 |
|---|---|---|
| `dist/arcgis_automation_smoke_test_cli.exe` | 29,252,005 | 2026-10-23 02:55 |
| `dist/arcgis_automation_smoke_test_gui.exe` | 32,179,727 | 2026-10-23 02:54 |

（10-21 舊產物分別為 29,222,294／32,148,713 位元組、10-21 20:20。）

### 1.1 建置環境的一個坑（本次新抓）
- 第一次嘗試以 `& .\build_exe.ps1 2>&1 | Select-Object -Last 30` 背景執行，**3 秒暴斃**：腳本內 `$ErrorActionPreference="Stop"` 遇上 PyInstaller 往 stderr 寫的 INFO 橫幅，PowerShell 拋 `NativeCommandError` 直接終止腳本。不加管道、直跑即正常（與 10-21 成功形態一致）。教訓：非互動/背景環境建置時，不要用 `2>&1` 管道合併原生命令的 stderr。

### 1.2 種子 mxd 補齊（warning 轉正）
- `build_exe.ps1:100-106` 期望 `src/arcgis_automation/adapters/assets/blank_seed.mxd`（版控外、EULA 要求打包者自建），缺失只警告不擋建置——先後兩次建置都只吃到警告，EXE 的「專案檔不存在時自動建立空白 .mxd」功能不可用。
- 本次把已清潔的 `test_assets/blank_seed.mxd`（今日 02:21 移除兩個污染圖層、relativePaths=False、重開 0 圖層）複製到該路徑。其內容指紋（`mich3483` 使用者 profile 的 `.style`／`Normal.mxt`）證明是用戶在自己授權的 ArcMap 上 File > New 存的空白圖，符合 `build_exe.ps1` 註釋的 EULA 合规形態。重建後的 bundle 含此種子。

## 2. 冒煙護欄（機械把關）

`pytest tests/test_dist_exe_smoke.py -q` → **8 passed**（此前 2 failed：新舊度護欄對兩顆 EXE 報紅，現隨重建轉綠）。覆蓋：存在性、新於全部 bundle 源碼、PE/MZ 完整性、CLI 可啟動、bundle 源碼走查覆蓋進入點。

## 3. 真機全鏈（新 EXE，模擬「搬到另一台機器」）

佈置（複刻 10-21 形態，`.tmp/cadastre-demo/setup_b2_accept.py`）：EXE＋`license.key`＋`license-secret.key` 三件套複製到獨立 ASCII 目錄 `%TEMP%\b2_accept_20261023\`（授權碼以隨機 secret 對本機 MachineGuid 現算並自校驗通過）；LLM 設定以程序環境變數注入（不在磁碟放明文金鑰）；`ARCGIS_RUN_STORE`／`ARCGIS_WORKSPACE_ROOT` 指向該目錄。

指令：
```
arcgis_automation_smoke_test_cli.exe <dir>\project.mxd --text "請把 trace_points3.shp 加入目前地圖" --approve
```

逐段結果（`.tmp/b2_accept_20261023/run.log`）：

| 段 | 結果 | 證據 |
|---|---|---|
| 授權驗證 | **PASS** | `授權驗證通過：license.key`——frozen secret 的「exe 同目錄」候選路徑在交付形狀下實証可用 |
| 環境偵測 | **PASS** | `adapter_used=arcpy_legacy` |
| GP 引擎健康檢查 | **PASS** | `GP 健康檢查通過`——Py2.7 worker 鏈在新 bundle（含今日修復）下端到端可用 |
| LLM 需求分析 | **NOT_RUN** | 外部通道故障：重試 1/3 得 HTTP 500 `get_channel_failed`、重試 2/3 與最終得 HTTP 429 免費層限流（request id `20261022185804…`）——與 10-21 同一外部依賴故障，非產品缺陷 |

同日 02:50 另以最小探針（`.tmp/cadastre-demo/llm_probe.py`，直接打 `/v1/chat/completions`）復探：仍 HTTP 500 `get_channel_failed`。**通道未恢復，LLM 段不得記 PASS。**

## 4. 對交付判定的影響

- EXE 不再落後源碼（59→0 的差距在今天修復後曾拉開，現重建歸零）；護欄轉綠。
- 交付形狀（三件套同目錄）再次真機驗證可用。
- **遺留不變**：LLM 規劃段（外部通道）、隔離第二台機器、乾淨環境安裝、試點客戶驗收——後三項需客戶配合，非工程工時可解。

## 5. 下午續：用戶提供新 LLM 測試檔 → LLM 段全鏈跑通＋又修兩個真 bug

### 5.1 通道復探與模型切換（使用者提供的 `LLM測試.txt`，金鑰僅進行程環境變數、不落盤不列印）

- 探針（`.tmp/cadastre-demo/llm_probe_v2.py`／`v3.py`）：`agnes-2.0-flash` 仍 HTTP 500 `get_channel_failed`；檔內兩個較新模型 **`agnes-2.5-flash`（1.8s）與 `agnes-3.0-flash`（30.5s）皆 HTTP 200 且回傳可解析 JSON**。**卡的是舊模型，不是帳號/key。**
- 管線就緒度 A/B（貼近產品实际用法的 JSON 規劃請求）：兩模型皆給出合法 steps；3.0-flash 動作詞更準（用 `export_layout`），2.5-flash 快一個數量級。

### 5.2 全鏈重跑暴露的真 bug 一：`disk_available_layers` 恆空

- 換模型重跑 EXE 全鏈：LLM 分析、規劃都通，但**規劃出 0 步驟**——模型看到 state 裡 `disk_available_layers: []` 保守不動。
- 根因（`arcpy_adapter_utils.py:find_layer_assets`）：`read_state` 傳的是 **.mxd 專案檔路徑**，函式開頭 `os.path.isdir(檔案)` 恆 False → 永遠回空；且即使傳目錄也只認 `.lyr/.lyrx`，而 `add_layer` 實際接受 `.shp/.kml/.kmz`。**欄位名與用途完全脫節，且舊測試把「檔案路徑回空」當正確行為固化著。**
- 修復：傳專案檔時改掃父目錄；副檔名補上 `.shp/.kml/.kmz`（297 行，守住 300 上限）。測試更新：`test_find_layer_assets_includes_add_layer_formats`（五格式收錄、.txt/.dbf 排除）＋`test_find_layer_assets_accepts_project_file_path`（專案檔路徑→掃父目錄）。

### 5.3 真 bug 二：cp950 主控台遇 emoji 崩进程

- 修復一之後重跑：add_layer 預覽→人工批准→**提交成功 `{'success': True, 'revision_id': 8}`**；但彙總段 `StructuredLogger` 把含 🔵（SEV4 標記）的錯誤摘要印到 cp950 主控台，**`UnicodeEncodeError` 直接把流程炸掉**（commit 已成功、匯總猝死）。中文 Windows 使用者每次跑到彙總段都會崩。
- 修復（`structured_logger.py`）：主控台輸出編碼安全化——先以主控台編碼替身重試（中文保留、emoji 換掉），再不行退回純 ASCII 至少不崩；log 檔案端仍寫完整 UTF-8 原文。迴歸測試 `test_console_survives_unencodable_characters`（monkeypatch 忠實模擬 cp950 主控台）。

### 5.4 最終全鏈（第三次重建後，`agnes-2.5-flash`）

```
[模式] 真實 ArcGIS
授權驗證通過：license.key
=== 0. 環境偵測 === adapter_used=arcpy_legacy
=== 1. GP 引擎健康檢查 === GP 健康檢查通過
=== 1. LLM 分析需求 === spec: {'layers_needed': ['trace_points3.shp'], ...}
=== 3. read_state === disk_available_layers: ['...\b2_accept_20261023\trace_points3.shp']
=== 4. LLM 規劃 === 1 個步驟：[{'action': 'add_layer', 'layer': 'trace_points3.shp', 'data_path': '...'}]
=== 5. 執行 === 預覽完成 → 人工批准後提交完成：{'success': True, 'revision_id': 9}
=== ALL GREEN ===（exit 0）
```

- **Py2.7 獨立複核**：重開 `project.mxd`，圖層 `trace_points3` 確實在內、dataSource 為乾淨絕對路徑（相對路徑修復持續護航）。
- 需求措辭「只把…加入…，不要做其他操作」可避免模型自發追加 export 步驟；若模型自發規劃輸出到幻想路徑（如 `C:\output\map.pdf`），覆蓋護欄（output already exists）與工作區邊界護欄會先後攔下——護欄按設計工作，如實記 PARTIAL。
- LLM 設定（base/key/model）全部以程序環境變數注入，未寫入任何磁碟檔案；回應中未出現金鑰。

### 5.5 迴歸中抓到並修掉的測試飄動（非產品缺陷）

- 全量迴歸出現 `test_bridge_http_guards.py::test_oversized_body_is_413` 1 failed，隔離重跑又過——12 跑約 1 敗的負載相關飄動。
- 根因：護欄（`http_api.py:68-71`）對 >1MB body 在讀取前就 413 並關閉連線；客戶端 2MB 還沒送完就見到 `ConnectionResetError [WinError 10054]`（本機實測捕獲），而測試只認乾淨的 413。**產品行為正確**（size guard 標準做法），是測試對「拒絕」的兩種形態（413／提前斷線）只接受一種。
- 修復：兩種形態都算拒絕，但 200 仍必紅（`rejected and status in (None, 413)`）。修復後 12/12 全過。
