# -*- coding: utf-8 -*-
"""KF-012/D-015：Buffer 垂直切片端到端真機驗收；不納入一般 pytest suite。

（realmachine_ 前綴不會被 pytest 收集；風格對齊 realmachine_workspace_boundary_acceptance.py。）

驅動端是 Py3（orchestrator 需要 dataclasses 等 Py3 語法，Py2.7 根本無法 import
這條鏈）；被驅動的 worker 是 ArcGIS 自帶 Python（ArcMap 10.4.1 / Py2.7）——
這正是產品實際拓撲：Py3 編排、ArcGIS 直譯器執行 GP。本機用
C:/Program Files/Python39/python.exe 驅動。

四案例：
- case1 全鏈路：preview（斷言 store 零 run）→ execute(approved_by) →
  succeeded + 事件鏈 + sequence 嚴格遞增 + 輸出落盤 + 重開 store 事件仍在
- case2 中文路徑：中文 workspace 根與中文輸出檔名，RESULT 路徑逐字元比對
- case3 OUTPUT_EXISTS 真機閘：同參數再 execute → failed + 正確錯誤碼
  + 第一次的正式輸出路徑內容未被動
- case4 digest 閘：錯 preview_digest → ExecutionValidationError + 零新 run

鐵律：任何案例都不准假造結果。資產缺失或 ArcGIS 不可用 → NOT_RUN 並附原因；
只有斷言失敗才算 FAIL。退出碼：任一 FAIL 即 1。
"""
from __future__ import print_function

import json
import os
import shutil
import sys
import tempfile

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO_ROOT, "src"))

XY_SOURCE_DIR = os.path.join(REPO_ROOT, "test_assets", "_xy_converted")
SHAPE_BASIS = "trace_points3"
SHAPE_SIDECARS = (".dbf", ".shx", ".prj", ".cpg")

_RESULTS = []


def _record(case, status, reason=""):
    _RESULTS.append({"case": case, "status": status, "reason": reason})
    print("[%s] %s %s" % (status, case, reason))


def _copy_shape_basis(destination_dir, output_stem="trace_points3"):
    """把 XY 資產（本體+邊車）複製進 destination_dir；回傳 input_layer 路徑。"""
    source_basis = os.path.join(XY_SOURCE_DIR, SHAPE_BASIS)
    input_basis = os.path.join(destination_dir, output_stem)
    shutil.copy2(source_basis + ".shp", input_basis + ".shp")
    for suffix in SHAPE_SIDECARS:
        sidecar = source_basis + suffix
        if os.path.exists(sidecar):
            shutil.copy2(sidecar, input_basis + suffix)
    return input_basis + ".shp"


def _run_count(store):
    with store._transaction() as connection:  # noqa: SLF001 - 驗收腳本斷言輔助
        return connection.execute("SELECT COUNT(*) FROM runs").fetchone()[0]


_EXPECTED_CHAIN = ["RunAccepted", "RunStarted", "Progress", "Result", "RunFinished"]


def _chain_assertions(store, run_id):
    """回傳事件鏈斷言的理由清單（空=通過）。"""
    problems = []
    replay = store.replay_events(run_id)
    types_ = [event["event_type"] for event in replay]
    expected = _EXPECTED_CHAIN
    if types_ != expected:
        problems.append("event types %r != %r" % (types_, expected))
    sequences = [event["sequence"] for event in replay]
    if sequences != list(range(1, len(sequences) + 1)):
        problems.append("sequences not strictly increasing: %r" % (sequences,))
    if replay and replay[-1]["payload"] != {"status": "succeeded"}:
        problems.append("terminal payload %r" % (replay[-1]["payload"],))
    # POC 6.3：PROGRESS 事件須含 kind/completed/total
    progress = [event for event in replay if event["event_type"] == "Progress"]
    if not progress:
        problems.append("no Progress event")
    else:
        for key in ("kind", "completed", "total"):
            if key not in progress[0]["payload"]:
                problems.append("Progress payload missing %r: %r" % (key, progress[0]["payload"],))
    return problems


def _protocol_version_problems():
    """POC 1.3：protocol_version 全事件一致。

    wire 層的權威值只有一個（worker_protocol.WORKER_PROTOCOL_VERSION），且
    decode_message() 對任何不一致直接拋錯——真機能跑完事件鏈就代表每條 wire
    訊息都通過了這道閘。這裡釘住白名單值本身。
    """
    problems = []
    from arcgis_automation.worker_protocol import WORKER_PROTOCOL_VERSION

    if WORKER_PROTOCOL_VERSION != "1.0":
        problems.append("WORKER_PROTOCOL_VERSION %r != 1.0" % (WORKER_PROTOCOL_VERSION,))
    return problems


