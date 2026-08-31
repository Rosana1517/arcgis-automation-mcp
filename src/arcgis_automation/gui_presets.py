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
        "placeholder": "例如：幫我新增道路、河川、行政區三個圖層……",
        "needs_project": True,
        "needs_image": False,
        "needs_sources": True,
        "example_project": "",
        "example_image": "",
        "example_text": "請把以下資料來源加入地圖： roads.shp、rivers.kml、districts.gdb/admin_area。地圖投影設為 TWD97（WKID 3826）。",
        "example_sources": [],
    },
    {
        "id": "calibrate_raster",
        "label": "定位校準影像底圖",
        "icon": "☰",
        "desc": "為附有 world file（.jgw / .tfw）但缺少投影定義的影像（JPEG / TIFF）補上地理座標",
        "placeholder": "例如：這是一張老地圖掃描圖，座標系是 TWD97……",
        "needs_project": True,
        "needs_image": True,
        "needs_sources": False,
        "example_project": "",
        "example_image": "",
        "example_text": "底圖影像位於下方「範例圖面路徑」所指的路徑，已存在對應的 .jgw world file。請幫它設定 TWD97 TM2（WKID 3826）座標系統。",
        "example_sources": [],
    },
    {
        "id": "modify_map",
        "label": "修改現有地圖外觀",
        "icon": "✧",
        "desc": "調整現有地圖的符號化（顏色、大小）或加上文字標籤",
        "placeholder": "例如：把行政區圖層改成藍綠色填充、加上區名標籤……",
        "needs_project": True,
        "needs_image": False,
        "needs_sources": False,
        "example_project": "",
        "example_image": "",
        "example_text": "請幫我：①把 districts 圖層設成淺藍色填充；②在 roads 圖層加上道路名稱標籤（labelField = road_name）。",
        "example_sources": [],
    },
    {
        "id": "xy_to_points",
        "label": "從座標表格繪製點位",
        "icon": "◈",
        "desc": "把 Excel / CSV 中的經緯度欄位變成地圖上的點位圖層",
        "placeholder": "例如：有一張調查站點的表格，包含經度與緯度……",
        "needs_project": True,
        "needs_image": False,
        "needs_sources": True,
        "example_project": "",
        "example_image": "",
        "example_text": "請把 sites.xlsx 第 1 頁的 X（經度）、Y（緯度）欄位轉換成點位圖層，使用 WGS84（WKID 4326）座標系統，圖層命名為「調查站點」。",
        "example_sources": [],
    },
    {
        "id": "filter_layer",
        "label": "篩選圖層顯示範圍",
        "icon": "⌖",
        "desc": "用 SQL WHERE 條件篩選圖層只顯示特定範圍（如只顯示道路、只顯示某用地類型）",
        "placeholder": "例如：只顯示主要道路、只顯示住宅區……",
        "needs_project": True,
        "needs_image": False,
        "needs_sources": False,
        "example_project": "",
        "example_image": "",
        "example_text": "請篩選 roads 圖層，只顯示 class = 'primary' 的道路；同時篩選 landuse 圖層，只顯示 zone = 'residential' 的區域。",
        "example_sources": [],
    },
    {
        "id": "geoprocessing_buffer",
        "label": "緩衝區分析（Buffer）",
        "icon": "◯",
        "desc": "為指定圖層的所有要素建立指定半徑的緩衝區，輸出新圖層",
        "placeholder": "例如：為學校點位建立 500 公尺緩衝區……",
        "needs_project": True,
        "needs_image": False,
        "needs_sources": False,
        "example_project": "",
        "example_image": "",
        "example_text": "請為 schools 圖層建立 500 公尺的緩衝區，輸出到 C:\\temp\\school_buffer.shp。",
        "example_sources": [],
    },
    {
        "id": "geoprocessing_clip",
        "label": "裁切分析（Clip）",
        "icon": "⌗",
        "desc": "以另一個圖層的範圍裁切目標圖層，保留重疊部分",
        "placeholder": "例如：用行政區範圍裁切人口分布圖層……",
        "needs_project": True,
        "needs_image": False,
        "needs_sources": False,
        "example_project": "",
        "example_image": "",
        "example_text": "請用 districts 圖層裁切 population 圖層，輸出到 C:\\temp\\clipped_population.shp。",
        "example_sources": [],
    },
    {
        "id": "geoprocessing_intersection",
        "label": "交集分析（Intersection）",
        "icon": "⊞",
        "desc": "計算兩個圖層的交集，保留兩者重疊部分的屬性",
        "placeholder": "例如：找出兩種用地類型的共同區域……",
        "needs_project": True,
        "needs_image": False,
        "needs_sources": False,
        "example_project": "",
        "example_image": "",
        "example_text": "請計算 flood_zone 與 buildings 圖層的交集，輸出到 C:\\temp\\flood_buildings.shp。",
        "example_sources": [],
    },
    {
        "id": "layout_elements",
        "label": "版面配置元素操作",
        "icon": "⚶",
        "desc": "在版面中加入指北針、比例尺，或調整圖例位置",
        "placeholder": "例如：在版面右下角加入指北針和比例尺……",
        "needs_project": True,
        "needs_image": False,
        "needs_sources": False,
        "example_project": "",
        "example_image": "",
        "example_text": "請在目前的版面中加入指北針（Simple Arrow 樣式，位置 x=0.9, y=0.9）和比例尺（KILOMETERS 單位，位置 x=0.5, y=0.05）。如果已有圖例，請將其移到 x=0.1, y=0.5。",
        "example_sources": [],
    },
    {
        "id": "demo",
        "label": "先看範例運作",
        "icon": "▸",
        "desc": "不需要任何檔案，一键跑一次示範流程讓你熟悉整個作業",
        "needs_project": False,
        "needs_image": False,
        "needs_sources": False,
        "example_project": "",
        "example_image": "",
        "example_text": "請建立一張空白地圖，並載入一個樣本資料來源（可留空），最後匯出到 C:\\temp\\demo_output.pdf。僅用於示範流程是否能正常執行。",
        "example_sources": [],
    },
    {
        "id": "image_overlay",
        "label": "圖片套疊",
        "icon": "◫",
        "desc": "將多張影像或圖面圖層套疊在一起，調整透明度與對齊方式",
        "placeholder": "例如：把航拍圖套疊在地圖上，調整透明度…",
        "needs_project": True,
        "needs_image": True,
        "needs_sources": False,
        "example_project": "",
        "example_image": "",
        "example_text": "請把參考圖面影像套疊到地圖上，設定透明度 70%，並對齊到底圖的左上角座標。",
        "example_sources": [],
    },
    {
        "id": "overlap_analysis",
        "label": "重疊面積分析",
        "icon": "⊡",
        "desc": "分析兩個圖層的重疊區域，計算面積並繪製重疊範圍",
        "placeholder": "例如：找出兩塊用地的共同區域…",
        "needs_project": True,
        "needs_image": False,
        "needs_sources": False,
        "example_project": "",
        "example_image": "",
        "example_text": "請計算 flood_zone 與 residential 兩個圖層的重疊區域，統計各重疊區塊的面積（平方公尺），並將重疊範圍以紅色填充繪製到新圖層。",
        "example_sources": [],
    },
    {
        "id": "polygon_to_point",
        "label": "圖層轉換（面→點）",
        "icon": "⬡",
        "desc": "將面圖層的每個要素轉換為代表其位置的點位圖層",
        "placeholder": "例如：把行政區邊界轉成區中心點…",
        "needs_project": True,
        "needs_image": False,
        "needs_sources": False,
        "example_project": "",
        "example_image": "",
        "example_text": "請將 districts 圖層的面要素轉換為點位圖層，取每個面的質心作為點的座標，輸出到 C:\\temp\\districts_points.shp。",
        "example_sources": [],
    },
    {
        "id": "kml_export",
        "label": "座標轉換與 KML 匯出",
        "icon": "⊕",
        "desc": "將點圖層的座標格式轉換並匯出為 KML 檔，供 Google Earth 使用",
        "placeholder": "例如：把 Excel 座標表轉成 KML…",
        "needs_project": True,
        "needs_image": False,
        "needs_sources": True,
        "example_project": "",
        "example_image": "",
        "example_text": "請把 sites.shp 中的點位圖層座標系統轉為 WGS84（WKID 4326），並匯出為 KML 檔儲存至 C:\\temp\\sites_export.kml。",
        "example_sources": [],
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

STEP_LABELS = [
    "⚐ 授權驗證中…",
    "⚐ 偵測系統環境…",
    "⚐ AI 分析你的需求…",
    "⚐ 建立工作階段…",
    "⚐ 讀取地圖現況…",
    "⚐ 規劃操作步驟…",
    "⚐ GIS Analyst 品質檢視…",
    "⚐ 逐步執行變更…",
    "⚐ 完成！",
]

STEP_MARKERS = [
    "授權驗證",
    "環境偵測",
    "LLM 分析需求",
    "建立 job",
    "read_state",
    "plan_operations",
    "GIS 質檢",
    "-- 步驟 ",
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
