# -*- coding: utf-8 -*-
"""Debug why INSIDE and CSV shapefiles fail read_points."""
import os
import sys
import tempfile

proj = r'c:\Users\Tong\Desktop\Project 2\ArcGIS自動化操控'
sys.path.insert(0, os.path.join(proj, 'src'))
sys.path.insert(0, proj)

from arcmap_mcp_server.runner import run_in_arcmap

# Test with inside_pts.shp (which was created by INSIDE operation in the launcher run)
shp_inside = os.path.join(proj, 'handoff', 'spec_03_04', 'fixtures', 'inside_pts.shp').replace('\\', '/')
shp_csv = os.path.join(proj, 'handoff', 'spec_03_04', 'fixtures', 'csv_points.shp').replace('\\', '/')

for label, shp in [("inside_pts", shp_inside), ("csv_points", shp_csv)]:
    print(f"\n=== {label} ===")
    print(f"path: {shp}")
    print(f"exists: {os.path.exists(shp)}")
    if os.path.exists(shp):
        # Test GetCount
        code_gc = "import arcpy; c = arcpy.GetCount_management('%s').getOutput(0); set_result({'count': int(c)})" % shp
        r_gc = run_in_arcmap(code_gc, python_exe=r'C:\Python27\ArcGIS10.4\python.exe', timeout_seconds=30)
        print(f"GetCount: status={r_gc.status}, data={r_gc.data}")
        if r_gc.error:
            print(f"  error: {r_gc.error.get('message','')[:200]}")

        # Test read_points (new CopyFeatures approach)
        tmp_base = os.path.join(tempfile.gettempdir(), "arcmap_debug_%d" % os.getpid())
        tmp_shp = os.path.join(tmp_base, "pts_debug.shp")
        src_norm = shp.replace('\\', '/')
        dst_norm = tmp_shp.replace('\\', '/')
        code_rp = (
            "import arcpy, os\n"
            "if not os.path.exists('%(tmp)s'):\n"
            "    os.makedirs('%(tmp)s')\n"
            "arcpy.CopyFeatures_management('%(src)s', '%(dst)s')\n"
            "rows = []\n"
            "for row in arcpy.da.SearchCursor('%(dst)s', ['SHAPE@XY']):\n"
            "    rows.append(list(row[0]))\n"
            "    if len(rows) >= 3:\n"
            "        break\n"
            "set_result({'points': rows})\n"
        ) % {"src": src_norm, "dst": dst_norm, "tmp": tmp_base.replace('\\', '/')}
        r_rp = run_in_arcmap(code_rp, python_exe=r'C:\Python27\ArcGIS10.4\python.exe', timeout_seconds=30)
        print(f"ReadPoints: status={r_rp.status}, data={r_rp.data}")
        if r_rp.error:
            print(f"  error: {r_rp.error.get('message','')[:300]}")
    else:
        # Check what files exist in the fixtures dir
        fix_dir = os.path.dirname(shp)
        print(f"files in {fix_dir}:")
        for f in os.listdir(fix_dir):
            if 'pts' in f.lower() or 'point' in f.lower():
                print(f"  {f}")
