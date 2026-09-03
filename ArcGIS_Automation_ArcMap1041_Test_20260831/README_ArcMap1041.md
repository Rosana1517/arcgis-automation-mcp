# ArcGIS 自動化助手 — ArcMap 10.4.1 測試包

## 重要：請先完整解壓縮

請先對 ZIP 檔按右鍵選擇「解壓縮到...」，再進入解壓後的資料夾執行 `run_full_flow.bat`。

不要在 WinRAR／壓縮檔預覽視窗內直接點擊批次檔。那會在 `Rar$...` 暫存目錄執行，可能只暫存批次檔而找不到同層的 GUI 執行檔。解壓後請確認 `run_full_flow.bat` 與 `arcgis_automation_smoke_test_gui.exe` 位於同一資料夾。

## 使用前設定（測試模式）

1. 確認測試機已安裝 ArcMap 10.4.1，且能找到 ArcGIS Python 2.7。
2. 將本包附上的 `.env` 保留在 exe 同一層；它已設定 `ARCGIS_TEST_MODE=1`，本測試包不要求 `license.key`。
3. `.env` 使用目前測試用的 LLM 設定，若測試機不能使用相同設定，再修改：
   - `LLM_BASE_URL`
   - `LLM_API_KEY`
   - `LLM_MODEL`
   - 可選：`LLM_AGENT=gis_analyst`

## 建議測試方式

- 一般使用者：雙擊 `run_full_flow.bat` 開啟 GUI。
- 命令列測試：

  `arcgis_automation_smoke_test_cli.exe "C:\\path\\map.mxd" --text "請匯入道路圖層並匯出 PDF"`

- 原始資料集診斷：雙擊 `run_raw_dataset_diagnostic.bat`，依提示輸入 `.mxd` 路徑。

## 注意事項

- **首次使用且指定的 `.mxd` 專案檔不存在時**：工具會自動建立一份空白專案，
  但需要先準備好種子檔案，見下方「種子檔案」一節。
- `.mxd` 檔案請先關閉 ArcMap 再交給工具修改，避免檔案鎖定。
- `add_xy_table` 必須明確提供座標系統 WKID，不會自動猜測。
- `license.key` 與 `.env` 都是機密／機器專用檔案，請勿公開或提交版本控制。
- 本包為內部測試用途，已明確啟用 `ARCGIS_TEST_MODE=1`；正式使用時請移除該設定並使用機器專用授權碼。
- 本包的 GUI／CLI 是以 Windows x64 Python 3.9 建置；Legacy ArcMap 操作會透過測試機上的 Python 2.7 bridge 執行。

## 種子檔案（「自動建立空白專案」需要）

ArcMap 的 arcpy 沒有從零生成空白 .mxd 的能力（`arcpy.mapping.MapDocument("NEW")`
在真機上不合法），所以這個功能改成複製一份打包者自備的種子檔案。這份檔案
**不會**隨這個測試包一起附上（也不能用 ArcGIS 安裝目錄裡的官方範本，那是
Esri 授權條款明文禁止散布的軟體元件）。

這顆 exe 是 `--onefile` 打包，執行期會把內建資料解壓到暫存目錄，測試機的使用者
**沒辦法在打包完成後把檔案塞進 exe 裡**——只能用下面兩種方式之一：

- **打包前**：打包者自己在授權的 ArcMap 上 File > New 存一份空白地圖到
  `src/arcgis_automation/adapters/assets/blank_seed.mxd`，再跑 `build_exe.ps1`，
  種子檔案就會內建進這顆 exe，測試機的使用者不用做任何事。
- **測試機上**：把種子 .mxd 放在測試機任何位置，設定環境變數
  `ARCGIS_BLANK_MXD_SEED` 指到那個路徑（跟 `.env` 一樣可以寫進同目錄的
  `.env` 檔）。這個檔案沒有內容要求，內容不重要，只要是一份合法的 .mxd 即可。

沒有種子檔案時不會是難懂的 `AssertionError`，而是清楚指引怎麼補的
`MissingSeedProjectError` 訊息。

## 本包內容

- `arcgis_automation_smoke_test_gui.exe`：GUI 主程式
- `arcgis_automation_smoke_test_cli.exe`：CLI 主程式
- `run_full_flow.bat`：雙擊啟動 GUI
- `raw_dataset_diagnostic.py`、`run_raw_dataset_diagnostic.bat`：ArcMap 環境診斷
- `.env.example`、`license.key.example`：設定範本
