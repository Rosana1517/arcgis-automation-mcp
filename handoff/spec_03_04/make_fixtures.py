# -*- coding: utf-8 -*-
"""產生 SPEC 04（add_xy_table）真機驗證用的座標素材。

在 Python 3（本機 arcgis_automation 主體用的直譯器）跑，不需要 arcpy：
    python make_fixtures.py

輸出到 ./fixtures/（此目錄已被 .gitignore 排除，不進版控——依 SPEC 04
§4「素材不進版控」的決定）：
    points_wgs84.csv   3 個已知台灣地標，WGS84 經緯度（lon,lat 欄位）
    points_twd97.csv   同 3 點，TWD97 TM2 / EPSG:3826（X,Y 欄位）
    xy_table.xlsx      2 個分頁：Sheet1 是干擾用假資料（驗證「選非第一分頁」
                       這個決策點一定要生效，不是巧合對到第一分頁），
                       第二分頁 座標資料 才是真正的座標（同 WGS84 三點）

座標值已知（可用於 SPEC 04 §3.3「座標值抽查」——真機轉出的點位跟這裡的
經緯度/TWD97 值應該吻合，不吻合就是 bug，這正是 add_xy_table 最容易「假成功」
的地方：座標系統選錯，點位會偏但不報錯）。
"""
from __future__ import annotations

import csv
import os

try:
    from pyproj import Transformer
except ImportError:
    Transformer = None

try:
    from openpyxl import Workbook
except ImportError:
    Workbook = None

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(HERE, "fixtures")

# name, lon(WGS84), lat(WGS84)
LANDMARKS = [
    ("台北101", 121.5645, 25.0339),
    ("台中公園", 120.6839, 24.1469),
    ("高雄85大樓", 120.3020, 22.6132),
]


def write_wgs84_csv(path: str) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["name", "lon", "lat"])
        for name, lon, lat in LANDMARKS:
            w.writerow([name, lon, lat])


def write_twd97_csv(path: str) -> None:
    if Transformer is None:
        print("[SKIP] 未安裝 pyproj，跳過 TWD97 (EPSG:3826) CSV 產生"
              "（SPEC 04 §3.1 這份是可選的，不影響驗收）")
        return
    transformer = Transformer.from_crs("EPSG:4326", "EPSG:3826", always_xy=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["name", "X", "Y"])
        for name, lon, lat in LANDMARKS:
            x, y = transformer.transform(lon, lat)
            w.writerow([name, round(x, 3), round(y, 3)])


def write_xlsx(path: str) -> None:
    if Workbook is None:
        print("[SKIP] 未安裝 openpyxl，跳過 xlsx 產生"
              "（SPEC 04 最關鍵的驗收項需要這份，請先 pip install openpyxl）")
        return
    wb = Workbook()
    dummy = wb.active
    dummy.title = "Sheet1"
    dummy.append(["這是干擾用的假資料，不是座標表", "", ""])
    dummy.append(["如果真機讀到這一頁的資料轉成點", "代表分頁選擇沒生效，是 bug", ""])

    coords = wb.create_sheet("座標資料")
    coords.append(["name", "lon", "lat"])
    for name, lon, lat in LANDMARKS:
        coords.append([name, lon, lat])

    wb.save(path)


def main() -> None:
    os.makedirs(OUT_DIR, exist_ok=True)
    wgs84_path = os.path.join(OUT_DIR, "points_wgs84.csv")
    twd97_path = os.path.join(OUT_DIR, "points_twd97.csv")
    xlsx_path = os.path.join(OUT_DIR, "xy_table.xlsx")

    write_wgs84_csv(wgs84_path)
    write_twd97_csv(twd97_path)
    write_xlsx(xlsx_path)

    print("已產生：")
    print("  %s  (spatial_reference=4326, x_field=lon, y_field=lat)" % wgs84_path)
    if os.path.exists(twd97_path):
        print("  %s  (spatial_reference=3826, x_field=X, y_field=Y)" % twd97_path)
    if os.path.exists(xlsx_path):
        print("  %s" % xlsx_path)
        print("    -> 第一分頁 data_path 語法：%s\\Sheet1$" % xlsx_path)
        print("    -> 目標分頁 data_path 語法：%s\\座標資料$" % xlsx_path)
        print("       （spatial_reference=4326, x_field=lon, y_field=lat）")
    print()
    print("已知座標值（真機轉出的點位應與此吻合，抽查用）：")
    for name, lon, lat in LANDMARKS:
        print("  %-10s lon=%.4f lat=%.4f" % (name, lon, lat))


if __name__ == "__main__":
    main()
