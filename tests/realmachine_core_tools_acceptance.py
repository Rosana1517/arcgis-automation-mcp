"""SPEC §66 Gate 第 6 項：add_layer / clip / intersection 的真機驗收。

2026-10-15 綜合審查行動項 3a。Gate 第 6 項「5 core tools on Golden Dataset」
此前只有 buffer 與 export_layout 有真機證據；本腳本補上其餘三個工具。

四個案例（每個都走真的 MCP server + 真的 ArcMap Py2.7 子行程）：
  case0 以 ArcMap Python 就地生成兩個重疊多邊形（poly_a / poly_b）
  case1 add_layer（propose→commit，data_path=poly_a.shp）→ 成功且 read_state 看得到
  case2 add_layer（poly_b）→ 為 clip/intersection 準備第二個圖層
  case3 clip（poly_a by poly_b）→ 成功且輸出落碟
  case4 intersection（poly_a & poly_b）→ 成功且輸出落碟

鐵律：資產／ArcGIS 不可用 → NOT_RUN 附原因；只有斷言失敗才算 FAIL。
退出碼：任一 FAIL/NOT_RUN 即 1（不得恆 0）。
"""
from __future__ import annotations

import asyncio
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

sys.path.insert(0, str(Path(__file__).resolve().parent))
from realmachine_common_env import REPO_ROOT, child_env  # noqa: E402

ARCGIS_PY = r"C:\Python27\ArcGIS10.4\python.exe"
SEED = REPO_ROOT / "test_assets" / "blank_seed.mxd"
RESULTS: list = []

_POLYGON_SETUP = '''# -*- coding: utf-8 -*-
import os, sys, arcpy
ws = sys.argv[1]  # 由 argv 傳入，避免把中文路徑寫進腳本字面值
sr = arcpy.SpatialReference(4326)
def make(name, coords):
    out = os.path.join(ws, name)
    if arcpy.Exists(out):
        arcpy.Delete_management(out)
    arcpy.CreateFeatureclass_management(ws, name, "POLYGON", spatial_reference=sr)
    arr = arcpy.Array()
    for x, y in coords:
        arr.add(arcpy.Point(x, y))
    with arcpy.da.InsertCursor(out, ["SHAPE@"]) as cur:
        cur.insertRow([arcpy.Polygon(arr)])
make("poly_a.shp", [(0.0, 0.0), (2.0, 0.0), (2.0, 2.0), (0.0, 2.0)])
make("poly_b.shp", [(1.0, 1.0), (3.0, 1.0), (3.0, 3.0), (1.0, 3.0)])
print("SETUP_OK")
'''


def _record(case: str, status: str, reason: str = "") -> None:
    RESULTS.append({"case": case, "status": status, "reason": reason})
    print("[%s] %s %s" % (status, case, reason))


def _blob(payload) -> str:
    return json.dumps(payload, ensure_ascii=False, default=str)[:520]


def _make_polygons(work: Path) -> tuple:
    """用 ArcMap 自帶 Python 2.7 生成兩個重疊多邊形；回傳 (ok, detail)。"""
    path = work / "_polygon_setup.py"
    path.write_text(_POLYGON_SETUP, encoding="utf-8")
    try:
        proc = subprocess.run([ARCGIS_PY, str(path), str(work)], capture_output=True,
                              timeout=180, env=child_env(with_src_path=False),
                              cwd=str(work))
    except (subprocess.TimeoutExpired, OSError) as exc:
        return False, "%s: %s" % (type(exc).__name__, exc)
    out = proc.stdout.decode("utf-8", errors="replace")
    err = proc.stderr.decode("utf-8", errors="replace")
    ok = proc.returncode == 0 and "SETUP_OK" in out
    return ok, ("rc=%d %s" % (proc.returncode, (err or out)[-160:]))


