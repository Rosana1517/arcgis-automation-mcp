# 把核心流程打包成兩顆獨立 exe，方便搬到沒裝開發環境的機器（如另一台裝 ArcMap 10.4.1
# 的機器）上驗證核心流程。不是 v1 正式部署形態（見 real_flow_core.py 開頭說明）。
#
# 跑法：
#   powershell -ExecutionPolicy Bypass -File build_exe.ps1
#
# 產物：
#   dist\arcgis_automation_smoke_test_gui.exe  ← 對話框版，雙擊直接用，推薦給不熟命令列的人
#   dist\arcgis_automation_smoke_test_cli.exe  ← 命令列版，給熟命令列的人（console 互動輸入
#                                                中文字有 codepage 亂碼風險，已知限制，見 GUI 版說明）
# 搬到沒裝開發環境的機器上執行時，請在「目標機器上手動建立自己的 .env」
# （LLM_BASE_URL／LLM_API_KEY／LLM_MODEL 等），不要把開發機的 .env 複製過去
# ——那裡面是明文的 LLM API 金鑰。相關警告邏輯見 generate_mcp_config.py。

param(
  [string]$GuiName = "arcgis_automation_smoke_test_gui",
  [string]$DistPath = "dist",
  [string]$WorkPath = "build",
  [string]$SpecPath = "build"
)

$ErrorActionPreference = "Stop"

$pyinstallerCheck = python -c "import PyInstaller; print(PyInstaller.__version__)"
if ($LASTEXITCODE -ne 0) {
  throw "找不到可用的 PyInstaller。請先在已確認的建置環境手動安裝：python -m pip install pyinstaller；本腳本不會自行修改環境。"
}
Write-Host "使用 PyInstaller $pyinstallerCheck"

