# -*- coding: utf-8 -*-
"""KF-016 真機收尾：取消階梯的真機驗收（Gate 1 第四項「取消」的 real_machine 缺口）。

矩陣第 10 項 cancel 此前只有 unit+integr 證據；real_machine NOT_TESTED 的理由是
「本機 Buffer 秒級完成，工時無法誠實控制」。本腳本用 **10,000 個點的 500m
Buffer** 作為誠實的長時作業——不是 sleep 偽造。500m 讓相鄰 111m 間距的點產生
重疊 union，GP 從 5m 的 ~1s 拉長到 ~16s：

  .tmp/probe_cancel_timing.py 實測（2026-10-16，500m/10k）：
    t_reg=0.26s（execute 起點登記）→ t_out=8.03s（arcpy 建出 100B 的輸出
    頭檔，即 GP 起點）→ 輸出逐批寫到 26MB → t_done=23.76s。boot≈7.8s，
    GP≈16s。固定 10s 延遲的 cancel 落在 GP 起點後 ~2s（早側餘量 2s、晚側
    13s，boot 即使慢一倍仍落 GP 內或 boot 期，兩條路徑斷言皆過）。

計時策略（2026-10-16 run1/run2 教訓）：worker 的 main() 先算出**完整事件清單**
再批次寫出（arcmap_buffer_worker.py 的 _write_events），事件不是串流——輪詢
run store 看不到「GP 進行中」。因此改為輪詢**記憶體 registry**（runtime.execute
一開始就 register，實測延遲 0.26s），登記後固定等 10s 再送 cancel。執行期間
不開第二個 store 連線；事件斷言在 join 之後用全新連線讀，此時寫入方已靜默。

兩個案例對應取消階梯（execution_runtime.cancel_run）的真機兩級：

- case1 合作取消（grace 60s）：cancel 落 GP 中段，arcpy 阻塞中無法觀測取消
  （worker docstring 明載），watcher 旗標在 GP 結束後的檢查點生效 →
  CANCEL_ACK/CLEANUP(cleaned)/FINISHED(cancelled)，輸出由 worker 的
  _discard_partial_output 清除（GP 已完成寫檔，留一半比不留更危險）。
- case2 強制取消（grace 2s）：GP 還要 ~14s，2s grace 內 FINISHED 不可能
  到達 → kill → RUN_CANCEL_TIMEOUT 鏈 + _remove_quietly 清殘留輸出 →
  "cancelled_forced"。
- case3 not_active 語義：對從未執行的 run_id 取消回 not_active。

KF-033（本腳本 run1/run2 實證）：修復前 case1 恆 FAIL——arcpy 的
Buffer_analysis 全程持 GIL，watcher 在 GP 中途收到 CANCEL_REQUEST 卻排不到
GIL，旗標遲至 GP 返回後 ~5ms 才設上，而檢查點緊隨 GP 返回在微秒級執行，
「GP 中途取消」因此降級成 succeeded（事件鏈 RunFinished{succeeded}、無
CANCEL_ACK、輸出留在磁碟）。修復（worker 檢查點前 _await_cancel 有界確認
窗口 + cancel_run 以 finished_status 辨別正常收尾）後 case1 走回設計路徑。

斷言全部走真 store 事件鏈與磁碟狀態。資產或 ArcGIS 不可用 → NOT_RUN；只有
斷言失敗才算 FAIL。退出碼：任一 FAIL/NOT_RUN 即 1。
"""
from __future__ import print_function

import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from pathlib import Path

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO_ROOT, "src"))

ARCGIS_PY = r"C:\Python27\ArcGIS10.4\python.exe"
POINT_COUNT = 10000
BUFFER_DISTANCE_METERS = 500   # 重疊 union：GP ~16s（probe 實測），10s 延遲落 GP 中段
CANCEL_DELAY_SECONDS = 10.0
SIDECARS = (".shx", ".dbf", ".prj", ".cpg")
RESULTS = []

# 就地生成 10,000 個點（CRS 4326）；工作區路徑由 argv 傳入（純 ASCII）。
_POINTS_SETUP = '''# -*- coding: utf-8 -*-
import os, sys, arcpy
ws = sys.argv[1]
n = int(sys.argv[2])
sr = arcpy.SpatialReference(4326)
out = os.path.join(ws, "cancel_points.shp")
if arcpy.Exists(out):
    arcpy.Delete_management(out)
arcpy.CreateFeatureclass_management(ws, "cancel_points.shp", "POINT", spatial_reference=sr)
with arcpy.da.InsertCursor(out, ["SHAPE@"]) as cur:
    for i in range(n):
        x = 10.0 + (i % 1000) * 0.001
        y = 10.0 + (i // 1000) * 0.001
        cur.insertRow([arcpy.Point(x, y)])
print("SETUP_OK")
'''


