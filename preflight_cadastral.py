# -*- coding: utf-8 -*-
"""地籍數化前置檢驗：匯入軌道 KML 與地籍圖之前的避坑檢查（唯讀，不寫任何檔案）。

本工具位於產品執行管線之外，用途是在把檔案交給系統前，先自行確認三個實務前提：
  ① 格式：地籍資料只吃 .mdb / .gdb / .shp；.accdb 在 ArcGIS 全系列不存在
     （CreatePersonalGDB 會靜默改名成 .mdb）；.mdb/.gdb 必須指定「庫內要素類」，
     不能開庫根目錄。
  ② 座標：面積要有實務意義（平方公尺），資料必須在投影座標系（如 TWD97 TM2
     EPSG:3826）；經緯度（WGS84 4326）下算出的面積是「平方度」。
  ③ 欄位：地號／地段欄位名各地政單位不一，先在此確認；.shp 欄位名有 10 字元
     截斷，中文欄位名建議改用 .mdb／.gdb 載體。

用法（check 分支需要 ArcGIS Py2.7，因為只有它有 arcpy）：
    "C:\\Python27\\ArcGIS10.4\\python.exe" preflight_cadastral.py check <地籍資料路徑>
KML 分支為純 Python（Py3 亦可，不吃 arcpy）：
    python preflight_cadastral.py check-kml <軌道.kml 或 .kmz>

退出碼：0＝無 FAIL（可有 WARN）；1＝有 FAIL。所有輸出皆為唯讀診斷；
正式執行時檔案仍須放進工作區（產品管線的邊界護欄不因此工具放寬）。
"""
from __future__ import print_function
from __future__ import unicode_literals

import os
import sys
import xml.etree.ElementTree as ET

# 可能承載地號／地段資訊的欄位名關鍵字（只做候選標記，不改寫資料）。
_PARCEL_FIELD_HINTS = (
    u"地", u"段", u"號", "land", "parcel", "sec", "sect", "no",
)


def _warn_non_ascii_filename(path):
    """Py2.7 對非 ASCII 路徑會寫壞 dataSource；檔名建議全英數。"""
    name = os.path.basename(path)
    try:
        name.encode("ascii")
    except (UnicodeEncodeError, UnicodeDecodeError):
        print(u"  [WARN] 檔名含非 ASCII 字元：%s" % name)
        print(u"         Py2.7 worker 對非 ASCII 路徑可能寫壞 dataSource，"
              u"建議先改為全英數檔名再匯入。")
        return True
    return False


def _print_header(title):
    print(u"=" * 64)
    print(u"  %s" % title)
    print(u"=" * 64)


