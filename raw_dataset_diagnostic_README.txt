原始資料集（.shp/.kml）技術驗證 — 10.4.1 機器測試包
====================================================

背景
----
在另一台 ArcMap 10.3 機器上，對原始資料集（.shp）呼叫 arcpy.mapping.Layer()、
arcpy.MakeFeatureLayer_management()，以及對 .kml 呼叫 arcpy.KMLToLayer_conversion()，
都會無限期卡死。後來查出那台機器的 ArcGIS 授權子系統本身壞掉（授權檔案 2022 年
就過期、且被設定成優先找一台不存在的網路授權伺服器），還沒確認這是那台機器
特有的問題，還是所有 ArcMap 機器都會這樣。

這個測試包就是要在這台 10.4.1 機器上重新驗證：授權正常的機器，原始資料集
還會不會卡死。

怎麼跑
------
1. 把整個資料夾複製到這台機器（不用裝任何東西，兩個檔案都是純文字）
2. 雙擊 run_raw_dataset_diagnostic.bat
   （它會自動找這台機器上 ArcMap 內建的 python.exe，不用你自己找路徑）
3. 等它跑完（正常情況每一步都應該幾秒內完成；如果卡住，最多等 60 秒會自動
   放棄那一步、繼續跑下一步，不會整支腳本卡死）
4. 螢幕最後會印出一份摘要表格，每一步是 PASS / FAIL / TIMEOUT

進階：如果你手上有真實的 .shp/.kml 檔案想直接測（不用腳本自動產生的最小測試檔）：
    run_raw_dataset_diagnostic.bat --shp "C:\你的資料\某份.shp" --kml "C:\你的資料\某份.kml"

怎麼看結果
----------
摘要表格五列分別是：
- license               ：授權狀態（ProductInfo/CheckProduct），正常機器這步一定 PASS
- gp_baseline           ：地理處理引擎基本健檢（跟原始資料集無關），如果這步也
                          TIMEOUT，代表授權/GP 引擎整個有問題，不是原始資料集特有的
- shp_layer             ：對原始 .shp 呼叫 arcpy.mapping.Layer()（舊機器卡死的那個）
- shp_makefeaturelayer  ：對原始 .shp 呼叫 MakeFeatureLayer_management()
- kml_convert           ：對 .kml 呼叫 KMLToLayer_conversion()

如果 shp_layer / shp_makefeaturelayer / kml_convert 這三步都 PASS，代表這台機器
可以安全支援原始資料集，.lyr-only 這條限制在這台機器上可以放寬。
如果還是 TIMEOUT，把完整輸出（螢幕上印的內容，或最後印出的
diagnostic_report.json 路徑裡的檔案）回傳，用來判斷是同一種問題還是新問題。

執行完的暫存檔案（測試用的 shp/kml/report）都在系統暫存資料夾，不會留在這個
資料夾裡，不用手動清。
