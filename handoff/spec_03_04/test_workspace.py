# -*- coding: utf-8 -*-
"""Test workspace approach for read_points."""
import os
import sys
import tempfile

proj = r'c:\Users\Tong\Desktop\Project 2\ArcGIS自動化操控'
sys.path.insert(0, os.path.join(proj, 'src'))
sys.path.insert(0, proj)

from arcmap_mcp_server.runner import run_in_arcmap

shp_path = os.path.join(proj, 'handoff', 'spec_03_04', 'fixtures', 'inside_pts.shp').replace('\\', '/')
print('path:', shp_path)
print('exists:', os.path.exists(shp_path))

shp_dir = os.path.dirname(shp_path)
shp_name = os.path.basename(shp_path)
dir_norm = shp_dir.replace('\\', '/')

code = (
    "import arcpy, os\n"
    "arcpy.env.workspace = '%(dir)s'\n"
    "rows = []\n"
    "for row in arcpy.da.SearchCursor('%(name)s', ['SHAPE@XY']):\n"
    "    rows.append(list(row[0]))\n"
    "    if len(rows) >= 3:\n"
    "        break\n"
    "set_result({'points': rows})\n"
) % {"dir": dir_norm, "name": shp_name}

print('code:\n', code)

r = run_in_arcmap(code, python_exe=r'C:\Python27\ArcGIS10.4\python.exe', timeout_seconds=60)
print('status:', r.status)
print('data:', r.data)
if r.error:
    print('error:', r.error.get('message', '')[:300])
