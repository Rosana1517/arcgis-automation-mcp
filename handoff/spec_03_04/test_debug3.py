# -*- coding: utf-8 -*-
"""Exact reproduction of verify_helpers.read_points for inside_pts."""
import os
import sys
import tempfile

proj = r'c:\Users\Tong\Desktop\Project 2\ArcGIS自動化操控'
sys.path.insert(0, os.path.join(proj, 'src'))
sys.path.insert(0, proj)

from arcmap_mcp_server.runner import run_in_arcmap

shp_path = os.path.join(proj, 'handoff', 'spec_03_04', 'fixtures', 'inside_pts.shp').replace('\\', '/')
print('Testing inside_pts.shp at:', shp_path)
print('exists:', os.path.exists(shp_path))

tmp_base = os.path.join(tempfile.gettempdir(), "arcmap_read_pts_%d" % os.getpid())
tmp_shp = os.path.join(tmp_base, "pts_read.shp")
src_norm = shp_path.replace('\\', '/')
dst_norm = tmp_shp.replace('\\', '/')
code = (
    "import arcpy, os\n"
    "if not os.path.exists('%(tmp_base)s'):\n"
    "    os.makedirs('%(tmp_base)s')\n"
    "arcpy.CopyFeatures_management('%(src)s', '%(dst)s')\n"
    "rows = []\n"
    "for row in arcpy.da.SearchCursor('%(dst)s', ['SHAPE@XY']):\n"
    "    rows.append(list(row[0]))\n"
    "    if len(rows) >= %(n)s:\n"
    "        break\n"
    "set_result({'points': rows})\n"
) % {"src": src_norm, "dst": dst_norm, "n": 3, "tmp_base": tmp_base.replace('\\', '/')}

print('code:\n', code)

r = run_in_arcmap(code, python_exe=r'C:\Python27\ArcGIS10.4\python.exe', timeout_seconds=30)
print('status:', r.status)
print('data:', r.data)
if r.error:
    print('error:', r.error.get('message', '')[:300])
else:
    print('SUCCESS - points:', r.data.get('points'))
