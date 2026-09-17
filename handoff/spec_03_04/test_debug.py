# -*- coding: utf-8 -*-
"""Test read_points with CopyFeatures workaround."""
import os
import sys
import tempfile

proj = r'c:\Users\Tong\Desktop\Project 2\ArcGIS自動化操控'
sys.path.insert(0, os.path.join(proj, 'src'))
sys.path.insert(0, proj)

from arcmap_mcp_server.runner import run_in_arcmap

shp = os.path.join(proj, 'handoff', 'spec_03_04', 'fixtures', 'centroid_pts.shp').replace('\\', '/')
print('shp:', shp)
print('exists:', os.path.exists(shp))

# New approach: copy to ASCII temp path first
tmp_base = os.path.join(tempfile.gettempdir(), "arcmap_read_pts_%d" % os.getpid())
tmp_shp = os.path.join(tmp_base, "pts_read.shp")
src_norm = shp.replace('\\', '/')
dst_norm = tmp_shp.replace('\\', '/')
code = (
    "import arcpy, os\n"
    "if not os.path.exists('%(tmp_base)s'):\n"
    "    os.makedirs('%(tmp_base)s')\n"
    "arcpy.CopyFeatures_management('%(src)s', '%(dst)s')\n"
    "rows = []\n"
    "for row in arcpy.da.SearchCursor('%(dst)s', ['SHAPE@XY']):\n"
    "    rows.append(list(row[0]))\n"
    "    if len(rows) >= 3:\n"
    "        break\n"
    "set_result({'points': rows})\n"
) % {"src": src_norm, "dst": dst_norm, "n": 3, "tmp_base": tmp_base.replace('\\', '/')}

print('code:\n', code)

r = run_in_arcmap(code, python_exe=r'C:\Python27\ArcGIS10.4\python.exe', timeout_seconds=30)
print('status:', r.status)
print('data:', r.data)
if r.error:
    print('error:', r.error.get('message', '')[:300])
print('stdout:', repr(r.stdout[:200]) if r.stdout else '')
print('stderr:', repr(r.stderr[:200]) if r.stderr else '')