# ---------------------------------------------------------------- check 分支
def _check_cadastral(path):
    """地籍資料避坑檢查（需要 arcpy，只能跑在 ArcGIS Py2.7）。"""
    import arcpy

    _print_header(u"地籍資料前置檢驗：%s" % path)
    fails = []

    lib_ext, lib_root, is_root = _library_context(path)

    if lib_ext == ".accdb":
        print(u"  [FAIL] .accdb 在 ArcGIS 全系列不存在：實測 "
              u"CreatePersonalGDB(\"x.accdb\") 會回成功但磁碟產出 x.mdb"
              u"（.pgdb 同理），任何 .accdb 路徑都解析不到資料集。")
        print(u"         對策：請資料提供方改存 .mdb（個人地理資料庫）或 "
              u".gdb／.shp。")
        return 1

    if lib_ext in (".mdb", ".gdb"):
        # 庫內 FC 對 os.path.exists 必為 False（根目錄才為 True），存在性交給
        # arcpy 判定；這裡只檢查「庫根目錄被誤當圖層」與庫本身是否在。
        if is_root:
            print(u"  [FAIL] 這是指到 .mdb/.gdb「庫根目錄」，不是圖層："
                  u"Layer(\"...\\foo.mdb\") 必拋 invalid data source。")
            children = _list_children(arcpy, lib_root)
            if children:
                print(u"         庫內可用要素類：%s" % u", ".join(children))
                print(u"         正確寫法：%s\\%s" % (lib_root, children[0]))
            else:
                print(u"         （這個庫裡列不出任何要素類，可能不是有效的個人地理資料庫）")
            return 1
        if not os.path.exists(lib_root):
            print(u"  [FAIL] 找不到承載這個要素類的地理資料庫：%s" % lib_root)
            print(u"         注意 .mdb/.gdb 要指定到「庫內要素類」，例如 "
                  u"...\\foo.mdb\\地段圖層，不是 ...\\foo.mdb。")
            return 1
        ext = lib_ext
    else:
        if not os.path.exists(path):
            print(u"  [FAIL] 路徑不存在：%s" % path)
            return 1
        ext = os.path.splitext(path)[1].lower()
        if ext == ".accdb":
            print(u"  [FAIL] .accdb 在 ArcGIS 全系列不存在（會被迫成 .mdb 才存得出來）。")
            return 1

    _warn_non_ascii_filename(path)

    # 暖機：GetCount 放最前面（冷啟動時 da.*Cursor 第一個呼叫會 cannot open）。
    try:
        count = int(arcpy.GetCount_management(path).getOutput(0))
    except Exception as exc:
        print(u"  [FAIL] arcpy 打不開這個路徑：%s" % _short(exc))
        print(u"         若是 .mdb/.gdb，請確認指定到庫內要素類而非根目錄。")
        return 1

    desc = arcpy.Describe(path)
    shape_type = getattr(desc, "shapeType", None)
    if shape_type and shape_type != "Polygon":
        print(u"  [WARN] shapeType=%s（地籍圖通常是 Polygon；"
              u"若這是點/線，緩衝與交集對象要再確認）。" % shape_type)

    sr = getattr(desc, "spatialReference", None)
    sr_name = getattr(sr, "name", None) or u"未知"
    sr_type = getattr(sr, "type", None) or u"未知"
    wkid = _sr_wkid(sr)
    print(u"  [資訊] shapeType=%s ｜ 圖徵數=%d" % (shape_type, count))
    print(u"  [資訊] 座標系統：%s（%s，WKID=%s）" % (sr_name, sr_type, wkid))
    if sr_type == "Projected":
        print(u"  [PASS] 投影座標系：交集後 !SHAPE.area! 即為平方公尺等級，"
              u"面積有實務意義。")
    elif sr_type == "Geographic":
        print(u"  [WARN] 經緯度座標系：面積會是「平方度」而非平方公尺。")
        print(u"         對策：改用投影座標系（如 TWD97 TM2 EPSG:3826）的地籍資料；"
              u"本系統目前沒有通用 reproject action。")
    else:
        print(u"  [WARN] 無法判定座標系類型，請在 ArcMap 中手動確認。")

    extent = getattr(desc, "extent", None)
    if extent is not None:
        print(u"  [資訊] 範圍：X %.4f~%.4f ｜ Y %.4f~%.4f"
              % (extent.XMin, extent.XMax, extent.YMin, extent.YMax))

    fields = [f.name for f in arcpy.ListFields(path)]
    print(u"  [資訊] 欄位（%d 個）：%s" % (len(fields), u", ".join(fields)))
    hints = [n for n in fields if any(k in n.lower() for k in _PARCEL_FIELD_HINTS)]
    if hints:
        print(u"  [資訊] 地號/地段候選欄位：%s" % u", ".join(hints))
        print(u"         下需求時可直接指定欄位名（definition_query 已真機驗證）。")
    else:
        print(u"  [WARN] 找不到像地號/地段的欄位名。")
        print(u"         對策：先用 MCP 工具 list_layers_detailed(include_fields=True) "
              u"看完整欄位，或在下需求時說明要保留哪些屬性。")

    if ext == ".shp":
        long_names = [n for n in fields if len(n) >= 10]
        if long_names:
            print(u"  [WARN] .shp 欄位名上限 10 字元，中文名極可能已被截斷：%s"
                  % u", ".join(long_names))
        print(u"  [WARN] .shp 不保留中文欄位語意，重要屬性建議改 .mdb/.gdb 載體。")

    print(u"  [規模] 圖徵數 %d；10 公里緩衝區可能涵蓋極大量圖徵，"
          u"ArcMap 10.4.1 單執行緒會慢，建議先用一小段軌道試跑。" % count)
    print(u"-" * 64)
    print(u"  結論：%s" % (u"有 FAIL，先排除再進行" if fails else u"格式可讀；依上述 WARN 調整後即可進入流程"))
    return 1 if fails else 0


def _library_context(path):
    """判斷路徑是否落在地理資料庫內。

    回傳 (lib_ext, lib_root, is_root)：
      lib_ext  — 庫副檔名（.mdb/.gdb/.accdb），不在庫內則 None
      lib_root — 庫根目錄路徑
      is_root  — 路徑是否就指到庫根本身（而非庫內要素類）
    """
    prefix = u"\\\\" if path.startswith(u"\\\\") else u""
    parts = [p for p in path.replace(u"/", u"\\").split(u"\\") if p]
    for i in range(len(parts) - 1, -1, -1):
        low = parts[i].lower()
        for candidate in (u".mdb", u".gdb", u".accdb"):
            if low.endswith(candidate):
                root = prefix + u"\\".join(parts[: i + 1])
                return candidate, root, i == len(parts) - 1
    return None, None, False


