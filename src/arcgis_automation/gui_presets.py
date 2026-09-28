# -*- coding: utf-8 -*-
"""新手引導式 GUI 的任務模板與文案設定。

每個任務卡片包含：標題、說明文字、預設需求範例、需要的輸入欄位。
使用者只要選一個任務，其他欄位自動預填，降低入門門檻。
"""
from __future__ import annotations

TASKS = [
    {
        "id": "import_data",
        "label": "匯入資料到地圖",
        "icon": "⚙",
        "desc": "把 shp、gdb、KML 等資料來源加進一張地圖（.mxd / .aprx）",
        "needs_project": True,
        "needs_image": False,
        "needs_sources": True,
        "example_image": "",
        "example_text": "請把以下資料來源加入地圖： roads.shp、rivers.kml、districts.gdb/admin_area。地圖投影設為 TWD97（WKID 3826）。",
    },
    {
        "id": "calibrate_raster",
        "label": "定位校準影像底圖",
        "icon": "☰",
        "desc": "為附有 world file（.jgw / .tfw）但缺少投影定義的影像（JPEG / TIFF）補上地理座標",
        "needs_project": True,
        "needs_image": True,
        "needs_sources": False,
        "example_image": "",
        "example_text": "底圖影像位於下方「範例圖面路徑」所指的路徑，已存在對應的 .jgw world file。請幫它設定 TWD97 TM2（WKID 3826）座標系統。",
    },
    {
        "id": "modify_map",
        "label": "修改現有地圖外觀",
        "icon": "✧",
        "desc": "調整現有地圖的符號化（顏色、大小）或加上文字標籤",
        "needs_project": True,
        "needs_image": False,
        "needs_sources": False,
        "example_image": "",
        "example_text": "請幫我：①把 districts 圖層設成淺藍色填充；②在 roads 圖層加上道路名稱標籤（labelField = road_name）。",
    },
    {
        "id": "xy_to_points",
        "label": "從座標表格繪製點位",
        "icon": "◈",
        "desc": "把 Excel / CSV 中的經緯度欄位變成地圖上的點位圖層",
        "needs_project": True,
        "needs_image": False,
        "needs_sources": True,
        "example_image": "",
        "example_text": "請把 sites.xlsx 第 1 頁的 X（經度）、Y（緯度）欄位轉換成點位圖層，使用 WGS84（WKID 4326）座標系統，圖層命名為「調查站點」。",
    },
    {
        "id": "filter_layer",
        "label": "篩選圖層顯示範圍",
        "icon": "⌖",
        "desc": "用 SQL WHERE 條件篩選圖層特定範圍（如只顯示道路）",
        "needs_project": True,
        "needs_image": False,
        "needs_sources": False,
        "example_image": "",
        "example_text": "請篩選 roads 圖層，只顯示 class = 'primary' 的道路；同時篩選 landuse 圖層，只顯示 zone = 'residential' 的區域。",
    },
    {
        "id": "geoprocessing_buffer",
        "label": "緩衝區分析（Buffer）",
        "icon": "◯",
        "desc": "為指定圖層的所有要素建立指定半徑的緩衝區，輸出新圖層",
        "needs_project": True,
        "needs_image": False,
        "needs_sources": False,
        "example_image": "",
        "example_text": "請為 schools 圖層建立 500 公尺的緩衝區，輸出到 C:\\temp\\school_buffer.shp。",
    },
    {
        "id": "geoprocessing_clip",
        "label": "裁切分析（Clip）",
        "icon": "⌗",
        "desc": "以另一個圖層的範圍裁切目標圖層，保留重疊部分",
        "needs_project": True,
        "needs_image": False,
        "needs_sources": False,
        "example_image": "",
        "example_text": "請用 districts 圖層裁切 population 圖層，輸出到 C:\\temp\\clipped_population.shp。",
    },
    {
        "id": "geoprocessing_intersection",
        "label": "交集分析（Intersection）",
        "icon": "⊞",
        "desc": "計算兩個圖層交集，保留兩者重疊部分屬性",
        "needs_project": True,
        "needs_image": False,
        "needs_sources": False,
        "example_image": "",
        "example_text": "請計算 flood_zone 與 buildings 圖層的交集，輸出到 C:\\temp\\flood_buildings.shp。",
    },
    {
        "id": "layout_elements",
        "label": "調整版面元素位置",
        "icon": "⚶",
        # ⚠️ 措辭不能寫成「加入」：2026-09-03 在真實 ArcMap 10.3 上驗證，
        # arcpy.mapping 沒有 AddElement，ArcMap 的 arcpy 無法新增版面元素，
        # 只能調整 .mxd 裡已經放好的。寫成「加入」會誘導 LLM 規劃出必定失敗的步驟。
        "desc": "移動或縮放 .mxd 版面中已存在的指北針、比例尺、圖例（無法新增）",
        "needs_project": True,
        "needs_image": False,
        "needs_sources": False,
        "example_image": "",
        "example_text": "請把版面中現有的指北針移到 x=7.5, y=9.5，比例尺移到 x=1.0, y=0.5，圖例移到 x=0.5, y=4.0 並把寬度設為 2.0。（這些元素需已存在於 .mxd 版面中）",
    },
    {
        "id": "demo",
        "label": "先看範例運作",
        "icon": "▸",
        "desc": "跑一次範例需求熟悉「輸入→AI 分析→執行」流程（會呼叫 AI 分析、需要地圖種子檔；想完全離線試跑請用上方「工作流」分頁）",
        "needs_project": False,
        "needs_image": False,
        "needs_sources": False,
        "example_image": "",
        "example_text": "請建立一張空白地圖，並載入一個樣本資料來源（可留空），最後匯出到 C:\\temp\\demo_output.pdf。僅用於示範流程是否能正常執行。",
    },
    {
        "id": "image_overlay",
        "label": "影像底圖套疊",
        "icon": "◫",
        "desc": "把已有 world file（.jgw / .tfw）的影像加入地圖並補上座標系統，使其對齊既有圖層",
        "needs_project": True,
        "needs_image": True,
        "needs_sources": False,
        # ⚠️ 只寫得出後端真的支援的操作（add_layer + calibrate_raster）。
        # 「調整透明度」目前沒有對應 action，寫進來只會讓 LLM 規劃出必定被拒絕的步驟。
        "example_text": "請把「參考圖面影像」欄位指定的那張影像加入地圖成為底圖圖層，並為它設定 TWD97 TM2（WKID 3826）座標系統，使其與既有圖層對齊。該影像已有對應的 world file。",
        "example_image": "",
    },
    {
        "id": "overlap_analysis",
        "label": "重疊區域分析",
        "icon": "⊡",
        "desc": "求兩個圖層的交集，輸出重疊範圍圖層（屬性含兩者欄位與面積）",
        "needs_project": True,
        "needs_image": False,
        "needs_sources": False,
        "example_image": "",
        # 重疊面積直接由 intersection 輸出圖層的面積欄位取得，不需要額外的統計 action。
        "example_text": "請計算 flood_zone 與 residential 兩個圖層的重疊區域，輸出到 C:\\temp\\overlap.shp。輸出圖層的面積欄位即為各重疊區塊的面積。",
    },
    {
        "id": "polygon_to_point",
        "label": "圖層轉換（面→點）",
        "icon": "⬡",
        "desc": "將面圖層的每個要素轉換為代表其位置的點位圖層",
        "needs_project": True,
        "needs_image": False,
        "needs_sources": False,
        "example_image": "",
        "example_text": "請將 districts 圖層的面要素轉換為點位圖層，取每個面的質心作為點的座標，輸出到 C:\\temp\\districts_points.shp。",
    },
    {
        "id": "kml_export",
        "label": "座標轉換與 KML 匯出",
        "icon": "⊕",
        "desc": "將點圖層座標轉換並匯出為 KML 檔",
        "needs_project": True,
        "needs_image": False,
        "needs_sources": True,
        "example_image": "",
        "example_text": "請把 sites.shp 中的點位圖層座標系統轉為 WGS84（WKID 4326），並匯出為 KML 檔儲存至 C:\\temp\\sites_export.kml。",
    },
    {
        "id": "create_feature_class",
        "label": "新建矢量圖層（數化建圖）",
        "icon": "◇",
        "desc": "從零建立一個新的點、線或面圖層，並可立即加入座標資料",
        "needs_project": True,
        "needs_image": False,
        "needs_sources": False,
        "example_image": "",
        "example_text": "請建立一個新的多邊形圖層叫 zones.shp，放在 C:\\temp\\zones.shp，使用 TWD97（WKID 3826）座標系統，欄位包含 zone_name（TEXT）和 area_sqm（DOUBLE）。",
    },
    {
        "id": "add_field_calc",
        "label": "新增欄位與計算屬性",
        "icon": "▤",
        "desc": "在既有圖層上增加新欄位（如面積、長度），並填入由幾何計算產生的值",
        "needs_project": True,
        "needs_image": False,
        "needs_sources": False,
        "example_image": "",
        "example_text": "請在 districts 圖層上新增 area_sqm 欄位（DOUBLE 型別），然後用 !SHAPE.area! 計算每個區塊的面積填入該欄位；再新增 center_x 欄位（DOUBLE），用 !CENTROID.X! 填入質心 X 座標。",
    },
    {
        "id": "export_excel",
        "label": "匯出圖層資料到 Excel",
        "icon": "⊞",
        "desc": "把圖層的所有（或指定）屬性欄位匯出成 Excel 檔案",
        "needs_project": True,
        "needs_image": False,
        "needs_sources": False,
        "example_image": "",
        "example_text": "請把 districts 圖層的全部屬性欄位匯出成 Excel 檔案，儲存到 C:\\temp\\districts_export.xlsx。",
    },
]

