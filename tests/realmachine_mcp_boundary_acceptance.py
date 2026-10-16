"""KF-023 真機驗收：MCP 工具鏈的工作區路徑邊界。

背景：安全官 2026-10-15 審查（M-1）指出舊棧 MCP 鏈的 change_spec 路徑
欄位（output_path / data_path / _arcgis_bridge_xy_output_dir）未受
ARCGIS_WORKSPACE_ROOT 約束——本腳本在真機（ArcMap 10.4.1）上驗證修復：
越界路徑必須被拒絕、合法路徑必須照常成功。

四個案例（每個都走真的 MCP server + 真的 ArcMap Py2.7 子行程）：
  case1 合法 project+output（root 內）→ workflow success、PDF 落碟
  case2 project_path 在 root 外 → 結構化錯誤（WorkspaceBoundaryError）
  case3 output_path 在 root 外（confirm_commit）→ 拒絕且檔案不存在
  case4 data_path 在 root 外（propose_change add_layer）→ 拒絕

exit code 反映成敗（0=全 PASS）——2026-10-15 教訓：驗收腳本不得恆 exit 0。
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
RESULTS: list = []


def _record(case: str, status: str, reason: str = "") -> None:
    RESULTS.append({"case": case, "status": status, "reason": reason})
    print("[%s] %s %s" % (status, case, reason))


def _error_blob(payload) -> str:
    return json.dumps(payload, ensure_ascii=False, default=str)


async def run() -> None:
    if not SEED.is_file():
        _record("case0_assets", "NOT_RUN", "missing %s" % SEED)
        return
    with tempfile.TemporaryDirectory(prefix="kf023_mcp_boundary_") as raw:
        work = Path(raw)
        root = work / "workspace"
        root.mkdir()
        project = root / "acceptance.mxd"
        shutil.copy2(SEED, project)
        # case5 的合法 table_path（root 內），用來對照越界的 output_dir
        source_table = root / "coords.csv"
        source_table.write_text("name,x,y\nA,120.9,22.6\n", encoding="utf-8")
        output = root / "out.pdf"
        outside_output = work / "escape.pdf"          # root 外（同磁碟鄰居）
        outside_project = work / "escape.mxd"
        outside_data = work / "escape.shp"
        outside_dir = work / "escape_out_dir"         # root 外輸出目錄
        outside_preview = work / "escape_preview.png"  # root 外預覽檔
        # 注意：outside_* 刻意不預先建立——各 case 要斷言「拒絕後檔案/目錄
        # 不存在」，預建同名檔會讓斷言失去意義（2026-10-15 首次執行踩到）。
        for junk in (outside_project, outside_data):
            junk.write_bytes(b"x")

        env = child_env({"ARCMAP_ALLOW_RAW_ARCPY": "0",
                         "ARCGIS_WORKSPACE_ROOT": str(root),
                         "ARCGIS_JOBS_DB": str(work / "jobs.db"),
                         "ARCGIS_PREVIEW_DIR": str(work / "previews")})
        params = StdioServerParameters(
            command=str(REPO_ROOT / ".venv-mcp" / "Scripts" / "python.exe"),
            args=[str(REPO_ROOT / "arcmap_mcp_server" / "server.py")], env=env)
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()

                # case1：root 內全鏈（修復不得破壞合法路徑）
                try:
                    commit = await session.call_tool("confirm_commit", {
                        "project_path": str(project),
                        "change_spec": {"action": "export_layout",
                                        "output_path": str(output)}})
                    payload = commit.structuredContent or {}
                    ok = payload.get("status") == "success" and output.is_file()
                    _record("case1_legal_path_succeeds", "PASS" if ok else "FAIL",
                            "commit=%s output_exists=%s"
                            % (payload.get("status"), output.is_file()))
                except Exception as exc:
                    _record("case1_legal_path_succeeds", "FAIL",
                            "%s: %s" % (type(exc).__name__, exc))

                # case2：project_path 在 root 外 → 必須被拒絕
                try:
                    read = await session.call_tool("read_state", {
                        "project_path": str(outside_project)})
                    blob = _error_blob(read.structuredContent or {})
                    ok = "WorkspaceBoundaryError" in blob or "root_unset" in blob
                    _record("case2_project_outside_root_denied",
                            "PASS" if ok else "FAIL", blob[:140])
                except Exception as exc:
                    _record("case2_project_outside_root_denied", "FAIL",
                            "%s: %s" % (type(exc).__name__, exc))

                # case3：output_path 在 root 外（KF-023 核心）→ 拒絕且不落地
                try:
                    commit = await session.call_tool("confirm_commit", {
                        "project_path": str(project),
                        "change_spec": {"action": "export_layout",
                                        "output_path": str(outside_output)}})
                    payload = commit.structuredContent or {}
                    blob = _error_blob(payload)
                    ok = ("WorkspaceBoundaryError" in blob
                          and not outside_output.is_file())
                    _record("case3_output_outside_root_denied",
                            "PASS" if ok else "FAIL", blob[:140])
                except Exception as exc:
                    _record("case3_output_outside_root_denied", "FAIL",
                            "%s: %s" % (type(exc).__name__, exc))

                # case4：data_path 在 root 外（propose_change）→ 拒絕
                try:
                    propose = await session.call_tool("propose_change", {
                        "project_path": str(project),
                        "change_spec": {"action": "add_layer",
                                        "data_path": str(outside_data)}})
                    blob = _error_blob(propose.structuredContent or {})
                    ok = "WorkspaceBoundaryError" in blob
                    _record("case4_data_path_outside_root_denied",
                            "PASS" if ok else "FAIL", blob[:140])
                except Exception as exc:
                    _record("case4_data_path_outside_root_denied", "FAIL",
                            "%s: %s" % (type(exc).__name__, exc))

                # case5：output_dir 在 root 外（2026-10-16 獨立審查實證的
                # 漏網欄位）→ 拒絕。output_dir 直接是 shapefile 落點，
                # _add_xy_table 會 os.makedirs 它。
                try:
                    propose = await session.call_tool("propose_change", {
                        "project_path": str(project),
                        "change_spec": {"action": "add_xy_table",
                                        "table_path": str(source_table),
                                        "output_dir": str(outside_dir),
                                        "x_field": "x", "y_field": "y"}})
                    blob = _error_blob(propose.structuredContent or {})
                    ok = ("WorkspaceBoundaryError" in blob
                          and not outside_dir.exists())
                    _record("case5_output_dir_outside_root_denied",
                            "PASS" if ok else "FAIL", blob[:140])
                except Exception as exc:
                    _record("case5_output_dir_outside_root_denied", "FAIL",
                            "%s: %s" % (type(exc).__name__, exc))

                # case6：preview_path 在 root 外（propose_change 的直接
                # tool 參數，ExportToPNG 會寫它）→ 拒絕
                try:
                    propose = await session.call_tool("propose_change", {
                        "project_path": str(project),
                        "change_spec": {"action": "export_layout",
                                        "output_path": str(work / "ok.pdf")},
                        "preview_path": str(outside_preview)})
                    blob = _error_blob(propose.structuredContent or {})
                    ok = ("WorkspaceBoundaryError" in blob
                          and not outside_preview.is_file())
                    _record("case6_preview_path_outside_root_denied",
                            "PASS" if ok else "FAIL", blob[:140])
                except Exception as exc:
                    _record("case6_preview_path_outside_root_denied", "FAIL",
                            "%s: %s" % (type(exc).__name__, exc))


def main() -> int:
    asyncio.run(run())
    print(json.dumps({"results": RESULTS}, ensure_ascii=False, indent=1))
    failed = [item for item in RESULTS if item["status"] == "FAIL"]
    print("SUMMARY: %d cases, %d FAIL" % (len(RESULTS), len(failed)))
    return 1 if failed or not RESULTS else 0


if __name__ == "__main__":
    raise SystemExit(main())