def _record(case, status, reason=""):
    RESULTS.append({"case": case, "status": status, "reason": reason})
    print("[%s] %s %s" % (status, case, reason))


def _make_points(work):
    path = os.path.join(work, "_points_setup.py")
    with open(path, "w") as fh:
        fh.write(_POINTS_SETUP)
    env = dict(os.environ)
    for key in ("PYTHONPATH", "PYTHONHOME"):
        env.pop(key, None)
    try:
        proc = subprocess.run([ARCGIS_PY, path, work, str(POINT_COUNT)],
                              capture_output=True, timeout=300, env=env, cwd=work)
    except (subprocess.TimeoutExpired, OSError) as exc:
        return False, "%s: %s" % (type(exc).__name__, exc)
    out = proc.stdout.decode("utf-8", "replace")
    err = proc.stderr.decode("utf-8", errors="replace")
    ok = proc.returncode == 0 and "SETUP_OK" in out
    return ok, "rc=%d %s" % (proc.returncode, (err or out)[-200:])


def _wait_registered(registry, timeout=60):
    """輪詢記憶體 registry 直到 run 登記；回傳 (run_id, handle) 或 (None, None)。

    runtime.execute 在一開始就 register（實測延遲 0.26s），此時 worker 子行程
    尚未啟動——cancel 在此之後固定延遲送達，落在 GP 中段。
    """
    deadline = time.time() + timeout
    while time.time() < deadline:
        for run_id, entry in registry._runs.items():  # noqa: SLF001 - 真機計時輔助
            return run_id, entry[0]
        time.sleep(0.02)
    return None, None


def _family_exists(output_path):
    stem = os.path.splitext(output_path)[0]
    return any(os.path.exists(p) for p in [output_path] + [stem + ext for ext in SIDECARS])


def _final_events(db_path, run_id):
    """join 之後（寫入方靜默）用全新連線讀事件鏈。"""
    connection = sqlite3.connect(str(db_path))
    connection.row_factory = sqlite3.Row
    try:
        rows = connection.execute(
            "SELECT event_type, payload_json, sequence FROM run_events "
            "WHERE run_id = ? ORDER BY sequence", (run_id,)).fetchall()
    finally:
        connection.close()
    return [{"event_type": r["event_type"], "sequence": r["sequence"],
             "payload": json.loads(r["payload_json"])} for r in rows]


def _run_cancel_case(case, grace_seconds, expected_cancel, work):
    """一個取消案例的完整流程；回傳 problems 清單（空=通過）。"""
    from arcgis_automation import composition_root

    problems = []
    db_path = Path(work) / ("runs_%s.db" % case)
    output_path = os.path.join(work, "cancel_out_%s.shp" % case)
    arguments = {"input_layer": os.path.join(work, "cancel_points.shp"),
                 "output_path": output_path,
                 "distance": {"value": BUFFER_DISTANCE_METERS, "unit": "meter"}}
    orchestrator = composition_root.build_buffer_orchestrator(run_store_path=db_path)

    preview = orchestrator.preview(arguments)
    box = {}
    thread = threading.Thread(
        target=lambda: box.update(
            result=orchestrator.execute(arguments, "cancel-drill",
                                        preview["digest"])))
    thread.start()
    run_id, handle = _wait_registered(orchestrator._runtime.registry)  # noqa: SLF001
    if run_id is None:
        thread.join(180)
        return ["run 未在 60s 內登記到 registry（execute 可能已失敗）"]

    time.sleep(CANCEL_DELAY_SECONDS)
    cancel_result = orchestrator.cancel(run_id, grace_seconds=grace_seconds)
    thread.join(180)

    # ── 斷言（cancel_run 已回傳 → 所有取消記帳皆已 durable；execute 已 join）──
    if cancel_result != expected_cancel:
        problems.append("cancel result %r != %r" % (cancel_result, expected_cancel))
    events = _final_events(db_path, run_id)
    types_ = [e["event_type"] for e in events]
    if expected_cancel == "cancelled_cooperatively":
        for required in ("CancelAcknowledged", "RunFinished"):
            if required not in types_:
                problems.append("missing %s event (types=%r)" % (required, types_))
        cleanup = [e for e in events if e["event_type"] == "Cleanup"]
        if not cleanup:
            problems.append("missing Cleanup event (types=%r)" % (types_,))
        elif cleanup[-1]["payload"].get("status") not in ("cleaned", "nothing_to_clean"):
            problems.append("Cleanup status %r" % (cleanup[-1]["payload"],))
    else:  # cancelled_forced
        errors = [e for e in events if e["event_type"] == "Error"]
        if not errors or errors[-1]["payload"].get("normalized_error") != "RUN_CANCEL_TIMEOUT":
            problems.append("no Error{RUN_CANCEL_TIMEOUT} (types=%r)" % (types_,))
        if "RunFinished" not in types_:
            problems.append("missing RunFinished after forced kill")
    finished = [e for e in events if e["event_type"] == "RunFinished"]
    if not finished or finished[-1]["payload"].get("status") != "cancelled":
        problems.append("RunFinished payload %r"
                        % (finished[-1]["payload"] if finished else None,))
    if _family_exists(output_path):
        problems.append("output family left on disk after cancel")
    if handle is not None and handle._process is not None:  # noqa: SLF001 - 真機斷言輔助
        if handle._process.poll() is None:  # noqa: SLF001
            problems.append("worker process still alive after cancel")
    return problems