async def _commit(session, project: Path, spec: dict, case: str,
                  expect_output: Path | None = None) -> None:
    """propose→commit 用**同一份 spec**，斷言成功（必要時斷言輸出落碟）。

    KF-024 修復後：propose 的 GP 輸出導向正式輸出的 `_arcgis_preview` 姊妹
    目錄，因此同 spec 的 propose→commit 不再撞 ERROR 000725，且核准前磁碟上
    不會有正式產物（SPEC S2「提交不可覆寫既有輸出」「預覽成功後等待人工
    批准，批准才提交」）。本腳本因此改用真實使用者流程，並額外斷言
    propose 之後正式輸出尚不存在——那正是核准閘的核心保證。
    """
    try:
        proposal = await session.call_tool("propose_change", {
            "project_path": str(project), "change_spec": spec,
            "preview_path": str(project.parent / ("%s_preview.png" % case))})
        p = proposal.structuredContent or {}
        if p.get("success") is not True:
            _record(case, "FAIL", "propose: %s" % _blob(p))
            return
        if expect_output is not None and expect_output.exists():
            _record(case, "FAIL",
                    "propose 落地了正式輸出（KF-024 未修）：%s" % expect_output)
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
    # ⚠️ 工作區必須是純 ASCII 路徑：ArcMap 10.4 的 arcpy.Polygon 在中文路徑下
    # 會 UnicodeDecodeError（2026-10-15 實測）。中文路徑覆蓋由 csv/buffer
    # 驗收負責；本腳本專注在 GP 工具本身。
    with tempfile.TemporaryDirectory(prefix="core_tools_") as raw:
        work = Path(raw)
        project = work / "core_tools.mxd"
        import shutil

        shutil.copy2(SEED, project)
        ok, detail = _make_polygons(work)
        _record("case0_polygon_assets", "PASS" if ok else "NOT_RUN", detail)
        if not ok:
            return

        poly_a = work / "poly_a.shp"
        poly_b = work / "poly_b.shp"
        clip_out = work / "clip_out.shp"
        inter_out = work / "intersection_out.shp"
        buffer_out = work / "buffer_out.shp"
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
                await _commit(session, project,
                              {"action": "add_layer", "data_path": str(poly_a)},
                              "case1_add_layer_poly_a")
                await _commit(session, project,
                              {"action": "add_layer", "data_path": str(poly_b)},
                              "case2_add_layer_poly_b")
                # read_state 驗證兩個圖層真的進了 .mxd（commit 有存檔）
                try:
                    state = await session.call_tool("read_state",
                                                    {"project_path": str(project)})
                    s = state.structuredContent or {}
                    # _tool_result 會把 data 攤平到 top-level；workflow 路徑則
                    # 包在 state 之下——兩種形狀都吃。
                    payload = s.get("state") or s
                    layers = payload.get("layers", [])
                    has = {"poly_a", "poly_b"}.issubset(set(layers))
                    _record("case2b_layers_visible", "PASS" if has else "FAIL",
                            "layers=%s" % layers)
                except Exception as exc:
                    _record("case2b_layers_visible", "FAIL",
                            "%s: %s" % (type(exc).__name__, exc))
                await _commit(session, project,
                              {"action": "clip", "input_features": "poly_a",
                               "clip_features": "poly_b",
                               "output_path": str(clip_out)},
                              "case3_clip", expect_output=clip_out)
                await _commit(session, project,
                              {"action": "intersection", "input_features": "poly_a",
                               "join_features": "poly_b",
                               "output_path": str(inter_out)},
                              "case4_intersection", expect_output=inter_out)
                # SPEC §5 S3 固定驗收工作流：add_layer → buffer → clip →
                # export_layout。KF-024 修復前 buffer 的 propose→commit 同 spec
                # 必撞 ERROR 000725，此鏈條根本跑不起來；修復後可一次跑完。
                await _commit(session, project,
                              {"action": "buffer", "input_layer": "poly_a",
                               "output_path": str(buffer_out),
                               "distance": "0.5"},
                              "case5_buffer", expect_output=buffer_out)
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
