"""隔離驗證 ArcMap 10.4.1 中文工作路徑的 CSV add_xy_table。"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

sys.path.insert(0, str(Path(__file__).resolve().parent))
from realmachine_common_env import child_env  # noqa: E402


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


async def run() -> dict:
    root = Path(__file__).parents[1]
    seed = root / "test_assets" / "blank_seed.mxd"
    csv = root / "test_assets" / "coordinates.csv"
    # 根目錄保持 ASCII；中文只放在輸入／輸出子目錄，避免 staging path 被測試
    # harness 自己污染，確實隔離「中文輸出」與「ASCII staging」兩個變因。
    with tempfile.TemporaryDirectory(prefix="arcmap_csv_", dir=str(root / ".tmp")) as raw:
        work = Path(raw)
        project = work / "測試專案.mxd"
        use_ascii = os.environ.get("CSV_ASCII_CONTROL") == "1"
        source = (work / "ASCII_data" / "coordinates.csv") if use_ascii else (work / "中文資料" / "座標資料.csv")
        shutil.copy2(seed, project)
        source.parent.mkdir()
        shutil.copy2(csv, source)
        ascii_output = source.parent
        ascii_output.mkdir(exist_ok=True)
        before = digest(seed)
        env = child_env({"ARCMAP_ALLOW_RAW_ARCPY": "0",
                         # KF-015 工作區邊界（fail closed）：project/source/
                         # staging 都在這個暫存目錄內，root 指到它，否則
                         # read_state 一律被拒絕（2026-10-15 實測教訓）。
                         "ARCGIS_WORKSPACE_ROOT": str(work),
                         "ARCGIS_JOBS_DB": str(work / "jobs.db"),
                         "ARCGIS_PREVIEW_DIR": str(work / "預覽"),
                         # 必須是完整路徑全 ASCII；專案根目錄含中文，不能只看最後一段。
                         "ARCGIS_XY_STAGING_DIR": str(Path(tempfile.gettempdir()) / "arcgis_xy_staging_acceptance")})
        params = StdioServerParameters(
            command=str(root / ".venv-mcp" / "Scripts" / "python.exe"),
            args=[str(root / "arcmap_mcp_server" / "server.py")], env=env)
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                response = await session.call_tool("run_workflow", {
                    "project_path": str(project),
                    "workflow": {
                        "id": "csv_chinese_path",
                        "name": "CSV 中文路徑驗收", "description": "", "version": 1,
                        "nodes": [{"id": "read", "type": "read_state", "label": "read",
                                   "params": {}, "position": {"x": 0, "y": 0}, "enabled": True},
                                  {"id": "xy", "type": "add_xy_table", "label": "xy",
                                   "params": {"layer": "xy_points", "data_path": str(source),
                                              "x_field": "x", "y_field": "y",
                                              "spatial_reference": 4326,
                                              "_arcgis_bridge_xy_output_dir": str(ascii_output)},
                                   "position": {"x": 0, "y": 100}, "enabled": True}],
                        "edges": [{"id": "edge", "source": "read", "target": "xy"}],
                    }})
                result = response.structuredContent or {}
        outputs = list(source.parent.rglob("*"))
        return {"workflow": result, "seed_unchanged": before == digest(seed),
                "source_exists": source.exists(), "output_names": [p.name for p in outputs]}


if __name__ == "__main__":
    report = asyncio.run(run())
    print(json.dumps(report, ensure_ascii=False, indent=2, default=str))
    # 2026-10-15 修：原本無 main、恆 exit 0——workflow 被邊界拒絕時也會
    # 被上層驗收包裝記成 PASS（假證據）。改為成敗決定 exit code。
    workflow = report.get("workflow") or {}
    ok = workflow.get("success") is True and report.get("seed_unchanged") is True
    raise SystemExit(0 if ok else 1)
