# -*- coding: utf-8 -*-
"""ArcMap Legacy Adapter 的 add_xy_table 邏輯（從 arcpy_legacy_data_sources.py 拆出）。

跟 arcpy_legacy_data_sources.py 一樣必須是 Python 2/3 相容語法（不用型別註解、
不用 f-string），最終要跑在 ArcMap 內建的 Python 2.7 環境下。本模組自給自足，
不回頭匯入 arcpy_legacy_data_sources，避免循環匯入；需要的輔助函式與
SpatialReferenceRequiredError 都定義在這裡，再由 data_sources 重新匯出維持原
匯入路徑不變。
"""
from __future__ import unicode_literals

import codecs
import csv
import io
import os
import re
import shutil
import sys
import tempfile


# add_xy_table 接受的座標表格格式，2026-08-29 新增。
_XY_TABLE_EXTENSIONS = (".xlsx", ".xls", ".csv")


class SpatialReferenceRequiredError(Exception):
    """add_xy_table 沒有指定 spatial_reference（座標系統）。

    座標系統不能用猜的，猜錯的話每個點位都會偏移到錯的地方，而且技術上匯入
    完全不會報錯（看起來成功，實際上位置全錯）——這比直接失敗更危險，所以
    整個動作要在呼叫 arcpy 之前就明確拒絕，逼呼叫端把座標系統講清楚，不接受
    任何預設值。
    """


def xy_table_workbook_path(data_path):
    """Excel 的分頁路徑長這樣：`C:\\data\\file.xlsx\\Sheet1$`——`Sheet1$` 不是真的
    檔案系統路徑片段，`os.path.exists()` 直接檢查整串會永遠回傳 False。存在檢查
    前要先切掉分頁那一段，只驗證活頁簿本身存在；.csv 沒有這個問題，data_path
    本身就是真實檔案，原樣傳回。
    """
    lower = data_path.lower()
    for ext in (".xlsx", ".xls"):
        idx = lower.find(ext)
        if idx != -1:
            return data_path[: idx + len(ext)]
    return data_path


def add_xy_table(arcpy_module, df, change_spec):
    """把一份帶 X/Y（或經緯度）欄位的座標表格（Excel/CSV）轉成點圖層，加進地圖。

    座標系統（spatial_reference）是必填、不接受任何預設值——見
    SpatialReferenceRequiredError 的說明。輸出固定存成獨立的 .shp（不是
    暫時性的 event layer），放在來源檔案旁邊的 `_xy_converted` 子目錄，
    跟 KML 轉檔用同一種「同名重跑覆蓋」策略，存檔後圖層還在，不會因為
    程序結束就消失。
    """
    data_path = change_spec["data_path"]
    table_path = xy_table_workbook_path(data_path)
    extension = os.path.splitext(table_path)[1].lower()
    if extension not in _XY_TABLE_EXTENSIONS:
        raise IOError(
            "add_xy_table 的 data_path 副檔名不支援（只接受 .xlsx/.xls/.csv）：%s"
            % data_path
        )
    if not os.path.exists(table_path):
        raise IOError("add_xy_table 的 data_path 不存在：%s" % table_path)

    spatial_reference = change_spec.get("spatial_reference")
    if not spatial_reference:
        raise SpatialReferenceRequiredError(
            "add_xy_table 必須指定 spatial_reference（座標系統，例如 WKID "
            "整數 4326＝WGS84、3826＝TWD97 TM2），不接受任何預設值——猜錯"
            "座標系統會讓每個點位都偏移到錯的地方，而且不會報錯，比不匯入"
            "更危險：%s" % change_spec
        )

    layer_name = change_spec["layer"]
    output_base_dir = change_spec.get("output_dir") or change_spec.get(
        "_arcgis_bridge_xy_output_dir"
    )
    if not output_base_dir:
        output_base_dir = os.path.dirname(table_path)
    is_file_gdb = output_base_dir.lower().endswith(".gdb")
    if is_file_gdb:
        gdb_parent = os.path.dirname(output_base_dir)
        gdb_name = os.path.basename(output_base_dir)
        if not arcpy_module.Exists(output_base_dir):
            arcpy_module.CreateFileGDB_management(_arcgis_gp_path(gdb_parent), _arcgis_gp_path(gdb_name))
        out_dir = output_base_dir
        out_fc = os.path.join(out_dir, layer_name)
    else:
        out_dir = os.path.join(output_base_dir, "_xy_converted")
        if not os.path.exists(out_dir):
            os.makedirs(out_dir)
        out_fc = os.path.join(out_dir, layer_name + ".shp")
        if not os.path.exists(os.path.dirname(out_fc)):
            os.makedirs(os.path.dirname(out_fc))

    sr = arcpy_module.SpatialReference(spatial_reference)
    # 輸出衝突由上層 Tool validation 與 ArcPy 的明確檢查處理；
    # worker 不得以全域設定默默覆寫既有資料。
    arcpy_exists = arcpy_module.Exists(out_fc)
    if os.path.exists(out_fc) or (isinstance(arcpy_exists, bool) and arcpy_exists):
        raise IOError("輸出已存在，拒絕覆寫：%s" % out_fc)
    arcpy_module.env.overwriteOutput = False
    x_field = change_spec["x_field"]
    y_field = change_spec["y_field"]
    staging_dir = None
    if os.name == "nt" and any(ord(c) > 127 for c in out_fc):
        staging_root = os.environ.get("ARCGIS_XY_STAGING_DIR") or os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "ArcGISAutomation", "xy-staging")
        if not os.path.isdir(staging_root):
            os.makedirs(staging_root)
        staging_dir = tempfile.mkdtemp(prefix="arcmap-xy-", dir=staging_root)
    arcgis_out_fc = os.path.join(staging_dir, os.path.basename(out_fc)) if staging_dir else out_fc
    arcgis_out_fc = _arcgis_gp_path(arcgis_out_fc)
    source_table = table_path
    if staging_dir and extension == ".csv":
        source_table = os.path.join(staging_dir, os.path.basename(table_path))
        shutil.copy2(table_path, source_table)
    try:
        if extension == ".csv":
            _build_points_from_csv(arcpy_module, source_table, x_field, y_field, sr, arcgis_out_fc)
        else:
            event_lyr = arcpy_module.MakeXYEventLayer_management(
                data_path, x_field, y_field, "xy_event_lyr", sr,
            )
            previous_cwd = os.getcwd()
            try:
                os.chdir(_arcgis_gp_path(out_dir))
                arcpy_module.env.workspace = "."
                copy_target = _arcgis_gp_path(os.path.basename(arcgis_out_fc))
                arcpy_module.CopyFeatures_management(event_lyr, copy_target)
            finally:
                os.chdir(previous_cwd)
        if staging_dir:
            for suffix in (".shp", ".dbf", ".shx", ".prj", ".cpg"):
                source = os.path.splitext(arcgis_out_fc)[0] + suffix
                if os.path.exists(source):
                    shutil.copy2(source, os.path.splitext(out_fc)[0] + suffix)
    finally:
        if staging_dir:
            shutil.rmtree(staging_dir, ignore_errors=True)
    new_layer = arcpy_module.mapping.Layer(_arcgis_path(out_fc))
    arcpy_module.mapping.AddLayer(df, new_layer)
    return {"summary": "added xy table %s as layer %s" % (data_path, layer_name), "unsupported_options": []}


