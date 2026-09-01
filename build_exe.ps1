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
# 兩顆都要跟目標機器上的 .env 放同一個資料夾再執行。

param(
  [string]$GuiName = "arcgis_automation_smoke_test_gui"
)

$ErrorActionPreference = "Stop"

python -m pip install --quiet pyinstaller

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
  "--add-data", "src/arcgis_automation/llm_clients/__init__.py;arcgis_automation/llm_clients",
  "--add-data", "src/arcgis_automation/llm_clients/agent_registry.py;arcgis_automation/llm_clients",
  "--add-data", "src/arcgis_automation/llm_clients/openai_compatible_client.py;arcgis_automation/llm_clients",
  "--add-data", "src/arcgis_automation/llm_clients/gis_analyst_client.py;arcgis_automation/llm_clients"
)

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
  "--hidden-import", "arcgis_automation.adapters.arcpy_legacy_bridge_adapter"
)

python -m PyInstaller --onefile --windowed --name $GuiName --paths . --paths src `
  @allArcGisData @hiddenImports real_flow_gui.py
if ($LASTEXITCODE -ne 0) {
  throw "GUI PyInstaller 建置失敗，exit code=$LASTEXITCODE"
}

python -m PyInstaller --onefile --name arcgis_automation_smoke_test_cli --paths . --paths src `
  @allArcGisData @hiddenImports real_flow_cli.py
if ($LASTEXITCODE -ne 0) {
  throw "CLI PyInstaller 建置失敗，exit code=$LASTEXITCODE"
}

Write-Host "打包完成：dist\$GuiName.exe（推薦，雙擊即可用）"
Write-Host "          dist\arcgis_automation_smoke_test_cli.exe（命令列版）"
Write-Host "搬去別台機器前，記得把 .env（LLM_BASE_URL/LLM_API_KEY/LLM_MODEL）一起複製到 exe 同資料夾。"
