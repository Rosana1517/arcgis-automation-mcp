"""可選的 ArcMap 真機 stdio 驗收；不納入一般 pytest suite。"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


async def run(seed: Path) -> dict:
    with tempfile.TemporaryDirectory(prefix="arcmap_acceptance_") as raw_dir:
        work = Path(raw_dir)
        project = work / "acceptance.mxd"
        output = work / "acceptance.pdf"
        seed_before = sha256(seed)
        shutil.copy2(seed, project)
        before = sha256(project)
        env = {k: v for k, v in os.environ.items() if not k.startswith("LLM_")}
        env.update({"ARCMAP_ALLOW_RAW_ARCPY": "0",
                    "ARCGIS_JOBS_DB": str(work / "jobs.db"),
                    "ARCGIS_PREVIEW_DIR": str(work / "previews")})
        params = StdioServerParameters(
            command=str(Path(__file__).parents[1] / ".venv-mcp" / "Scripts" / "python.exe"),
            args=[str(Path(__file__).parents[1] / "arcmap_mcp_server" / "server.py")],
            env=env,
        )
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                tools = await session.list_tools()
                health = await session.call_tool("health_check", {})
                workflow = {
                    "id": "real_machine_export",
                    "name": "Real machine export",
                    "description": "",
                    "version": 1,
                    "nodes": [
                        {"id": "read", "type": "read_state", "label": "read",
                         "params": {}, "position": {"x": 0, "y": 0}, "enabled": True},
                        {"id": "export", "type": "export_layout", "label": "export",
                         "params": {"output_path": str(output)},
                         "position": {"x": 0, "y": 100}, "enabled": True},
                    ],
                    "edges": [{"id": "edge", "source": "read", "target": "export"}],
                }
                response = await session.call_tool("run_workflow", {
                    "project_path": str(project), "workflow": workflow})
                result = response.structuredContent
        after = sha256(project)
        seed_after = sha256(seed)
        payload = result or {}
        return {
            "tool_count": len(tools.tools),
            "health": health.structuredContent,
            "workflow": payload,
            "seed_hash_before": seed_before,
            "seed_hash_after": seed_after,
            "seed_unchanged": seed_before == seed_after,
            "isolated_copy_hash_before": before,
            "isolated_copy_hash_after": after,
            "isolated_copy_revision_changed": before != after,
            "output_inside_workdir": work in output.resolve().parents,
            "output_exists": output.is_file(),
            "output_is_pdf": output.is_file() and output.read_bytes()[:4] == b"%PDF",
        }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("seed", type=Path,
                        default=Path(__file__).parents[1] / "test_assets" / "blank_seed.mxd",
                        nargs="?")
    args = parser.parse_args()
    report = asyncio.run(run(args.seed.resolve()))
    print(json.dumps(report, ensure_ascii=False, indent=2, default=str))
    checks = (report["seed_unchanged"], report["isolated_copy_revision_changed"],
              report["output_inside_workdir"],
              report["output_exists"], report["output_is_pdf"],
              report["workflow"].get("success") is True)
    return 0 if all(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