# ⚠️ 已知限制（打包時實測抓到）：ArcMap Legacy Bridge 在執行期用 subprocess 呼叫
# Python 2.7 直譯器去跑 legacy_bridge_worker.py，這個 Python 2.7 行程是外部行程，
# 只認磁碟上真實存在的 .py 檔案——PyInstaller 預設只把程式碼編譯進內部的位元碼
# 封存檔（PYZ），不會在執行期解壓成真正的檔案，所以 legacy_bridge_worker.py 跟它
# import 的 arcpy_legacy_adapter.py（含各自的 __init__.py）必須用 --add-data
# 明確指定成資料檔，PyInstaller 才會在 exe 執行時把它們解壓到 _MEIPASS 暫存目錄，
# 讓 Python 2.7 行程真的讀得到。
#
# ⚠️ 2026-08-29 真機（10.4.1）測試抓到：這份清單是寫死列出檔案，
# arcpy_legacy_adapter.py 拆出 arcpy_legacy_data_sources.py（add_layer/add_xy_table
# 的資料來源解析邏輯）之後忘了把新檔案加進來，worker 端 ImportError 秒殺——
# 這份清單必須跟 arcpy_legacy_adapter.py 實際 import 的同目錄檔案同步維護，
# 新增一個被它 import 的檔案，這裡就要跟著加一行，不會自動偵測。
# 2026-08-31 又補充：arcpy_adapter_utils.py 與 arcpy_legacy_geoprocessing.py
# 同理由 adapter 的 import 清單帶入，一并加入 --add-data。
# 2026-10-21（B1）又補充：上面這個「手動同步」第三次失效（workspace_paths.py
# 等 8 個漏列），已改由 tests/test_build_exe_data_coverage.py 以 AST 走
# legacy_bridge_worker.py 的 import 閉包、機械比對本清單——漏一個就測試紅。
# 手工清單仍保留（PyInstaller 需要明確條目），但從此有人把關。
# 2026-08-31 補充：gui_presets / engine_router / jobs_store / llm_clients/* 等
# 子模組因 __init__.py 為空，PyInstaller 靜態分析無法追蹤，必須同時加入
# --add-data 與 --hidden-import，否則 GUI 只會顯示卡片、按鈕全無作用。
$allArcGisData = @(
  "--add-data", "src/arcgis_automation/__init__.py;arcgis_automation",
  "--add-data", "src/arcgis_automation/composition_root.py;arcgis_automation",
  "--add-data", "src/arcgis_automation/gui_presets.py;arcgis_automation",
  "--add-data", "src/arcgis_automation/engine_router.py;arcgis_automation",
  "--add-data", "src/arcgis_automation/jobs_store.py;arcgis_automation",
  "--add-data", "src/arcgis_automation/licensing.py;arcgis_automation",
  "--add-data", "src/arcgis_automation/mcp_tools.py;arcgis_automation",
  "--add-data", "src/arcgis_automation/requirement_intake.py;arcgis_automation",
  "--add-data", "src/arcgis_automation/llm_client.py;arcgis_automation",
  "--add-data", "src/arcgis_automation/legacy_bridge_worker.py;arcgis_automation",
  "--add-data", "src/arcgis_automation/adapters/__init__.py;arcgis_automation/adapters",
  "--add-data", "src/arcgis_automation/adapters/protocol.py;arcgis_automation/adapters",
  "--add-data", "src/arcgis_automation/adapters/arcpy_legacy_adapter.py;arcgis_automation/adapters",
  "--add-data", "src/arcgis_automation/adapters/arcpy_legacy_data_sources.py;arcgis_automation/adapters",
  "--add-data", "src/arcgis_automation/adapters/arcpy_legacy_geoprocessing.py;arcgis_automation/adapters",
  "--add-data", "src/arcgis_automation/adapters/arcpy_adapter_utils.py;arcgis_automation/adapters",
  "--add-data", "src/arcgis_automation/adapters/arcpy_pro_adapter.py;arcgis_automation/adapters",
  "--add-data", "src/arcgis_automation/adapters/arcpy_pro_data_sources.py;arcgis_automation/adapters",
  "--add-data", "src/arcgis_automation/adapters/arcpy_legacy_bridge_adapter.py;arcgis_automation/adapters",
  "--add-data", "src/arcgis_automation/adapters/arcpy_legacy_license_fallback.py;arcgis_automation/adapters",
  "--add-data", "src/arcgis_automation/adapters/arcpy_legacy_bridge_temp.py;arcgis_automation/adapters",
  "--add-data", "src/arcgis_automation/adapters/arcpy_legacy_editing.py;arcgis_automation/adapters",
  # 2026-10-21（B1 真機驗收）補：worker 端 import 閉包走訪後發現漏了這 8 個。
  # 漏列的症狀是 Py2.7 worker 在 _MEIPASS 裡 ImportError（workspace_paths.py 第一個炸），
  # 與 2026-08-29 的 arcpy_legacy_data_sources.py 同一型。現在由
  # tests/test_build_exe_data_coverage.py 機械比對閉包與本清單，漏一個就紅。
  "--add-data", "src/arcgis_automation/workspace_paths.py;arcgis_automation",
  "--add-data", "src/arcgis_automation/errors.py;arcgis_automation",
  "--add-data", "src/arcgis_automation/legacy_bridge_diagnostics.py;arcgis_automation",
  "--add-data", "src/arcgis_automation/legacy_bridge_gp_diagnostics.py;arcgis_automation",
  "--add-data", "src/arcgis_automation/adapters/arcpy_legacy_adapter_ops.py;arcgis_automation/adapters",
  "--add-data", "src/arcgis_automation/adapters/arcpy_legacy_kml_fallback.py;arcgis_automation/adapters",
  "--add-data", "src/arcgis_automation/adapters/arcpy_legacy_spec_paths.py;arcgis_automation/adapters",
  "--add-data", "src/arcgis_automation/adapters/arcpy_legacy_xy_table.py;arcgis_automation/adapters",
  "--add-data", "src/arcgis_automation/llm_clients/__init__.py;arcgis_automation/llm_clients",
  "--add-data", "src/arcgis_automation/llm_clients/agent_registry.py;arcgis_automation/llm_clients",
  "--add-data", "src/arcgis_automation/llm_clients/openai_compatible_client.py;arcgis_automation/llm_clients",
  "--add-data", "src/arcgis_automation/llm_clients/gis_analyst_client.py;arcgis_automation/llm_clients",
  # 2026-11-01：可見模式（QGIS 視窗）。driver 由 QGIS 以 `--code <路徑>` 載入、
  # actions 再由 driver 用 exec 載入——兩者都**不會被 import**，PyInstaller 靜態
  # 分析看不到，必須 --add-data 才會解壓到 _MEIPASS。漏了的話原始碼執行一切正常，
  # 但 EXE 一按「可見模式」就找不到檔案（dist_exe_smoke 只驗 CLI，抓不到）。
  "--add-data", "src/arcgis_automation/visible_qgis.py;arcgis_automation",
  "--add-data", "src/arcgis_automation/visible_qgis_env.py;arcgis_automation",
  "--add-data", "src/arcgis_automation/visible_qgis_driver.py;arcgis_automation",
  "--add-data", "src/arcgis_automation/visible_qgis_driver_actions.py;arcgis_automation"
)

