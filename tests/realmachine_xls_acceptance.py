"""隔離驗證合法 .xls -> ArcMap 10.4.1 add_xy_table。"""
import asyncio
import json
import os
import shutil
import tempfile
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from pathlib import Path


async def main():
    root = Path(__file__).resolve().parents[1]
    work = Path(os.environ.get("ARCGIS_XLS_ACCEPTANCE_ROOT", "C:/Users/Tong/ai/xls_acceptance"))
    output_dir = Path(os.environ.get("ARCGIS_XLS_OUTPUT_DIR", str(work)))
    seed = root / "test_assets" / "blank_seed.mxd"
    source = work / "lon1.xls"
    fixture = root / ".tmp" / "xls_acceptance" / "lon1.xls"
    project = work / "測試專案.mxd"
    work.mkdir(parents=True, exist_ok=True)
    if not source.exists() and fixture.exists():
        shutil.copy2(fixture, source)
    if not source.exists():
        raise SystemExit("缺少隔離 .xls fixture: %s" % source)
    if not seed.exists():
        raise SystemExit("缺少真機 seed .mxd: %s" % seed)
    shutil.copy2(seed, project)
    env = {k: v for k, v in os.environ.items() if not k.startswith("LLM_")}
    env.update({"ARCMAP_ALLOW_RAW_ARCPY": "0",
                "ARCGIS_JOBS_DB": str(work / "jobs.db"),
                "ARCGIS_PREVIEW_DIR": str(work / "previews"),
                "ARCGIS_XY_STAGING_DIR": str(Path(os.environ.get("TEMP", "C:/Temp")) / "arcgis_xls_acceptance")})
    params = StdioServerParameters(command=str(root / ".venv-mcp" / "Scripts" / "python.exe"),
                                   args=[str(root / "arcmap_mcp_server" / "server.py")], env=env)
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            response = await session.call_tool("run_workflow", {
            "project_path": str(project),
            "workflow": {"id": "xls_acceptance", "name": "xls 驗收", "description": "", "version": 1,
                "nodes": [
                    {"id": "read", "type": "read_state", "label": "read", "params": {}},
                    {"id": "xy", "type": "add_xy_table", "label": "xy",
                     "params": {"layer": "xls_points", "data_path": str(source) + "\\Sheet1$",
                                "x_field": "wfood", "y_field": "wfuel", "spatial_reference": 4326,
                                "output_dir": str(output_dir)}}
                ], "edges": [{"id": "edge", "source": "read", "target": "xy"}]}})
            result = response.structuredContent or {}
    print(json.dumps({"workflow": result,
                      "source_exists": source.exists(),
                      "output_names": sorted(p.name for p in work.iterdir()),
                      "project_exists": project.exists()}, ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    asyncio.run(main())
