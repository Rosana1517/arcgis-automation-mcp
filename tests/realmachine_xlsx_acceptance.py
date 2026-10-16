"""隔離驗證 .xlsx -> ArcMap 10.4.1 add_xy_table（workflow 與核准閘兩模式）。

2026-10-15 對齊修（綜合審查行動項 4）：同 realmachine_xls_acceptance.py——
最小放行 env、政策根、propose→commit 核准閘、真正 main() 退出碼。

fixture 策略：優先使用既有 `.tmp/xlsx_acceptance/中文資料/座標資料.xlsx`
（已知可用的真檔）；不存在時用 openpyxl 就地生成，讓腳本可重現、不依賴
未進版控的資產。資產缺失一律 NOT_RUN 並附原因。退出碼：任一 FAIL/NOT_RUN 即 1。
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
FIXTURE = REPO_ROOT / ".tmp" / "xlsx_acceptance" / "中文資料" / "座標資料.xlsx"
ROWS = ((120.9821, 22.6407, "Test Point A"),
        (120.985, 22.642, "Test Point B"),
        (120.988, 22.645, "Test Point C"))
RESULTS: list = []


def _record(case: str, status: str, reason: str = "") -> None:
    RESULTS.append({"case": case, "status": status, "reason": reason})
    print("[%s] %s %s" % (status, case, reason))


def _ensure_workbook(path: Path) -> None:
    """既有 fixture 優先；否則以 openpyxl 生成 x/y/name 三欄的 Sheet1。"""
    if FIXTURE.is_file():
        shutil.copy2(FIXTURE, path)
        return
    from openpyxl import Workbook

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Sheet1"
    sheet.append(("x", "y", "name"))
    for row in ROWS:
        sheet.append(row)
    workbook.save(str(path))


async def run() -> None:
    if not SEED.is_file():
        _record("case0_assets", "NOT_RUN", "missing seed %s" % SEED)
        return
    tmp_root = REPO_ROOT / ".tmp"
    tmp_root.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="xlsx_acceptance_",
                                     dir=str(tmp_root)) as raw:
        work = Path(raw)
        project = work / "測試專案.mxd"
        workbook = work / "座標資料.xlsx"
        shutil.copy2(SEED, project)
        try:
            _ensure_workbook(workbook)
        except Exception as exc:  # openpyxl 缺失等 → NOT_RUN 附原因
            _record("case0_assets", "NOT_RUN",
                    "workbook unavailable: %s: %s" % (type(exc).__name__, exc))
            return
        env = child_env({"ARCMAP_ALLOW_RAW_ARCPY": "0",
                         "ARCGIS_WORKSPACE_ROOT": str(work),
                         "ARCGIS_JOBS_DB": str(work / "jobs.db"),
                         "ARCGIS_PREVIEW_DIR": str(work / "預覽")})
        params = StdioServerParameters(
            command=str(REPO_ROOT / ".venv-mcp" / "Scripts" / "python.exe"),
            args=[str(REPO_ROOT / "arcmap_mcp_server" / "server.py")], env=env)
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                # 模式 A：run_workflow（read_state + add_xy_table）
                response = await session.call_tool("run_workflow", {
                    "project_path": str(project),
                    "workflow": {"id": "xlsx_acceptance", "name": "xlsx 驗收",
                        "description": "", "version": 1,
                        "nodes": [
                            {"id": "read", "type": "read_state", "label": "read",
                             "params": {}},
                            {"id": "xy", "type": "add_xy_table", "label": "xy",
                             "params": {"layer": "xlsx_points_wf",
                                        "data_path": str(workbook) + "\\Sheet1$",
                                        "x_field": "x", "y_field": "y",
                                        "spatial_reference": 4326,
                                        "output_dir": str(work)}},
                        ], "edges": [{"id": "edge", "source": "read", "target": "xy"}]}})
                wf = response.structuredContent or {}
                _record("workflow_xy_table",
                        "PASS" if wf.get("success") is True else "FAIL",
                        "success=%s" % wf.get("success"))

                # 模式 B：propose_change → confirm_commit（核准閘）
                # ⚠️ 用 export_layout 而非 add_xy_table：模板 codegen 鏈不做
                # Excel→CSV 預處理（那是 bridge adapter 的職責），.xlsx 直送
                # ArcMap 會 ERROR 000732（KF-027）。add_xy_table 的 .xlsx 真機
                # 覆蓋由模式 A（workflow→bridge）負責。
                output = work / "acceptance.pdf"
                spec = {"action": "export_layout", "output_path": str(output)}
                proposal = await session.call_tool("propose_change", {
                    "project_path": str(project), "change_spec": spec,
                    "preview_path": str(work / "preview.png")})
                p = proposal.structuredContent or {}
                _record("propose_change_export_layout",
                        "PASS" if p.get("success") is True else "FAIL",
                        json.dumps(p, ensure_ascii=False, default=str)[:220])
                commit = await session.call_tool("confirm_commit", {
                    "project_path": str(project), "change_spec": spec})
                c = commit.structuredContent or {}
                ok = c.get("success") is True and output.is_file()
                _record("confirm_commit_export_layout", "PASS" if ok else "FAIL",
                        "success=%s pdf=%s" % (c.get("success"), output.is_file()))

                # 模式 C：模板 codegen 鏈的 .xlsx add_xy_table（KF-027）
                # 修復前：模板鏈直送 .xlsx 給 ArcMap Py2.7 → ERROR 000732，
                # 等於 .xlsx 在舊棧 MCP 鏈完全不可用。修復後轉檔在 MCP server
                # （Py3）端完成，CSV 落在 workbook 同目錄（政策根內）。
                spec_xy = {"action": "add_xy_table",
                           "table_path": str(workbook) + "\\Sheet1$",
                           "x_field": "x", "y_field": "y",
                           "spatial_reference": 4326,
                           "layer": "xlsx_points_tmpl_preview"}
                proposal = await session.call_tool("propose_change", {
                    "project_path": str(project), "change_spec": spec_xy,
                    "preview_path": str(work / "preview_xy.png")})
                p = proposal.structuredContent or {}
                _record("propose_change_xy_table_xlsx",
                        "PASS" if p.get("success") is True else "FAIL",
                        json.dumps(p, ensure_ascii=False, default=str)[:220])
                commit = await session.call_tool("confirm_commit", {
                    "project_path": str(project),
                    "change_spec": dict(spec_xy,
                                        layer="xlsx_points_tmpl_commit")})
                c = commit.structuredContent or {}
                shp = work / "_xy_converted" / "xlsx_points_tmpl_commit.shp"
                csv_derived = work / "\u5ea7\u6a19\u8cc7\u6599__xy_table.csv"
                ok = c.get("success") is True and shp.is_file()
                _record("confirm_commit_xy_table_xlsx", "PASS" if ok else "FAIL",
                        "success=%s shp=%s derived_csv=%s"
                        % (c.get("success"), shp.is_file(),
                           csv_derived.is_file()))
        outputs = sorted(str(p.relative_to(work)) for p in work.rglob("*.shp"))
        print(json.dumps({"results": RESULTS, "source_exists": workbook.exists(),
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