def _list_children(arcpy, root):
    try:
        return [c.name for c in arcpy.Describe(root).children]
    except Exception:
        return []


def _sr_wkid(sr):
    for attr in ("factoryCode", "PCSCode", "GCSCode"):
        value = getattr(sr, attr, None)
        if value not in (None, 0):
            return value
    return u"未知"


def _short(exc):
    text = u"%s" % exc
    return text if len(text) <= 120 else text[:117] + u"..."


# ------------------------------------------------------------- check-kml 分支
def _check_kml(path):
    """軌道 KML/KMZ 避坑檢查（純 Python，Py3 亦可）。"""
    _print_header(u"軌道 KML 前置檢驗：%s" % path)
    if not os.path.exists(path):
        print(u"  [FAIL] 路徑不存在：%s" % path)
        return 1

    _warn_non_ascii_filename(path)
    ext = os.path.splitext(path)[1].lower()

    raw = None
    if ext == ".kmz":
        import zipfile
        try:
            with zipfile.ZipFile(path) as zf:
                names = [n for n in zf.namelist() if n.lower().endswith(".kml")]
                if not names:
                    print(u"  [FAIL] .kmz 裡找不到 .kml 內容。")
                    return 1
                target = "doc.kml" if "doc.kml" in names else names[0]
                raw = zf.read(target)
        except zipfile.BadZipfile:
            print(u"  [FAIL] .kmz 不是有效的 ZIP 容器。")
            return 1
    elif ext == ".kml":
        with open(path, "rb") as fh:
            raw = fh.read()
    else:
        print(u"  [FAIL] 只支援 .kml／.kmz（收到 %s）。" % ext)
        return 1

    try:
        root = ET.fromstring(raw)
    except ET.ParseError as exc:
        print(u"  [FAIL] KML 解析失敗：%s" % _short(exc))
        return 1

    placemarks = 0
    geoms = {}
    coords = []
    for elem in root.iter():
        tag = elem.tag.split(u"}")[-1]
        if tag == u"Placemark":
            placemarks += 1
        if tag in (u"Point", u"LineString", u"Polygon"):
            geoms[tag] = geoms.get(tag, 0) + 1
        if tag == u"coordinates" and elem.text:
            for triple in elem.text.split():
                parts = triple.split(u",")
                if len(parts) >= 2:
                    try:
                        coords.append((float(parts[0]), float(parts[1])))
                    except ValueError:
                        pass
    pm_count = placemarks

    print(u"  [資訊] Placemark 數：%d" % pm_count)
    if geoms:
        print(u"  [資訊] 幾何類型：%s" % u", ".join(
            u"%s×%d" % (k, v) for k, v in sorted(geoms.items())))
    else:
        print(u"  [WARN] 沒有解析到 Point/LineString/Polygon，可能不是軌道資料。")

    if coords:
        lons = [c[0] for c in coords]
        lats = [c[1] for c in coords]
        in_range = (-180 <= min(lons) and max(lons) <= 180
                    and -90 <= min(lats) and max(lats) <= 90)
        print(u"  [資訊] 座標範圍：經度 %.5f~%.5f ｜ 緯度 %.5f~%.5f ｜ 座標點 %d"
              % (min(lons), max(lons), min(lats), max(lats), len(coords)))
        if in_range:
            print(u"  [PASS] 座標落在 WGS84（EPSG:4326）範圍內——與 KML 規範一致。")
        else:
            print(u"  [WARN] 座標超出經緯度合法範圍，可能不是 WGS84，請確認來源。")

    print(u"  [提醒] KML 匯入走 add_layer→KMLToLayer：")
    print(u"         · 匯入後的圖層名以 read_state 實際回報為準（可能與檔名不同）；")
    print(u"         · 多資料夾的 KML 會產生多個圖層，Buffer 前先確認選到軌道線圖層；")
    print(u"         · 軌道線在 WGS84，地籍圖在投影系時，Buffer 用「10000 meter」"
              u"仍以軌道自身座標系解釋，交集結果請在產出後抽查 1-2 筆。")
    print(u"  [規模] 座標點 %d；全線一次 10 公里緩衝在 ArcMap 10.4.1 上會很慢，"
          u"建議先截一小段試跑。" % len(coords))
    return 0


def main(argv):
    if len(argv) != 3 or argv[1] not in (u"check", u"check-kml"):
        print(__doc__)
        return 2
    if argv[1] == u"check":
        return _check_cadastral(argv[2])
    return _check_kml(argv[2])


if __name__ == u"__main__":
    sys.exit(main([u"%s" % a for a in sys.argv]))
