"""SPEC §5 S3 固定驗收工作流的真機驗收（Gate 1 第三項）。

SPEC §5 S3：「固定驗收工作流：add_layer → buffer → clip → export_layout，
另測 intersection。」
Gate 1 第三項：「四步工作流成功，並驗證幾何、CRS、欄位、輸出與原始資料
未變更。」

兩段式，各對應一條真實執行鏈（皆為 ArcMap Py2.7 子行程實測）：

  Phase B  舊棧 MCP 工具鏈（server.py propose_change/confirm_commit）：
           逐步 propose→commit 落地整條鏈，用 adapter 參數名
           （input_features/clip_features/join_features）。每步輸出成為
           下一步的輸入（buffer 產生的 buffer_out 圖層由 commit 加入
           .mxd，供後續 clip 使用）。
  Phase A  新架構工作流鏈（MCP run_workflow → workflow executor →
           adapter）：clip / intersection 節點用**節點 schema 參數名**
           （input_layer/clip_layer/intersect_layer）。工作流節點依設計
           preview-only（JobScopedMCPTools.workflow_preview_only=True），
           產物落在 preview 目錄——這是 KF-030（參數名錯配 KeyError）
           修復後的真機路徑。
  Phase C  五項驗收（幾何／CRS／欄位／輸出／原始資料 sha256 不變）。

鐵律：資產／ArcGIS 不可用 → NOT_RUN 附原因；只有斷言失敗才算 FAIL。
退出碼：任一 FAIL/NOT_RUN 即 1（不得恆 0）。
"""
from __future__ import annotations

import asyncio
import json
import sys
import tempfile
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

sys.path.insert(0, str(Path(__file__).resolve().parent))
from realmachine_common_env import REPO_ROOT, child_env  # noqa: E402
from realmachine_verify import make_polygons, run_five_checks  # noqa: E402

ARCGIS_PY = r"C:\Python27\ArcGIS10.4\python.exe"
SEED = REPO_ROOT / "test_assets" / "blank_seed.mxd"
RESULTS: list = []


def _record(case: str, status: str, reason: str = "") -> None:
    RESULTS.append({"case": case, "status": status, "reason": reason})
    print("[%s] %s %s" % (status, case, reason))


def _blob(payload) -> str:
    return json.dumps(payload, ensure_ascii=False, default=str)[:520]


async def _commit(session, project: Path, spec: dict, case: str,
                  expect_output: Path | None = None) -> None:
    """propose→commit 同一份 spec；斷言 propose 不會落地正式輸出（核准閘）。"""
    try:
        proposal = await session.call_tool("propose_change", {
            "project_path": str(project), "change_spec": spec,
            "preview_path": str(project.parent / ("%s_preview.png" % case))})
        p = proposal.structuredContent or {}
        if p.get("success") is not True:
            _record(case, "FAIL", "propose: %s" % _blob(p))
            return
        if expect_output is not None and expect_output.exists():
            _record(case, "FAIL", "propose 落地了正式輸出（KF-024 未修）：%s" % expect_output)
            return
        commit = await session.call_tool("confirm_commit", {
            "project_path": str(project), "change_spec": spec})
        c = commit.structuredContent or {}
        ok = c.get("success") is True
        if expect_output is not None:
            ok = ok and expect_output.exists()
        detail = "success=%s" % c.get("success")
        if expect_output is not None:
            detail += " output=%s" % expect_output.exists()
        _record(case, "PASS" if ok else "FAIL", detail if ok else _blob(c))
    except Exception as exc:
        _record(case, "FAIL", "%s: %s" % (type(exc).__name__, exc))


