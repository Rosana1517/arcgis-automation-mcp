# -*- coding: utf-8 -*-
"""realmachine_kml_export_acceptance 共用的純函式 helper（拆檔維持 300 行上限）。

只放與案例邏輯無關的檔案/XML/工作區工具；案例編排與斷言留在主腳本。
"""
from __future__ import print_function

import ctypes
import hashlib
import os
import shutil
import xml.etree.ElementTree as ET

SHAPE_BASIS = "trace_points3"
SHAPE_SIDECARS = (".dbf", ".shx", ".prj", ".cpg")


def _sha256(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def _first_lines(path, count=30):
    try:
        with open(path, "rb") as f:
            text = f.read().decode("utf-8", "replace")
        return [line.rstrip("\r\n") for line in text.splitlines()[:count]]
    except Exception as exc:
        return ["<unreadable: %s: %s>" % (type(exc).__name__, exc)]


def _kml_problems(path, min_placemarks=1):
    """回傳 KML 產物問題清單（空=通過）；順便回傳判定資訊。"""
    problems = []
    if not os.path.isfile(path):
        return ["file missing: %s" % path], {}
    with open(path, "rb") as f:
        head = f.read(64)
    info = {"channel": "native LayerToKML" if head.lstrip().startswith(b"<?xml") else "pure-Python fallback",
            "size": os.path.getsize(path)}
    try:
        root = ET.parse(path).getroot()
    except Exception as exc:
        return ["XML unparseable: %s: %s" % (type(exc).__name__, exc)], info
    tag = root.tag.split("}")[-1]
    if tag != "kml":
        problems.append("root tag %r != kml" % tag)
    marks = root.findall(".//{http://www.opengis.net/kml/2.2}Placemark") or root.findall(".//Placemark")
    info["placemarks"] = len(marks)
    if len(marks) < min_placemarks:
        problems.append("placemarks %d < %d" % (len(marks), min_placemarks))
    coords = root.findall(".//{http://www.opengis.net/kml/2.2}coordinates") or root.findall(".//coordinates")
    if not coords or not (coords[0].text or "").strip():
        problems.append("no coordinate text in KML")
    else:
        info["first_coordinate"] = (coords[0].text or "").strip().split()[0][:48]
    return problems, info


def _copy_shape_basis(destination_dir, source_dir):
    src = os.path.join(source_dir, SHAPE_BASIS)
    shutil.copy2(src + ".shp", os.path.join(destination_dir, SHAPE_BASIS + ".shp"))
    for suffix in SHAPE_SIDECARS:
        if os.path.exists(src + suffix):
            shutil.copy2(src + suffix, os.path.join(destination_dir, SHAPE_BASIS + suffix))
    return os.path.join(destination_dir, SHAPE_BASIS + ".shp")


def _ascii_tmp_root(repo_root):
    """專案 .tmp 的 8.3 短路徑（全 ASCII）；Py2.7 對非 ASCII 路徑會寫壞 dataSource。"""
    buf = ctypes.create_unicode_buffer(260)
    ctypes.windll.kernel32.GetShortPathNameW(os.path.join(repo_root, ".tmp"), buf, 260)
    return buf.value
