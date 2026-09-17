# -*- coding: utf-8 -*-
"""Debug csv_points path."""
import os, sys
proj = r'c:\Users\Tong\Desktop\Project 2\ArcGIS自動化操控'
sys.path.insert(0, os.path.join(proj, 'src'))
sys.path.insert(0, proj)
from arcmap_mcp_server.runner import run_in_arcmap

shp = os.path.join(proj, 'handoff', 'spec_03_04', 'fixtures', '_xy_converted', 'csv_points.shp').replace('\\', '/')
print('csv_points path:', shp)
print('exists:', os.path.exists(shp))
if os.path.exists(shp):
    code = "import arcpy; c = arcpy.GetCount_management('%s').getOutput(0); set_result({'count': int(c)})" % shp
    r = run_in_arcmap(code, python_exe=r'C:\Python27\ArcGIS10.4\python.exe', timeout_seconds=30)
    print('count:', r.status, r.data)
    # Now try read_points
    import tempfile
    tmp_base = os.path.join(tempfile.gettempdir(), "arcmap_read_pts_%d" % os.getpid())
    tmp_shp = os.path.join(tmp_base, "pts_read.shp")
    src_norm = shp.replace('\\', '/')
    dst_norm = tmp_shp.replace('\\', '/')
    code2 = (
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
    r2 = run_in_arcmap(code2, python_exe=r'C:\Python27\ArcGIS10.4\python.exe', timeout_seconds=30)
    print('read_points:', r2.status, r2.data)
    if r2.error:
        print('error:', r2.error.get('message', '')[:300])
