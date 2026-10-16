"""隔離驗證 .xls -> ArcMap 10.4.1 add_xy_table（workflow 與核准閘兩模式）。

2026-10-15 對齊修（綜合審查行動項 4）：
- env 改走最小放行集（`realmachine_common_env.child_env`）——原本把主機
  sensitive env 全量傳給 MCP/ArcMap 子行程。
- 補 `ARCGIS_WORKSPACE_ROOT`（KF-015/D-018 fail-closed 政策）並把工作目錄
  放進 `.tmp` 隔離，project/source/output 全在政策根內。
- 補 propose_change → confirm_commit 核准閘模式（原腳本只有 run_workflow）。
- 補真正的 main() 與退出碼（原腳本無退出碼＝恆 0，失敗會被上層記成 PASS）。

資產缺失一律 NOT_RUN 並附原因，不假造。退出碼：任一 FAIL/NOT_RUN 即 1。
"""
from __future__ import annotations

import asyncio
import json
import shutil
import sys
import tempfile
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

sys.path.insert(0, str(Path(__file__).resolve().parent))
from realmachine_common_env import REPO_ROOT, child_env  # noqa: E402

SEED = REPO_ROOT / "test_assets" / "blank_seed.mxd"
FIXTURE = REPO_ROOT / ".tmp" / "xls_acceptance" / "lon1.xls"
RESULTS: list = []


def _record(case: str, status: str, reason: str = "") -> None:
    RESULTS.append({"case": case, "status": status, "reason": reason})
    print("[%s] %s %s" % (status, case, reason))


async def run() -> None:
    if not SEED.is_file():
        _record("case0_assets", "NOT_RUN", "missing seed %s" % SEED)
        return
    if not FIXTURE.is_file():
        _record("case0_assets", "NOT_RUN", "missing .xls fixture %s" % FIXTURE)
        return
    tmp_root = REPO_ROOT / ".tmp"
    tmp_root.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="xls_acceptance_",
                                     dir=str(tmp_root)) as raw:
        work = Path(raw)
        project = work / "測試專案.mxd"
        source = work / "lon1.xls"
        shutil.copy2(SEED, project)
        shutil.copy2(FIXTURE, source)
        env = child_env({"ARCMAP_ALLOW_RAW_ARCPY": "0",
                         "ARCGIS_WORKSPACE_ROOT": str(work),
                         "ARCGIS_JOBS_DB": str(work / "jobs.db"),
                         "ARCGIS_PREVIEW_DIR": str(work / "previews")})
        params = StdioServerParameters(
            command=str(REPO_ROOT / ".venv-mcp" / "Scripts" / "python.exe"),
            args=[str(REPO_ROOT / "arcmap_mcp_server" / "server.py")], env=env)
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                # 模式 A：run_workflow（read_state + add_xy_table）
                response = await session.call_tool("run_workflow", {
                    "project_path": str(project),
                    "workflow": {"id": "xls_acceptance", "name": "xls 驗收",
                        "description": "", "version": 1,
                        "nodes": [
                            {"id": "read", "type": "read_state", "label": "read",
                             "params": {}},
                            {"id": "xy", "type": "add_xy_table", "label": "xy",
                             "params": {"layer": "xls_points_wf",
                                        "data_path": str(source) + "\\Sheet1$",
                                        "x_field": "wfood", "y_field": "wfuel",
                                        "spatial_reference": 4326,
                                        "output_dir": str(work)}},
                        ], "edges": [{"id": "edge", "source": "read", "target": "xy"}]}})
                wf = response.structuredContent or {}
                _record("workflow_xy_table",
                        "PASS" if wf.get("success") is True else "FAIL",
                        "success=%s" % wf.get("success"))

                # 模式 B：propose_change → confirm_commit（核准閘）
                # table_path 帶 Excel 分頁語法（ArcMap 讀 .xls 需要）；輸出目錄
                # 由 helper 從剝掉分頁語法後的 table 路徑推導（work/_xy_converted）。
                # ⚠️ propose 與 commit 刻意用不同 layer：legacy propose_change 對
                # add_xy_table 並非無副作用（會把正式輸出 shp 寫到磁碟），同 spec
                # 的 propose→commit 會在 commit 撞 ERROR 000725（KF-024）。
                spec = {"action": "add_xy_table",
                        "table_path": str(source) + "\\Sheet1$",
                        "x_field": "wfood", "y_field": "wfuel",
                        "spatial_reference": 4326, "layer": "xls_points_preview"}
                proposal = await session.call_tool("propose_change", {
                    "project_path": str(project), "change_spec": spec,
                    "preview_path": str(work / "preview.png")})
                p = proposal.structuredContent or {}
                _record("propose_change_xy_table",
                        "PASS" if p.get("success") is True else "FAIL",
                        json.dumps(p, ensure_ascii=False, default=str)[:220])
                commit = await session.call_tool("confirm_commit", {
                    "project_path": str(project),
                    "change_spec": dict(spec, layer="xls_points_commit")})
                c = commit.structuredContent or {}
                _record("confirm_commit_xy_table",
                        "PASS" if c.get("success") is True else "FAIL",
                        json.dumps(c, ensure_ascii=False, default=str)[:220])
        outputs = sorted(str(p.relative_to(work)) for p in work.rglob("*.shp"))
        print(json.dumps({"results": RESULTS, "source_exists": source.exists(),
                          "outputs": outputs}, ensure_ascii=False, indent=1,
                         default=str))


def main() -> int:
    asyncio.run(run())
    failed = [r for r in RESULTS if r["status"] == "FAIL"]
    not_run = [r for r in RESULTS if r["status"] == "NOT_RUN"]
    print("SUMMARY: %d cases, %d FAIL, %d NOT_RUN"
          % (len(RESULTS), len(failed), len(not_run)))
    return 1 if failed or not_run or not RESULTS else 0


if __name__ == "__main__":
    raise SystemExit(main())