TASK_FIELDS = {
    "import_data":                     ["project", "image", "sources", "output", "description"],
    "calibrate_raster":                ["project", "image", "output", "description"],
    "modify_map":                      ["project", "image", "output", "description"],
    "xy_to_points":                    ["project", "image", "sources", "output", "description"],
    "filter_layer":                    ["project", "image", "output", "description"],
    "geoprocessing_buffer":            ["project", "image", "output", "description"],
    "geoprocessing_clip":              ["project", "image", "output", "description"],
    "geoprocessing_intersection":      ["project", "image", "output", "description"],
    "layout_elements":                 ["project", "image", "output", "description"],
    "image_overlay":                   ["project", "image", "output", "description"],
    "overlap_analysis":                ["project", "image", "output", "description"],
    "polygon_to_point":                ["project", "image", "output", "description"],
    "kml_export":                      ["project", "image", "sources", "output", "description"],
    "demo":                            ["project", "image", "output", "description"],
    "create_feature_class":            ["project", "image", "output", "description"],
    "add_field_calc":                  ["project", "image", "output", "description"],
    "export_excel":                    ["project", "image", "output", "description"],
}

HELP_TEXTS = {
    "project": (
        "要產生或修改的地圖檔案路徑。"
        "\n• .mxd  → ArcMap（桌面版）"
        "\n• .aprx → ArcGIS Pro"
        "\n\n如果路徑不存在或父目錄不存在，系統會自動建立空白地圖。"
    ),
    "image": (
        "參考圖面或影像參考圖。可選填。\n"
        "上傳一張你已經做好的地圖截圖，AI 會根據它來規劃後續步驟。"
    ),
    "sources": (
        "要匯入的資料來源檔案路徑（可選多個）。\n"
        "支援格式：.shp、.gdb、.mdb、.accdb、.kml、.kmz、.xlsx、.xls、.csv"
    ),
    "output": (
        "輸出結果的儲存資料夾。可選填；若不填，系統會將結果存到預設位置。"
    ),
    "description": (
        "用白話文描述你想做的事即可。不需要地理資訊專業術語。\n"
        "例如：「把 A 檔案匯入地圖」、「把 B 圖層改成紅色」、\n"
        "      「把座標表格變成點位圖層」「只顯示某類用地」都可以。\n\n"
        "【座標系統（WKID）對照表】\n"
        "如果你的需求涉及座標系統，請明確告訴 AI 或用以下數字：\n"
        "  • 4326  →  WGS84（全球經緯度，GPS 常用）\n"
        "  • 3826  →  TWD97 TM2（臺灣通用橫軸麥卡托，台灣官方測繪使用）\n"
        "  • 3825  →  TWD67 TM（舊制臺灣座標，較少用）\n"
        "  • 32636 →  WGS84 / UTM zone 36N（東經 114° 以東地區）\n"
        "不確定時留空，AI 會根據現有圖層推斷。"
    ),
}