def main():
    if not os.path.exists(ARCGIS_PY):
        _record("case0_assets", "NOT_RUN", "missing ArcMap python %s" % ARCGIS_PY)
        return _report()

    workdir = tempfile.mkdtemp(prefix="kf016-cancel-")
    ascii_root = os.path.join(workdir, "workspace")
    os.makedirs(ascii_root)
    os.environ["ARCGIS_WORKSPACE_ROOT"] = ascii_root

    ok, detail = _make_points(ascii_root)
    _record("case0_points_assets", "PASS" if ok else "NOT_RUN", detail)
    if not ok:
        return _report()

    try:
        problems = _run_cancel_case("cooperative", 60, "cancelled_cooperatively", ascii_root)
        _record("case1_cooperative_cancel", "FAIL" if problems else "PASS",
                "; ".join(problems) if problems
                else "cancel=cancelled_cooperatively, CANCEL_ACK+CLEANUP+"
                     "FINISHED(cancelled), output cleaned, worker exited")
    except Exception as exc:  # noqa: BLE001 - 真機例外記 FAIL 附原因，不吞
        traceback.print_exc()
        _record("case1_cooperative_cancel", "FAIL", "%s: %s" % (type(exc).__name__, exc))

    try:
        problems = _run_cancel_case("forced", 2, "cancelled_forced", ascii_root)
        _record("case2_forced_cancel", "FAIL" if problems else "PASS",
                "; ".join(problems) if problems
                else "cancel=cancelled_forced, RUN_CANCEL_TIMEOUT+FINISHED(cancelled),"
                     " output removed, worker killed")
    except Exception as exc:  # noqa: BLE001
        traceback.print_exc()
        _record("case2_forced_cancel", "FAIL", "%s: %s" % (type(exc).__name__, exc))

    try:
        from arcgis_automation import composition_root
        db_path = Path(ascii_root) / "runs_notactive.db"
        orchestrator = composition_root.build_buffer_orchestrator(run_store_path=db_path)
        result = orchestrator.cancel("never-executed-run", grace_seconds=5)
        _record("case3_not_active", "PASS" if result == "not_active" else "FAIL",
                "cancel(never-executed) -> %r" % (result,))
    except Exception as exc:  # noqa: BLE001
        traceback.print_exc()
        _record("case3_not_active", "FAIL", "%s: %s" % (type(exc).__name__, exc))

    return _report()


def _report():
    print(json.dumps({"results": RESULTS}, ensure_ascii=False, indent=1))
    failed = [r for r in RESULTS if r["status"] == "FAIL"]
    not_run = [r for r in RESULTS if r["status"] == "NOT_RUN"]
    print("SUMMARY: %d cases, %d FAIL, %d NOT_RUN" % (len(RESULTS), len(failed), len(not_run)))
    return 1 if failed or not_run or not RESULTS else 0


if __name__ == "__main__":
    sys.exit(main())