def main():
    from arcgis_automation import composition_root
    from arcgis_automation.execution_service import ExecutionValidationError
    from arcgis_automation.run_store import RunStoreRepository

    source_shape = os.path.join(XY_SOURCE_DIR, SHAPE_BASIS + ".shp")
    if not os.path.exists(source_shape):
        _record("case0_assets", "NOT_RUN", "missing %s" % source_shape)
        return _report()

    workdir = tempfile.mkdtemp(prefix="kf012-acceptance-")
    ascii_root = os.path.join(workdir, "workspace")
    os.makedirs(ascii_root)
    db_path = os.path.join(workdir, "runs.db")
    os.environ["ARCGIS_RUN_STORE"] = db_path
    os.environ["ARCGIS_WORKSPACE_ROOT"] = ascii_root

    distance = {"value": 100, "unit": "meter"}

    # ── case1：全鏈路 ────────────────────────────────────────────────
    input_layer = _copy_shape_basis(ascii_root)
    output_path = os.path.join(ascii_root, "buffer_output.shp")
    arguments = {"input_layer": input_layer, "output_path": output_path,
                 "distance": distance}
    orchestrator = composition_root.build_buffer_orchestrator()
    try:
        preview = orchestrator.preview(arguments)
        problems = list(_protocol_version_problems())
        # POC 2.1：preview 不得在正式輸出路徑上留下任何檔案
        if os.path.exists(output_path):
            problems.append("preview created the formal output file (must be side-effect free)")
        if _run_count(RunStoreRepository(db_path)) != 0:
            problems.append("preview created a run (must be side-effect free)")
        result = orchestrator.execute(arguments, approved_by="acceptance-drill",
                                      preview_digest=preview["digest"])
        if result["status"] != "succeeded":
            problems.append("status %r" % (result["status"],))
        if not os.path.exists(output_path):
            problems.append("output file missing on disk")
        problems.extend(_chain_assertions(RunStoreRepository(db_path), result["run_id"]))
        # 重開 store（同路徑新連線）→ 事件仍在（WAL 持久性）
        reopened = RunStoreRepository(db_path)
        if len(reopened.replay_events(result["run_id"])) != len(_EXPECTED_CHAIN):
            problems.append("events lost after reopening store")
        _record("case1_full_chain", "FAIL" if problems else "PASS", "; ".join(problems))
    except Exception as exc:  # 真機例外一律記 FAIL 附原因，不吞
        _record("case1_full_chain", "FAIL", "%s: %s" % (type(exc).__name__, exc))

    # ── case2：中文路徑（POC 4.1/4.2）────────────────────────────────
    chinese_root = os.path.join(workdir, "中文工作區")
    os.makedirs(chinese_root)
    os.environ["ARCGIS_WORKSPACE_ROOT"] = chinese_root
    zh_input = _copy_shape_basis(chinese_root)
    zh_output = os.path.join(chinese_root, "緩衝輸出.shp")
    zh_arguments = {"input_layer": zh_input, "output_path": zh_output,
                    "distance": distance}
    try:
        zh_preview = orchestrator.preview(zh_arguments)
        zh_result = orchestrator.execute(zh_arguments, approved_by="acceptance-drill",
                                         preview_digest=zh_preview["digest"])
        problems = []
        if zh_result["status"] != "succeeded":
            problems.append("status %r" % (zh_result["status"],))
        problems.extend(_chain_assertions(RunStoreRepository(db_path), zh_result["run_id"]))
        replay = RunStoreRepository(db_path).replay_events(zh_result["run_id"])
        results = [event for event in replay if event["event_type"] == "Result"]
        if not results:
            problems.append("no Result event")
        else:
            path = results[0]["payload"]["outputs"][0]["path"]
            if path != zh_output:
                problems.append("RESULT path %r != %r (character-exact)" % (path, zh_output))
        if not os.path.exists(zh_output):
            problems.append("chinese output file missing on disk")
        _record("case2_chinese_path", "FAIL" if problems else "PASS", "; ".join(problems))
    except Exception as exc:
        _record("case2_chinese_path", "FAIL", "%s: %s" % (type(exc).__name__, exc))

    # ── case3：OUTPUT_EXISTS 真機閘（POC 7.1）───────────────────────
    try:
        os.environ["ARCGIS_WORKSPACE_ROOT"] = ascii_root  # case2 切走了根，先恢復
        before_size = os.path.getsize(output_path)
        repeat_preview = orchestrator.preview(arguments)
        repeat = orchestrator.execute(arguments, approved_by="acceptance-drill",
                                       preview_digest=repeat_preview["digest"])
        problems = []
        if repeat["status"] != "failed":
            problems.append("status %r != failed" % (repeat["status"],))
        replay = RunStoreRepository(db_path).replay_events(repeat["run_id"])
        errors = [event for event in replay if event["event_type"] == "Error"]
        if not errors:
            problems.append("no Error event")
        elif errors[-1]["payload"].get("normalized_error") != "OUTPUT_EXISTS":
            problems.append("normalized_error %r" % (errors[-1]["payload"],))
        if os.path.getsize(output_path) != before_size:
            problems.append("first output modified by rejected run")
        _record("case3_output_exists_gate", "FAIL" if problems else "PASS", "; ".join(problems))
    except Exception as exc:
        _record("case3_output_exists_gate", "FAIL", "%s: %s" % (type(exc).__name__, exc))

    # ── case4：digest 閘（整合層）────────────────────────────────────
    try:
        store = RunStoreRepository(db_path)
        runs_before = _run_count(store)
        orchestrator.preview(arguments)  # 真有預覽，但故意給錯 digest
        try:
            orchestrator.execute(arguments, approved_by="acceptance-drill",
                                 preview_digest="0" * 64)
        except ExecutionValidationError:
            if _run_count(RunStoreRepository(db_path)) != runs_before:
                raise AssertionError("rejected execute created a run")
            _record("case4_digest_gate", "PASS")
        else:
            raise AssertionError("wrong preview_digest was accepted")
    except Exception as exc:
        _record("case4_digest_gate", "FAIL", "%s: %s" % (type(exc).__name__, exc))

    return _report()


def _report():
    print(json.dumps({"results": _RESULTS}, ensure_ascii=False, indent=1))
    failed = [item for item in _RESULTS if item["status"] == "FAIL"]
    print("SUMMARY: %d cases, %d FAIL" % (len(_RESULTS), len(failed)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