async def run() -> None:
    if not SEED.is_file():
        _record("case0_assets", "NOT_RUN", "missing seed %s" % SEED)
        return
    if not Path(ARCGIS_PY).is_file():
        _record("case0_assets", "NOT_RUN", "missing ArcMap python %s" % ARCGIS_PY)
        return
    # ⚠️ 純 ASCII 工作區：ArcMap 10.4 的 arcpy.Polygon 在中文路徑下會
    # UnicodeDecodeError（2026-10-15 實測）。中文路徑覆蓋由 csv/buffer
    # 驗收負責；本腳本專注在 GP 鏈條與五項驗收。
    with tempfile.TemporaryDirectory(prefix="spec_s3_chain_") as raw:
        work = Path(raw)
        project = work / "spec_s3.mxd"
        import shutil

        shutil.copy2(SEED, project)
        ok, detail = make_polygons(work, ARCGIS_PY, child_env)
        _record("case0_polygon_assets", "PASS" if ok else "NOT_RUN", detail)
        if not ok:
            return

        poly_a = work / "poly_a.shp"
        poly_b = work / "poly_b.shp"
        buffer_out = work / "buffer_out.shp"
        clip_out = work / "clip_out.shp"
        inter_out = work / "intersection_out.shp"
        pdf_out = work / "layout.pdf"
        preview_dir = work / "previews"
        env = child_env({"ARCMAP_ALLOW_RAW_ARCPY": "0",
                         "ARCGIS_WORKSPACE_ROOT": str(work),
                         "ARCGIS_JOBS_DB": str(work / "jobs.db"),
                         "ARCGIS_PREVIEW_DIR": str(preview_dir)})
        params = StdioServerParameters(
            command=str(REPO_ROOT / ".venv-mcp" / "Scripts" / "python.exe"),
            args=[str(REPO_ROOT / "arcmap_mcp_server" / "server.py")], env=env)
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                # ── Phase B：舊棧 MCP 鏈，逐步落地 ──
                await _commit(session, project,
                              {"action": "add_layer", "data_path": str(poly_a)},
                              "case1_add_layer_poly_a")
                await _commit(session, project,
                              {"action": "add_layer", "data_path": str(poly_b)},
                              "case2_add_layer_poly_b")
                try:
                    state = await session.call_tool("read_state",
                                                    {"project_path": str(project)})
                    s = state.structuredContent or {}
                    payload = s.get("state") or s
                    layers = payload.get("layers", [])
                    has = {"poly_a", "poly_b"}.issubset(set(layers))
                    _record("case2b_layers_visible", "PASS" if has else "FAIL",
                            "layers=%s" % layers)
                except Exception as exc:
                    _record("case2b_layers_visible", "FAIL",
                            "%s: %s" % (type(exc).__name__, exc))
                await _commit(session, project,
                              {"action": "buffer", "input_layer": "poly_a",
                               "output_path": str(buffer_out),
                               "distance": "0.5"},
                              "case3_buffer", expect_output=buffer_out)
                await _commit(session, project,
                              {"action": "clip", "input_features": "buffer_out",
                               "clip_features": "poly_b",
                               "output_path": str(clip_out)},
                              "case4_clip", expect_output=clip_out)
                await _commit(session, project,
                              {"action": "intersection",
                               "input_features": "poly_a",
                               "join_features": "poly_b",
                               "output_path": str(inter_out)},
                              "case5_intersection", expect_output=inter_out)
                await _commit(session, project,
                              {"action": "export_layout",
                               "output_path": str(pdf_out)},
                              "case6_export_layout", expect_output=pdf_out)

                # ── Phase A：新架構工作流鏈，節點 schema 參數名 ──
                # KF-030：clip/intersection 節點的 input_layer/clip_layer/
                # intersect_layer 由 _run_action 的 _normalize_action_params
                # 正規化為 adapter 名；工作流節點 preview-only，產物在
                # preview 目錄（preview_<job>_output.shp，每個 job 一檔）。
                for case, ntype, node_params in (
                    ("case7_workflow_clip_node", "clip",
                     {"input_layer": "buffer_out", "clip_layer": "poly_b",
                      "output_path": str(work / "wf_clip_out.shp")}),
                    ("case8_workflow_intersection_node", "intersection",
                     {"input_layer": "poly_a", "intersect_layer": "poly_b",
                      "output_path": str(work / "wf_inter_out.shp")}),
                ):
                    before = set(preview_dir.glob("preview_*_output.shp"))
                    wf = {"id": "spec_s3_%s" % case, "name": case, "version": 1,
                          "nodes": [{"id": "n1", "type": ntype,
                                     "params": node_params}],
                          "edges": []}
                    try:
                        result = await session.call_tool(
                            "run_workflow",
                            {"project_path": str(project), "workflow": wf})
                        payload = result.structuredContent or {}
                        steps = payload.get("steps") or []
                        new = set(preview_dir.glob("preview_*_output.shp")) - before
                        ok = (payload.get("success") is True
                              and len(steps) == 1
                              and steps[0].get("success") is True
                              and bool(new))
                        _record(case, "PASS" if ok else "FAIL",
                                "success=%s steps=%d preview_new=%d"
                                % (payload.get("success"), len(steps), len(new))
                                if ok else _blob(payload))
                    except Exception as exc:
                        _record(case, "FAIL", "%s: %s" % (type(exc).__name__, exc))

                # ── Phase C：五項驗收 ──
                ok, detail = run_five_checks(
                    work,
                    {"buffer": str(buffer_out), "clip": str(clip_out),
                     "inter": str(inter_out)},
                    {"poly_a": str(poly_a), "poly_b": str(poly_b)},
                    ARCGIS_PY, child_env)
                _record("case9_five_checks", "PASS" if ok else "FAIL", detail)
        print(json.dumps({"results": RESULTS,
                          "outputs": sorted(p.name for p in work.glob("*.shp"))},
                         ensure_ascii=False, indent=1, default=str))


def main() -> int:
    asyncio.run(run())
    failed = [r for r in RESULTS if r["status"] == "FAIL"]
    not_run = [r for r in RESULTS if r["status"] == "NOT_RUN"]
    print("SUMMARY: %d cases, %d FAIL, %d NOT_RUN"
          % (len(RESULTS), len(failed), len(not_run)))
    return 1 if failed or not_run or not RESULTS else 0


if __name__ == "__main__":
    raise SystemExit(main())
