"""可選的 ArcMap 真機 stdio 驗收；不納入一般 pytest suite。"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import shutil
import sys
import tempfile
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

sys.path.insert(0, str(Path(__file__).resolve().parent))
from realmachine_common_env import child_env  # noqa: E402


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
        # KF-015 工作區邊界（fail closed）：project/output 都在這個暫存
        # 目錄內，root 就指到它，否則 worker 一律拒絕。env 走最小放行集
        # （安全官 M-2：不再把主機 sensitive env 傳給 MCP server 子行程）。
        env = child_env({"ARCMAP_ALLOW_RAW_ARCPY": "0",
                         "ARCGIS_WORKSPACE_ROOT": str(work),
                         "ARCGIS_JOBS_DB": str(work / "jobs.db"),
                         "ARCGIS_PREVIEW_DIR": str(work / "previews")})
        params = StdioServerParameters(
            command=str(Path(__file__).parents[1] / ".venv-mcp" / "Scripts" / "python.exe"),
            args=[str(Path(__file__).parents[1] / "arcmap_mcp_server" / "server.py")],
            env=env,
        )
        # async with 不開新作用域；先給 None 讓提前拋例時如實記 None，
        # 而不是用 NameError 蓋掉真正的失敗原因（investigator 2026-10-15）。
        result = proposal = commit = None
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
                # workflow 的 export 節點只到預覽（preview_only）——正式
                # PDF 要經核准閘：propose_change → confirm_commit（commit
                # 模板對 export_layout 走 arcpy.mapping.ExportToPDF）。
                change_spec = {"action": "export_layout",
                               "output_path": str(output)}
                # propose_change 對 export_layout 需要隔離的 preview_path
                # （模板鏈要求，無預設值）——不給會直接回錯誤。
                proposal = await session.call_tool("propose_change", {
                    "project_path": str(project), "change_spec": change_spec,
                    "preview_path": str(work / "preview.png")})
                commit = await session.call_tool("confirm_commit", {
                    "project_path": str(project), "change_spec": change_spec})
        after = sha256(project)
        seed_after = sha256(seed)
        payload = result or {}
        return {
            "tool_count": len(tools.tools),
            "health": health.structuredContent,
            "workflow": payload,
            "proposal": proposal.structuredContent,
            "commit": commit.structuredContent,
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
              report["workflow"].get("success") is True,
              # 核准閘的 propose 必須成功——2026-10-15 修：原本只記不驗，
              # propose 因缺 preview_path 失敗也會被當 PASS（證據缺口）。
              (report["proposal"] or {}).get("success") is True)
    return 0 if all(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
