"""真機驗收腳本共用的 ArcMap Py2.7 子片段（polygon 生成／五項驗收）。

被 realmachine_spec_s3_chain_acceptance.py 等真機驗收腳本引用，避免同一份
Py2 程式碼在多個驗收腳本裡重複漂移。純 ASCII 路徑工作區由呼叫端負責
（ArcMap 10.4 的 arcpy.Polygon 在中文路徑下會 UnicodeDecodeError）。
"""
from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

# 就地生成兩個重疊多邊形（poly_a ⊃ poly_b 的重疊區），CRS 4326。
# 由 argv 傳入工作區，避免把路徑寫進腳本字面值。
POLYGON_SETUP = '''# -*- coding: utf-8 -*-
import os, sys, arcpy
ws = sys.argv[1]
sr = arcpy.SpatialReference(4326)
def make(name, coords):
    out = os.path.join(ws, name)
    if arcpy.Exists(out):
        arcpy.Delete_management(out)
    arcpy.CreateFeatureclass_management(ws, name, "POLYGON", spatial_reference=sr)
    arr = arcpy.Array()
    for x, y in coords:
        arr.add(arcpy.Point(x, y))
    with arcpy.da.InsertCursor(out, ["SHAPE@"]) as cur:
        cur.insertRow([arcpy.Polygon(arr)])
make("poly_a.shp", [(0.0, 0.0), (2.0, 0.0), (2.0, 2.0), (0.0, 2.0)])
make("poly_b.shp", [(1.0, 1.0), (3.0, 1.0), (3.0, 3.0), (1.0, 3.0)])
print("SETUP_OK")
'''

# 五項驗收：幾何／CRS／欄位／輸出／原始資料未變更。
FIVE_CHECKS = '''# -*- coding: utf-8 -*-
import hashlib, json, os, sys, arcpy
ws = sys.argv[1]
targets = json.loads(sys.argv[2])
sources = json.loads(sys.argv[3])
report = {}
def digest(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()
def inspect(path):
    # arcpy.Describe 在同一 Py2 行程的**第一次呼叫**會回傳假的 'File' 描述
    # （spatialReference 方法不存在，2026-10-16 五連實證：第一個被 Describe
    # 的目標永遠 crs=None，後續呼叫皆正常）。先以 arcpy.Exists 暖機可穩定
    # 迴避；同時順手處理目標不存在的狀況。
    exists = arcpy.Exists(path)
    if not exists:
        return {"exists": False, "fields": [], "geometry_ok": False,
                "crs": None, "prj": False, "size": 0}
    desc = arcpy.Describe(path)
    fields = [f.name for f in arcpy.ListFields(path)]
    geom_ok = False
    prj_exists = os.path.exists(os.path.splitext(path)[0] + ".prj")
    try:
        crs_name = desc.spatialReference.name
    except Exception:
        crs_name = None
    with arcpy.da.SearchCursor(path, ["SHAPE@"]) as cur:
        for (shape,) in cur:
            if shape is not None:
                geom_ok = True
                break
    return {"exists": arcpy.Exists(path), "fields": fields,
            "geometry_ok": geom_ok, "crs": crs_name, "prj": prj_exists,
            "size": os.path.getsize(path) if os.path.exists(path) else 0}
for key, path in targets.items():
    report[key] = inspect(path)
report["source_digests"] = {k: digest(v) for k, v in sources.items()}
print("VERIFY_JSON:" + json.dumps(report, ensure_ascii=False))
'''

_CRS_EXPECTED = "GCS_WGS_1984"


def _digest(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def make_polygons(work: Path, arcpy_py: str, child_env) -> tuple:
    """用 ArcMap Python 2.7 生成 poly_a/poly_b；回傳 (ok, detail)。"""
    path = work / "_polygon_setup.py"
    path.write_text(POLYGON_SETUP, encoding="utf-8")
    try:
        proc = subprocess.run([arcpy_py, str(path), str(work)],
                              capture_output=True, timeout=180,
                              env=child_env(with_src_path=False), cwd=str(work))
    except (subprocess.TimeoutExpired, OSError) as exc:
        return False, "%s: %s" % (type(exc).__name__, exc)
    out = proc.stdout.decode("utf-8", errors="replace")
    err = proc.stderr.decode("utf-8", errors="replace")
    ok = proc.returncode == 0 and "SETUP_OK" in out
    return ok, "rc=%d %s" % (proc.returncode, (err or out)[-200:])


def run_five_checks(work: Path, targets: dict, sources: dict,
                    arcpy_py: str, child_env) -> tuple:
    """五項驗收（幾何／CRS／欄位／輸出／原始資料 sha256 不變）。

    回傳 (ok, detail)；ok=False 時 detail 列出所有未過項目。
    """
    before = {k: _digest(v) for k, v in sources.items()}
    script = work / "_verify.py"
    script.write_text(FIVE_CHECKS, encoding="utf-8")
    try:
        proc = subprocess.run(
            [arcpy_py, str(script), str(work), json.dumps(targets),
             json.dumps(sources)],
            capture_output=True, timeout=240,
            env=child_env(with_src_path=False), cwd=str(work))
    except (subprocess.TimeoutExpired, OSError) as exc:
        return False, "%s: %s" % (type(exc).__name__, exc)
    out = proc.stdout.decode("utf-8", errors="replace")
    err = proc.stderr.decode("utf-8", errors="replace")
    line = ""
    for candidate in out.splitlines():
        if candidate.startswith("VERIFY_JSON:"):
            line = candidate[len("VERIFY_JSON:"):]
            break
    if not line:
        return False, "rc=%d no VERIFY_JSON: %s" % (proc.returncode, (err or out)[-200:])
    try:
        rep = json.loads(line)
    except ValueError as exc:
        return False, "bad JSON: %s" % exc

    problems = []
    for key in ("buffer", "clip", "inter"):
        info = rep.get(key, {})
        if not info.get("geometry_ok"):
            problems.append("%s geometry" % key)
        if info.get("crs") != _CRS_EXPECTED:
            problems.append("%s crs=%s prj=%s" % (key, info.get("crs"),
                                                  info.get("prj")))
        if not info.get("exists") or not info.get("size"):
            problems.append("%s output missing/empty" % key)
    for key in ("buffer", "clip"):
        if not rep.get(key, {}).get("fields"):
            problems.append("%s fields empty" % key)
    for name, digest in before.items():
        if rep.get("source_digests", {}).get(name) != digest:
            problems.append("%s CHANGED" % name)

    if problems:
        return False, "; ".join(problems)
    return True, ("geometry/crs/fields/output/source-unchanged all OK "
                  "(crs=%s, fields buffer=%s clip=%s)"
                  % (rep["buffer"]["crs"], rep["buffer"]["fields"],
                     rep["clip"]["fields"]))
