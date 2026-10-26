# -*- coding: utf-8 -*-
"""realmachine_kml_export_acceptance：kml_export 真機驗收（用戶 2026-10-18 批准）。

背景：kml_export 代碼在（arcpy_legacy_geoprocessing.py:122）但 0 次紀錄/0 產物，
本腳本補真機證據。驅動 Py3.9；真機執行 ArcMap 10.4.1 Py2.7。

已核實事實（斷言方向據此）：① 原生 LayerToKML 對 .kml 真機失敗（ERROR 000840/
000814），fallback 接管；.kmz 原生可用（ZIP：doc.kml+符號 PNG）。② 種子 mxd 的
相對路徑基準會讓 add_layer 的 dataSource 讀回時雙重化→SearchCursor cannot open，
故 case1a 先清 relativePaths。③ 隔離缺口：mcp_tools 只對 buffer/clip/intersection
注入 _preview_mode，kml_export 的 propose 直寫正式路徑，confirm 必被 OUTPUT_EXISTS 擋死。

鐵律：不准假造；資產/ArcGIS 不可用→NOT_RUN 附原因；只有斷言失敗算 FAIL；退出碼 FAIL=1。
工作區建在 .tmp 的 8.3 短路徑（全 ASCII）——Py2.7 橋接對非 ASCII 路徑會寫壞 dataSource。
"""
from __future__ import print_function