# STEP_MARKERS[i] 是在 run_flow 的 log 文字裡辨識「第 i 步開始了」的字串；
# STEP_LABELS[i] 是對應顯示給使用者的文案。STEP_LABELS 必須剛好多一個元素，
# 最後一個是全部跑完後的完成文案（見 test_gui_presets.py 的長度檢查）。
#
# ⚠️ 這裡不能放 run_flow 不會輸出的 marker。曾經有一個 "GIS 質檢" 條目，
# 但 GIS Analyst 只是 plan_operations 的另一套 prompt，不是獨立步驟，
# 那一格永遠不會亮，進度會從 plan_operations 直接跳到執行步驟。
STEP_MARKERS = [
    "授權驗證",
    "環境偵測",
    "LLM 分析需求",
    "建立 job",
    "read_state",
    "plan_operations",
    "-- 步驟 ",
]

STEP_LABELS = [
    "⚐ 授權驗證中…",
    "⚐ 偵測系統環境…",
    "⚐ AI 分析你的需求…",
    "⚐ 建立工作階段…",
    "⚐ 讀取地圖現況…",
    "⚐ 規劃操作步驟…",
    "⚐ 逐步執行變更…",
    "⚐ 完成！",
]

RESULT_MESSAGES = {
    "success": {
        "title": "任務完成！",
        "body": "所有步驟都已順利執行。\n請開啟你的地圖檔案查看結果。",
    },
    "partial": {
        "title": "部分完成",
        "body": "某些步驟成功，但有錯誤發生。\n請查看下方執行紀錄了解詳情。",
    },
    "failed": {
        "title": "執行失敗",
        "body": "任務未能完成。請查看下方錯誤訊息。\n常見原因：路徑不存在、授權失效、網路連線問題。",
    },
}