def _sanitize_field(col, used):
    base = re.sub(r"[^0-9A-Za-z_]", "_", col)
    if not base or base[0].isdigit():
        base = "f_" + base
    base = base[:10]
    name = base
    k = 1
    while name.lower() in used:
        suffix = "_%d" % k
        name = base[: 10 - len(suffix)] + suffix
        k += 1
    used.add(name.lower())
    return name


def _arcgis_path(path):
    if os.name != "nt" or not any(ord(char) > 127 for char in path):
        return path
    try:
        import ctypes
        buf = ctypes.create_unicode_buffer(32768)
        size = ctypes.windll.kernel32.GetShortPathNameW(path, buf, len(buf))
        return buf.value if size else path
    except Exception:
        return path


def _arcgis_gp_path(path):
    if sys.version_info[0] < 3 and isinstance(path, unicode):  # noqa: F821 -- Python 2.7 相容：unicode 只在 Py2 存在
        try:
            return path.encode("ascii").replace(chr(92), chr(47))
        except UnicodeEncodeError:
            return _arcgis_path(path)
    return path


def _build_points_from_csv(arcpy_module, csv_path, x_field, y_field, sr, out_fc):
    out_dir = _arcgis_path(os.path.dirname(out_fc))
    fc_name = os.path.basename(out_fc)
    out_fc = os.path.join(out_dir, fc_name)
    arcpy_module.CreateFeatureclass_management(out_dir, fc_name, "POINT",
                                               spatial_reference=sr)
    with open(csv_path, "rb") as fh:
        raw = fh.read()
    if raw.startswith(codecs.BOM_UTF8):
        raw = raw[len(codecs.BOM_UTF8):]
    if sys.version_info[0] >= 3:
        reader = csv.reader(io.StringIO(raw.decode("utf-8", "replace")))
        def _norm(cells):
            return [c.strip() for c in cells]
    else:
        reader = csv.reader(io.BytesIO(raw))
        def _norm(cells):
            return [c.decode("utf-8", "replace").strip() for c in cells]
    try:
        header = _norm(next(reader))
    except StopIteration:
        return
    if x_field not in header or y_field not in header:
        raise IOError(
            "add_xy_table 找不到 X/Y 欄位（x=%s、y=%s）；實際欄位：%s"
            % (x_field, y_field, ", ".join(header)))
    xi = header.index(x_field)
    yi = header.index(y_field)
    field_map = []  # (來源欄索引, shapefile 欄名)
    used = set(("fid", "shape"))
    for i, col in enumerate(header):
        if i in (xi, yi):
            continue
        name = _sanitize_field(col, used)
        arcpy_module.AddField_management(out_fc, name, "TEXT", field_length=254)
        field_map.append((i, name))
    fields = ["SHAPE@XY"] + [n for _i, n in field_map]
    with arcpy_module.da.InsertCursor(out_fc, fields) as cur:
        for raw_row in reader:
            row = _norm(raw_row)
            if len(row) <= xi or len(row) <= yi:
                continue
            try:
                x = float(row[xi])
                y = float(row[yi])
            except (ValueError, TypeError):
                continue
            values = [(x, y)]
            for si, _name in field_map:
                values.append(row[si][:254] if si < len(row) else "")
            cur.insertRow(values)
