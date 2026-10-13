"""隔離驗證 .xlsx -> bridge CSV -> ArcMap 10.4.1 add_xy_table。"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def main() -> dict:
    root = Path(__file__).parents[1]
    seed = root / "test_assets" / "blank_seed.mxd"
    work = root / ".tmp" / "xlsx_acceptance"
    work.mkdir(parents=True, exist_ok=True)
    project = work / "測試專案.mxd"
    workbook = work / "中文資料" / "座標資料.xlsx"
    shutil.copy2(seed, project)
    env = {k: v for k, v in os.environ.items() if not k.startswith("LLM_")}
    env.update({"ARCMAP_ALLOW_RAW_ARCPY": "0",
                "ARCGIS_JOBS_DB": str(work / "jobs.db"),
                "ARCGIS_PREVIEW_DIR": str(work / "預覽"),
                "ARCGIS_XY_STAGING_DIR": str(Path(tempfile.gettempdir()) / "arcgis_xy_staging_acceptance")})
    params = StdioServerParameters(command=str(root / ".venv-mcp" / "Scripts" / "python.exe"),
                                   args=[str(root / "arcmap_mcp_server" / "server.py")], env=env)
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            response = await session.call_tool("run_workflow", {
                "project_path": str(project),
                "workflow": {"id": "xlsx_acceptance", "name": "xlsx 驗收", "description": "", "version": 1,
                    "nodes": [
                        {"id": "read", "type": "read_state", "label": "read", "params": {}, "position": {"x": 0, "y": 0}, "enabled": True},
                        {"id": "xy", "type": "add_xy_table", "label": "xy",
                         "params": {"layer": "xlsx_points", "data_path": str(workbook) + "\\Sheet1$",
                                    "x_field": "x", "y_field": "y", "spatial_reference": 4326},
                         "position": {"x": 0, "y": 100}, "enabled": True}],
                    "edges": [{"id": "edge", "source": "read", "target": "xy"}]}})
            result = response.structuredContent or {}
    return {"workflow": result, "source_exists": workbook.exists(),
            "output_names": [p.name for p in workbook.parent.rglob("*")],
            "seed_exists": project.exists()}


if __name__ == "__main__":
    print(json.dumps(asyncio.run(main()), ensure_ascii=False, indent=2, default=str))
