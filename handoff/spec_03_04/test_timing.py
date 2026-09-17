# -*- coding: utf-8 -*-
"""Debug inside_pts timing issue."""
import os
import sys
import tempfile
import json
import time

proj = r'c:\Users\Tong\Desktop\Project 2\ArcGIS自動化操控'
sys.path.insert(0, os.path.join(proj, 'src'))
sys.path.insert(0, proj)

from arcgis_automation.adapters.arcpy_legacy_bridge_adapter import ArcMapLegacyBridgeAdapter
from arcgis_automation.engine_router import ADAPTER_ARCPY_LEGACY
from arcgis_automation.jobs_store import JobsStore
from arcgis_automation.mcp_tools import MCPTools
from pathlib import Path

PY27_104 = r"C:\Python27\ArcGIS10.4\python.exe"
FIXTURES = os.path.join(proj, 'handoff', 'spec_03_04', 'fixtures')
MXD_PATH = os.path.join(FIXTURES, "spec03_fixture.mxd").replace("\\", "/")

adapter = ArcMapLegacyBridgeAdapter(python27_exe=PY27_104, timeout_seconds=120)
store = JobsStore(tempfile.mktemp())
tools = MCPTools(store, {ADAPTER_ARCPY_LEGACY: adapter}, preview_dir=Path(proj))

job_id = store.create_job(MXD_PATH, ADAPTER_ARCPY_LEGACY, {"layers_needed": ["polygons"]})

inside_out = os.path.join(FIXTURES, "inside_pts.shp").replace("\\", "/")
print("inside_out:", inside_out)
print("exists before rm:", os.path.exists(inside_out))

# Delete as rm_shp does
base, ext = os.path.splitext(inside_out)
for suffix in ["", ".shp", ".shx", ".dbf", ".prj", ".cpg", ".sbn", ".sbx",
               ".mxds", ".mxdw", ".qpj", ".ixs", ".ain", ".aih", ".atx",
               ".stat", ".fix", ".log", ".xml", ".sid", ".ntf", ".dat"]:
    p = base + suffix if suffix else inside_out
    if os.path.exists(p):
        os.remove(p)
print("exists after rm:", os.path.exists(inside_out))

# Run polygon_to_point INSIDE
r = tools.propose_change(job_id, {
    "action": "polygon_to_point",
    "input_layer": "polygons",
    "output_path": inside_out,
    "point_location": "INSIDE",
})
print("propose:", r.get("change_token") is not None)
commit_r = tools.confirm_commit(job_id, r["change_token"])
print("commit:", commit_r)

# Check immediately
print("exists after commit:", os.path.exists(inside_out))
if os.path.exists(inside_out):
    for f in os.listdir(os.path.dirname(inside_out)):
        if 'inside' in f.lower():
            sz = os.path.getsize(os.path.join(os.path.dirname(inside_out), f))
            print(f"  {f}: {sz} bytes")

    # Try point_count
    from arcmap_mcp_server.runner import run_in_arcmap
    code_gc = "import arcpy; c = arcpy.GetCount_management('%s').getOutput(0); set_result({'count': int(c)})" % inside_out
    r_gc = run_in_arcmap(code_gc, python_exe=PY27_104, timeout_seconds=30)
    print("GetCount:", r_gc.status, r_gc.data)

    # Wait 2 seconds then try again
    time.sleep(2)
    print("exists after 2s:", os.path.exists(inside_out))
    r_gc2 = run_in_arcmap(code_gc, python_exe=PY27_104, timeout_seconds=30)
    print("GetCount after 2s:", r_gc2.status, r_gc2.data)

    # Now try read_points
    tmp_base = os.path.join(tempfile.gettempdir(), "arcmap_read_pts_%d" % os.getpid())
    tmp_shp = os.path.join(tmp_base, "pts_read.shp")
    src_norm = inside_out.replace('\\', '/')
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
    r_rp = run_in_arcmap(code_rp, python_exe=PY27_104, timeout_seconds=30)
    print("ReadPoints:", r_rp.status, r_rp.data)
    if r_rp.error:
        print("  error:", r_rp.error.get('message', '')[:300])