# ⚠️ 2026-09-03 在真實 ArcMap 10.3 上實測發現 arcpy.mapping.MapDocument("NEW")
# 不合法，「自動建立空白專案」改成從種子檔案複製（見 arcpy_adapter_utils.py 的
# MissingSeedProjectError 說明）。這份種子檔案不能來自 ArcGIS 安裝目錄裡的官方
# 範本（Esri EULA Article 4.2 禁止 distribute/unbundle Software 的元件），必須
# 是打包者自己在自己的授權 ArcMap 上 File > New 存出來的，不會、也不該進版控，
# 所以這裡用 Test-Path 檢查有沒有放，沒有就只警告、不擋整個打包流程——只有
# 「專案檔不存在時自動建立空白」這一項功能會受影響，其他功能不需要這個檔案。
$seedMxdPath = "src/arcgis_automation/adapters/assets/blank_seed.mxd"
if (Test-Path $seedMxdPath) {
  $allArcGisData += @("--add-data", "$seedMxdPath;arcgis_automation/adapters/assets")
} else {
  Write-Warning "找不到 $seedMxdPath——打包出的 exe 在專案檔不存在時無法自動建立空白 .mxd。"
  Write-Warning "自己在授權的 ArcMap 裡 File > New 存一份空白地圖到這個路徑即可補上。"
}

# PyInstaller 會以 spec 檔所在目錄解析 --add-data 的來源；
# 輸出到隔離 spec 目錄時，必須先固定為專案絕對路徑。
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot ".")).Path
for ($i = 0; $i -lt $allArcGisData.Count; $i += 2) {
  $sourcePath = $allArcGisData[$i + 1].Split(';')[0]
  if (-not [System.IO.Path]::IsPathRooted($sourcePath)) {
    $destination = $allArcGisData[$i + 1].Substring($sourcePath.Length)
    $allArcGisData[$i + 1] = (Join-Path $repoRoot $sourcePath) + $destination
  }
}

$hiddenImports = @(
  "--hidden-import", "arcgis_automation.gui_presets",
  "--hidden-import", "arcgis_automation.engine_router",
  "--hidden-import", "arcgis_automation.jobs_store",
  "--hidden-import", "arcgis_automation.licensing",
  "--hidden-import", "arcgis_automation.mcp_tools",
  "--hidden-import", "arcgis_automation.requirement_intake",
  "--hidden-import", "arcgis_automation.llm_client",
  "--hidden-import", "arcgis_automation.llm_clients.agent_registry",
  "--hidden-import", "arcgis_automation.llm_clients.openai_compatible_client",
  "--hidden-import", "arcgis_automation.llm_clients.gis_analyst_client",
  "--hidden-import", "arcgis_automation.adapters.protocol",
  "--hidden-import", "arcgis_automation.adapters.arcpy_pro_adapter",
  "--hidden-import", "arcgis_automation.adapters.arcpy_pro_data_sources",
  "--hidden-import", "arcgis_automation.adapters.arcpy_legacy_bridge_adapter",
  # 可見模式：service.py 在函式內延遲 import，顯式列出以免模組圖走訪漏掉。
  "--hidden-import", "arcgis_automation.visible_qgis",
  "--hidden-import", "arcgis_automation.visible_qgis_env"
)

# --clean：PyInstaller 的增量快取只看**自己那包**的 import 圖。只改 GUI 檔
# （例如 gui_workflow.py）時，CLI 那包的圖沒變 → 它判定「沒事可做」直接跳過，
# EXE 時間戳不更新 → test_dist_exe_smoke 判「EXE 落後於來源」。這不是假警報，
# 而是「跑過建置腳本卻拿到舊 EXE」的真風險，所以每次強制全量重建。
python -m PyInstaller --clean --onefile --windowed --name $GuiName --distpath $DistPath --workpath $WorkPath --specpath $SpecPath --paths . --paths src `
  @allArcGisData @hiddenImports real_flow_gui.py
if ($LASTEXITCODE -ne 0) {
  throw "GUI PyInstaller 建置失敗，exit code=$LASTEXITCODE"
}

python -m PyInstaller --clean --onefile --name arcgis_automation_smoke_test_cli --distpath $DistPath --workpath $WorkPath --specpath $SpecPath --paths . --paths src `
  @allArcGisData @hiddenImports real_flow_cli.py
if ($LASTEXITCODE -ne 0) {
  throw "CLI PyInstaller 建置失敗，exit code=$LASTEXITCODE"
}

Write-Host "打包完成：dist\$GuiName.exe（推薦，雙擊即可用）"
Write-Host "          dist\arcgis_automation_smoke_test_cli.exe（命令列版）"
Write-Host "搬去別台機器前，請在該台機器上手動建立自己的 .env（LLM_BASE_URL／LLM_API_KEY／LLM_MODEL）。"
Write-Host "不要複製開發機的 .env——裡面是明文 LLM API 金鑰，複製過去等於把金鑰留在客戶機上。"
Write-Host "另外，.env 還必須設定 ARCGIS_WORKSPACE_ROOT（未設定時所有專案操作 fail-closed）。ARCGIS_PREVIEW_DIR 可省略，預設 <ROOT>\.previews；若自行設定卻在工作區根之外，啟動組裝階段就報 PreviewDirOutsideWorkspaceError。"