import json
import os
import shutil
import sys
import tempfile
import traceback

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO_ROOT)
sys.path.insert(0, os.path.join(REPO_ROOT, "src"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from realmachine_kml_common import (  # noqa: E402 -- 拆檔維持 300 行上限（ARCH.md §11）
    SHAPE_BASIS,
    _ascii_tmp_root,
    _copy_shape_basis,
    _first_lines,
    _kml_problems,
    _sha256,
)

PY27 = r"C:\Python27\ArcGIS10.4\python.exe"
XY_SOURCE_DIR = os.path.join(REPO_ROOT, "test_assets", "_xy_converted")
SEED_CANDIDATES = [
    os.path.join(REPO_ROOT, "test_assets", "blank_seed.mxd"),
    os.path.join(REPO_ROOT, "gui-redesign", "bridge", "workspace", "blank_seed.mxd"),
]
EVIDENCE_DIR = os.path.join(REPO_ROOT, "deliverables", "gstack", "kml-verification-2026-10-18")

_RESULTS = []


def _record(case, status, reason=""):
    _RESULTS.append({"case": case, "status": status, "reason": reason})
    print("[%s] %s %s" % (status, case, reason))


def main():
    from arcgis_automation.adapters.arcpy_legacy_bridge_adapter import ArcMapLegacyBridgeAdapter

    # ── case0 資產預檢 ────────────────────────────────────────────────
    seed = next((p for p in SEED_CANDIDATES if os.path.isfile(p)), None)
    src_shape = os.path.join(XY_SOURCE_DIR, SHAPE_BASIS + ".shp")
    if not os.path.isfile(PY27) or seed is None or not os.path.isfile(src_shape):
        _record("case0_preflight", "NOT_RUN", "py27=%s seed=%s shp=%s" %
                (os.path.isfile(PY27), seed is not None, os.path.isfile(src_shape)))
        return _report()
    _record("case0_preflight", "PASS", "py27+seed mxr(%s)+trace_points3 present" % os.path.basename(seed))

    # ── 測試工作區（8.3 全 ASCII，規避 Py2.7 中文路徑 round-trip 污染）──
    tmproot = _ascii_tmp_root(REPO_ROOT)
    if not os.path.isdir(tmproot):
        os.makedirs(tmproot)
    workdir = tempfile.mkdtemp(prefix="kml-acc-", dir=tmproot)
    ws = os.path.join(workdir, "workspace")
    os.makedirs(ws)
    os.environ["ARCGIS_WORKSPACE_ROOT"] = ws  # fail-closed 邊界政策根
    shp = _copy_shape_basis(ws, XY_SOURCE_DIR)
    mxd = os.path.join(ws, "kml_seed.mxd")
    shutil.copy2(seed, mxd)
    adapter = ArcMapLegacyBridgeAdapter(PY27, timeout_seconds=180)

    # ── case1a 斷開 mxd 的過時相對路徑基準（真機）：先設 relativePaths=False 存盤，dataSource 才保真 ──
    try:
        from arcmap_mcp_server.runner import run_in_arcmap
        fix_code = (
            "import arcpy\n"
            "mxd = arcpy.mapping.MapDocument(%r)\n"
            "mxd.relativePaths = False\n"
            "mxd.save()\n"
            "set_result({'relativePaths': bool(mxd.relativePaths), 'saved': True})\n"
            "del mxd\n"
        ) % mxd
        res = run_in_arcmap(fix_code, python_exe=PY27, timeout_seconds=120, workspace=ws)
        ok = res.status == "success" and isinstance(res.data, dict) and res.data.get("saved")
        _record("case1a_clear_relative_paths", "PASS" if ok else "FAIL",
                "status=%s data=%s err=%s" % (res.status, res.data, (res.stderr or "")[:100]))
    except Exception as exc:
        _record("case1a_clear_relative_paths", "FAIL", "%s: %s" % (type(exc).__name__, str(exc)[:150]))

    # ── case1 造含圖層的 mxd（add_layer 真機已證實能力，本案例鋪墊）───
    try:
        add_spec = {"action": "add_layer", "data_path": shp}
        adapter.propose_change(mxd, add_spec, os.path.join(ws, "preview_add.png"))
        adapter.confirm_commit(mxd, add_spec)
        state = adapter.read_state(mxd)
        names = [ln if isinstance(ln, str) else ln.get("name") for ln in state.get("layers", [])]
        if SHAPE_BASIS in names:
            _record("case1_seed_mxd_with_layer", "PASS", "layers=%r" % (names,))
        else:
            _record("case1_seed_mxd_with_layer", "FAIL", "layer missing, layers=%r" % (names,))
    except Exception as exc:
        _record("case1_seed_mxd_with_layer", "FAIL", "%s: %s" % (type(exc).__name__, exc))
        traceback.print_exc()

    layer_name = SHAPE_BASIS
    # ── case2 KML 主鏈：propose 直寫正式路徑（適配器層隔離缺失的實證）──
    kml_a = os.path.join(ws, "kml_a.kml")
    try:
        result = adapter.propose_change(mxd, {"action": "kml_export", "layer": layer_name,
                                              "output_path": kml_a},
                                        os.path.join(ws, "preview_a.png"))
        problems, info = _kml_problems(kml_a)
        if not result.get("success", True):
            problems.append("propose success=%r" % result.get("success"))
        # 適配器層 kml_export 的 propose 即寫正式檔（隔離缺失）——記錄該事實
        info["propose_wrote_formal_path"] = os.path.isfile(kml_a)
        info["propose_result"] = {k: str(v)[:120] for k, v in result.items()} if isinstance(result, dict) else str(result)[:200]
        info["kml_head"] = _first_lines(kml_a, 3)
        if problems:
            _record("case2_kml_main_chain", "FAIL", "%s | %s" % ("; ".join(problems), json.dumps(info)))
        else:
            _record("case2_kml_main_chain", "PASS", json.dumps(info, ensure_ascii=False))
    except Exception as exc:
        _record("case2_kml_main_chain", "FAIL", "%s: %s" % (type(exc).__name__, exc))
        traceback.print_exc()
    # ── case3 confirm 自撞 OUTPUT_EXISTS 閘門，原檔位元組不變 ─────────
    try:
        before = _sha256(kml_a) if os.path.isfile(kml_a) else ""
        try:
            adapter.confirm_commit(mxd, {"action": "kml_export", "layer": layer_name,
                                         "output_path": kml_a})
            after = _sha256(kml_a) if os.path.isfile(kml_a) else ""
            _record("case3_confirm_hits_exists_gate", "FAIL",
                    "confirm accepted repeat export (should be rejected)" if before == after
                    else "confirm accepted AND modified file")
        except Exception as exc:
            after = _sha256(kml_a) if os.path.isfile(kml_a) else ""
            msg = "%s: %s" % (type(exc).__name__, str(exc)[:160])
            # Py2 worker 的 _safe_repr 把中文訊息跳脫成 ASCII（u'\u5df2\u5b58\u5728'），
            # 因此同時比對未跳脫/跳脫兩種形態與 IOError 型別簽名。
            exists_gate = any(k in str(exc) for k in
                              ("EXISTS", "exists", "output", "Output", "已存在",
                               "u5df2", "u8f38", "IOError"))
            if before and before == after and exists_gate:
                _record("case3_confirm_hits_exists_gate", "PASS", "rejected by exists gate (%s), bytes unchanged" % msg)
            elif before and before == after:
                _record("case3_confirm_hits_exists_gate", "FAIL", "rejected but NOT by exists gate: %s" % msg)
            else:
                _record("case3_confirm_hits_exists_gate", "FAIL", "file changed or missing: %s" % msg)
    except Exception as exc:
        _record("case3_confirm_hits_exists_gate", "FAIL", "harness error %s: %s" % (type(exc).__name__, exc))

    # ── case4 隔離版兩段式（_preview_mode 正確配置時的完整合約）───────
    kml_b = os.path.join(ws, "kml_b.kml")
    isolated = os.path.join(ws, "isolated_preview.kml")
    try:
        adapter.propose_change(mxd, {"action": "kml_export", "layer": layer_name,
                                     "output_path": kml_b, "_preview_mode": True,
                                     "_preview_output_path": isolated},
                               os.path.join(ws, "preview_b.png"))
        problems = []
        if not os.path.isfile(isolated):
            problems.append("isolated preview file missing")
        if os.path.isfile(kml_b):
            problems.append("formal path written during preview (isolation broken)")
        if not problems:
            adapter.confirm_commit(mxd, {"action": "kml_export", "layer": layer_name,
                                         "output_path": kml_b})
            b_problems, info = _kml_problems(kml_b)
            problems.extend(b_problems)
        else:
            info = {}
        if problems:
            _record("case4_isolated_two_phase", "FAIL", "; ".join(problems))
        else:
            _record("case4_isolated_two_phase", "PASS", json.dumps(info, ensure_ascii=False))
    except Exception as exc:
        _record("case4_isolated_two_phase", "FAIL", "%s: %s" % (type(exc).__name__, exc))
        traceback.print_exc()
    # ── case5 負案例×3 ───────────────────────────────────────────────
    def _negative(case, spec, note):
        try:
            adapter.propose_change(mxd, spec, os.path.join(ws, "preview_neg.png"))
            _record(case, "FAIL", "%s：未被拒（accepted）" % note)
        except Exception as exc:
            _record(case, "PASS", "%s：被拒 %s: %s" % (note, type(exc).__name__, str(exc)[:100]))

    _negative("case5a_outside_workspace",
              {"action": "kml_export", "layer": layer_name,
               "output_path": os.path.join(REPO_ROOT, "outside_escape.kml")}, "界外輸出路徑")
    _negative("case5b_bad_extension",
              {"action": "kml_export", "layer": layer_name,
               "output_path": os.path.join(ws, "out.txt")}, ".txt 副檔名")
    _negative("case5c_missing_layer",
              {"action": "kml_export", "layer": "no_such_layer_xyz",
               "output_path": os.path.join(ws, "kml_missing.kml")}, "不存在圖層名")

    # ── case6 KMZ：真機實測原生 LayerToKML 對 .kmz 可用（.kml 才走 fallback）─
    kmz = os.path.join(ws, "kml_c.kmz")
    try:
        import zipfile
        adapter.propose_change(mxd, {"action": "kml_export", "layer": layer_name,
                                     "output_path": kmz}, os.path.join(ws, "preview_c.png"))
        problems = []
        if not os.path.isfile(kmz):
            problems.append("kmz missing")
        else:
            with open(kmz, "rb") as f:
                head = f.read(4)
            if head != b"PK\x03\x04":
                problems.append("kmz is not a ZIP (fallback wrote raw KML text)")
            else:
                z = zipfile.ZipFile(kmz)
                names = z.namelist()
                doc = next((n for n in names if n.lower().endswith(".kml")), None)
                if not doc:
                    problems.append("no doc.kml inside: %r" % (names,))
                else:
                    inner = z.read(doc).decode("utf-8", "replace")
                    marks = inner.count("<Placemark")
                    if marks < 1:
                        problems.append("no Placemark in doc.kml")
                    else:
                        _record("case6_kmz", "PASS",
                                "native LayerToKML KMZ ok: zip %d bytes, entries=%r, placemarks=%d"
                                % (os.path.getsize(kmz), names, marks))
        if problems:
            _record("case6_kmz", "FAIL", "; ".join(problems))
    except Exception as exc:
        _record("case6_kmz", "FAIL", "%s: %s" % (type(exc).__name__, str(exc)[:120]))

    # ── case7 證據留存 ───────────────────────────────────────────────
    try:
        artifacts = {}
        for label, path in (("kml_a", kml_a), ("kml_b", kml_b),
                            ("isolated_preview", isolated), ("kmz_c", kmz)):
            if os.path.isfile(path):
                item = {"path": path, "size": os.path.getsize(path),
                        "sha256": _sha256(path)}
                if not path.lower().endswith(".kmz"):
                    item["first_30_lines"] = _first_lines(path, 30)
                artifacts[label] = item
        diag = os.environ.get("ARCGIS_LEGACY_DIAGNOSTIC_LOG")
        diag_tail = []
        if diag and os.path.isfile(diag):
            with open(diag, "rb") as f:
                diag_tail = [ln for ln in f.read().decode("utf-8", "replace").splitlines()
                             if ln.strip()][-12:]
        evidence = {"results": _RESULTS, "workspace": ws, "artifacts": artifacts,
                    "worker_checkpoints_tail": diag_tail}
        if not os.path.isdir(EVIDENCE_DIR):
            os.makedirs(EVIDENCE_DIR)
        for label, item in artifacts.items():
            shutil.copy2(item["path"],
                         os.path.join(EVIDENCE_DIR, os.path.basename(item["path"])))
        for target in (os.path.join(EVIDENCE_DIR, "evidence.json"),
                       os.path.join(ws, "evidence.json")):
            with open(target, "w") as f:
                json.dump(evidence, f, ensure_ascii=False, indent=1, default=str)
        _record("case7_evidence", "PASS",
                "artifacts=%r sizes=%r evidence in %s" % (
                    sorted(artifacts), {k: v["size"] for k, v in artifacts.items()},
                    EVIDENCE_DIR))
    except Exception as exc:
        _record("case7_evidence", "FAIL", "%s: %s" % (type(exc).__name__, exc))

    return _report()


def _report():
    print(json.dumps({"results": _RESULTS}, ensure_ascii=False, indent=1))
    failed = [r for r in _RESULTS if r["status"] == "FAIL"]
    print("SUMMARY: %d cases, %d FAIL" % (len(_RESULTS), len(failed)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
