# -*- coding: utf-8 -*-
"""Test read_points directly."""
import os
import sys

proj = r'c:\Users\Tong\Desktop\Project 2\ArcGIS自動化操控'
sys.path.insert(0, os.path.join(proj, 'src'))
sys.path.insert(0, proj)

from arcmap_mcp_server.runner import run_in_arcmap

shp = os.path.join(proj, 'handoff', 'spec_03_04', 'fixtures', 'centroid_pts.shp').replace('\\', '/')
print('shp:', shp)
print('exists:', os.path.exists(shp))

code = (
    "import arcpy\n"
    "rows = []\n"
    "for row in arcpy.da.SearchCursor('%s', ['SHAPE@XY']):\n"
    "    rows.append(list(row[0]))\n"
    "    if len(rows) >= 3:\n"
    "        break\n"
    "set_result({'points': rows})\n"
) % shp

print('code:\n', code)

r = run_in_arcmap(code, python_exe=r'C:\Python27\ArcGIS10.4\python.exe', timeout_seconds=30)
print('status:', r.status)
print('data:', r.data)
print('error:', r.error)
print('stdout:', repr(r.stdout[:500]) if r.stdout else '')
print('stderr:', repr(r.stderr[:500]) if r.stderr else '')
