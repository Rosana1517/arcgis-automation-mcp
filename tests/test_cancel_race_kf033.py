# -*- coding: utf-8 -*-
"""KF-033：真機取消競賽的回歸測試（GP 中途取消被 GIL 競賽吞掉）。

真機實測（2026-10-16，tests/realmachine_cancel_acceptance.py run1/run2）：
arcpy 的 Buffer_analysis 全程持 GIL——watcher 的 readline 雖在 GP 中途就收到
CANCEL_REQUEST 的位元組卻排不到 GIL，旗標遲至 GP 返回後 ~5ms 才設上。舊碼的
兩個檢查點在 GP 返回後微秒級執行，「GP 中途取消」因此恆降級成 succeeded，
且 cancel_run 還會把正常收尾的 FINISHED 誤報成 cancelled_cooperatively。

本檔釘住修復後的三條行為（單元內確定性模擬競賽，不靠睡眠）：
1. worker GP 後檢查點走 _await_cancel 有界窗口：旗標在 GP 開跑後才設上也
   能被忠實執行（CANCEL_ACK + CLEANUP{cleaned} + FINISHED{cancelled}，
   部分輸出連家族一起清）。
2. worker GP 前檢查點同樣走窗口：旗標在開跑後才設上（真機：cancel 在
   worker boot 期間送達）→ nothing_to_clean，GP 從不執行。
3. cancel_run 合作分支辨別 FINISHED 的 payload.status：正常收尾（succeeded/
   failed）勝出取消競賽時回 already_finished，不謊報 cancelled_cooperatively。
"""
from __future__ import annotations

import os
import threading

from arcgis_automation import arcmap_buffer_worker as worker
from arcgis_automation.execution_runtime import ExecutionRuntime
from arcgis_automation.execution_supervisor import ExecutionSupervisor
from arcgis_automation.run_store import RunStoreRepository

RUN_ID = "44444444-5555-4666-8777-888888888888"


class _FakeArcPy:
    def __init__(self):
        self.calls = []

    def Exists(self, path):
        return False

    def Buffer_analysis(self, source, output, distance):
        self.calls.append((source, output, distance))


def _request(arguments, start_sequence=1):
    return {"run_id": RUN_ID,
            "payload": {"tool_id": "buffer", "arguments": arguments,
                        "start_sequence": start_sequence}}


def _paths(tmp_path):
    return str(tmp_path / "roads.shp"), str(tmp_path / "out.shp")


def _distance():
    return {"value": 500, "unit": "meter"}


def _types(events):
    return [event["event_type"] for event in events]


def test_late_cancel_during_gp_honored_via_post_gp_ack_window(tmp_path):
    """旗標在 GP 開跑後才設上（真機 GIL 競賽）→ GP 後窗口等得到它，清輸出。"""
    input_layer, output_path = _paths(tmp_path)
    gp_entered = threading.Event()

    class _GpHoldingThenLateFlag:
        """GP 開跑後才回報取消：模擬 watcher 遲至 GP 返回後才排到 GIL 設旗。"""

        def cancel_requested(self):
            return gp_entered.is_set()

    class _PartialOutputArcPy(_FakeArcPy):
        def Buffer_analysis(self, source, output, distance):
            gp_entered.set()
            with open(output, "w") as handle:
                handle.write("partial")  # 模擬 GP 已寫出的部分輸出
            self.calls.append((source, output, distance))

    events = worker.execute_request(
        _request({"input_layer": input_layer, "output_path": output_path,
                  "distance": _distance()}),
        _PartialOutputArcPy(), workspace_root=str(tmp_path),
        cancel_watch=_GpHoldingThenLateFlag())
    assert _types(events) == ["ACCEPTED", "STARTED", "PROGRESS",
                              "CANCEL_ACK", "CLEANUP", "FINISHED"]
    assert events[4]["payload"] == {"status": "cleaned",
                                    "removed": [output_path], "retained": []}
    assert events[5]["payload"] == {"status": "cancelled"}
    assert os.path.exists(output_path) is False


def test_late_cancel_before_gp_honored_via_pre_gp_ack_window(tmp_path):
    """旗標在開跑後才設上（真機：cancel 在 worker boot 期間送達）→ GP 前窗口
    等得到它 → nothing_to_clean，GP 從不執行。"""
    input_layer, output_path = _paths(tmp_path)

    class _LateBootFlag:
        """前兩次檢查 False、之後 True：模擬 watcher 起聽後遲 ~20ms 設旗。"""

        def __init__(self):
            self._calls = 0

        def cancel_requested(self):
            self._calls += 1
            return self._calls >= 3

    arcpy = _FakeArcPy()
    events = worker.execute_request(
        _request({"input_layer": input_layer, "output_path": output_path,
                  "distance": _distance()}),
        arcpy, workspace_root=str(tmp_path), cancel_watch=_LateBootFlag())
    assert _types(events) == ["ACCEPTED", "CANCEL_ACK", "CLEANUP", "FINISHED"]
    assert events[2]["payload"] == {"status": "nothing_to_clean",
                                    "removed": [], "retained": []}
    assert events[3]["payload"] == {"status": "cancelled"}
    assert arcpy.calls == []


class _NoopWorker:
    def request(self, run_id, payload):
        return {"run_id": run_id, **payload}


class _NormallyFinishedHandle:
    """正常收尾勝出取消競賽：wait_finished 為真，但 FINISHED 帶 succeeded。"""

    def __init__(self):
        self.cancel_sequences = []
        self.killed = False

    def send_cancel(self, run_id, sequence):
        self.cancel_sequences.append(sequence)

    def wait_finished(self, timeout_seconds):
        return True

    @property
    def finished(self):
        return True

    @property
    def finished_status(self):
        return "succeeded"

    def kill(self):
        self.killed = True


def test_cancel_run_after_normal_finish_is_already_finished(tmp_path):
    """取消遲於最後檢查點：run 已正常收尾——回 already_finished（真機 run1/run2
    實測的誤報現場），不謊報 cancelled_cooperatively，也不補記、不清輸出。"""
    store = RunStoreRepository(tmp_path / "runs.db")
    run_id = store.create_run("proj", "plan", "arcmap")
    handle = _NormallyFinishedHandle()
    runtime = ExecutionRuntime(_NoopWorker(), ExecutionSupervisor(store))
    runtime.registry.register(run_id, handle, str(tmp_path / "o.shp"))
    try:
        assert runtime.cancel_run(run_id, grace_seconds=5) == "already_finished"
    finally:
        runtime.registry.unregister(run_id)
    assert handle.killed is False
    assert store.replay_events(run_id) == []


def test_cancel_run_cooperative_still_reports_cancelled(tmp_path):
    """對照：FINISHED 帶 cancelled（取消真的被檢查點執行）→ 照舊合作分支。"""
    store = RunStoreRepository(tmp_path / "runs.db")
    run_id = store.create_run("proj", "plan", "arcmap")

    class _CancelledFinishHandle(_NormallyFinishedHandle):
        @property
        def finished_status(self):
            return "cancelled"

    handle = _CancelledFinishHandle()
    runtime = ExecutionRuntime(_NoopWorker(), ExecutionSupervisor(store))
    runtime.registry.register(run_id, handle, str(tmp_path / "o.shp"))
    try:
        assert runtime.cancel_run(run_id, grace_seconds=5) == "cancelled_cooperatively"
    finally:
        runtime.registry.unregister(run_id)
