# -*- coding: utf-8 -*-
"""KF-016：取消語意（worker 檢查點 + main() stdin watcher）。

兩個檢查點與事件序列：
- GP 之前：ACCEPTED → CANCEL_ACK → CLEANUP{nothing_to_clean} → FINISHED{cancelled}
- GP 成功之後：ACCEPTED → STARTED → PROGRESS → CANCEL_ACK →
  CLEANUP{cleaned, removed=[output]} → FINISHED{cancelled}（部分輸出已刪）

main() 的 stdin watcher 測試以事件握手（gate/applied）同步，完全不靠睡眠：
REQEUST 讀完後 watcher 才看得到 CANCEL_REQUEST，而 CANCEL_REQUEST 要等
Buffer_analysis 開跑（gate）才送達，旗標設上（applied）GP 才返回——
確定性走「GP 後取消」路徑。
"""
from __future__ import annotations

import json
import os
import sys
import threading
import types

from arcgis_automation import arcmap_buffer_worker as worker
from arcgis_automation.worker_protocol import encode_message

RUN_ID = "44444444-5555-4666-8777-888888888888"


class _FakeArcPy:
    def __init__(self):
        self.calls = []

    def Exists(self, path):
        return False

    def Buffer_analysis(self, source, output, distance):
        self.calls.append((source, output, distance))


class _AlwaysCancel:
    def cancel_requested(self):
        return True


class _NeverCancel:
    def cancel_requested(self):
        return False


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


def test_cancel_before_arcpy_emits_nothing_to_clean(tmp_path):
    input_layer, output_path = _paths(tmp_path)
    arcpy = _FakeArcPy()
    events = worker.execute_request(
        _request({"input_layer": input_layer, "output_path": output_path,
                  "distance": _distance()}),
        arcpy, workspace_root=str(tmp_path), cancel_watch=_AlwaysCancel())
    assert _types(events) == ["ACCEPTED", "CANCEL_ACK", "CLEANUP", "FINISHED"]
    assert [event["sequence"] for event in events] == [1, 2, 3, 4]
    assert events[1]["payload"] == {}
    assert events[2]["payload"] == {"status": "nothing_to_clean", "removed": [], "retained": []}
    assert events[3]["payload"] == {"status": "cancelled"}
    assert arcpy.calls == []


def test_cancel_after_arcpy_removes_partial_output(tmp_path):
    input_layer, output_path = _paths(tmp_path)
    watch = worker._CancelWatch()

    class _CancellingArcPy(_FakeArcPy):
        def Buffer_analysis(self, source, output, distance):
            with open(output, "w") as handle:  # 模擬 GP 中途的部分輸出
                handle.write("partial")
            watch.request_cancel()  # 取消在 GP 返回後的檢查點才生效
            self.calls.append((source, output, distance))

    arcpy = _CancellingArcPy()
    events = worker.execute_request(
        _request({"input_layer": input_layer, "output_path": output_path,
                  "distance": _distance()}),
        arcpy, workspace_root=str(tmp_path), cancel_watch=watch)
    assert _types(events) == ["ACCEPTED", "STARTED", "PROGRESS",
                              "CANCEL_ACK", "CLEANUP", "FINISHED"]
    assert [event["sequence"] for event in events] == [1, 2, 3, 4, 5, 6]
    assert events[4]["payload"] == {"status": "cleaned",
                                    "removed": [output_path], "retained": []}
    assert events[5]["payload"] == {"status": "cancelled"}
    assert os.path.exists(output_path) is False
    assert len(arcpy.calls) == 1


def test_cancel_after_arcpy_removes_output_family(tmp_path):
    """POC 5.4：shapefile 是一整組——只刪 .shp 會留孤兒 .shx/.dbf（ArcMap 誤載）。"""
    input_layer, output_path = _paths(tmp_path)
    watch = worker._CancelWatch()

    class _CancellingArcPy(_FakeArcPy):
        def Buffer_analysis(self, source, output, distance):
            for suffix in (".shp", ".shx", ".dbf", ".prj", ".cpg"):
                with open(os.path.splitext(output)[0] + suffix, "w") as handle:
                    handle.write("partial")
            watch.request_cancel()  # 取消在 GP 返回後的檢查點才生效
            self.calls.append((source, output, distance))

    arcpy = _CancellingArcPy()
    events = worker.execute_request(
        _request({"input_layer": input_layer, "output_path": output_path,
                  "distance": _distance()}),
        arcpy, workspace_root=str(tmp_path), cancel_watch=watch)
    stem = os.path.splitext(output_path)[0]
    for suffix in (".shp", ".shx", ".dbf", ".prj", ".cpg"):
        assert os.path.exists(stem + suffix) is False
    assert sorted(events[4]["payload"]["removed"]) == sorted(
        [output_path] + [stem + ext for ext in (".shx", ".dbf", ".prj", ".cpg")])
    assert len(arcpy.calls) == 1


def test_watch_without_cancel_keeps_normal_success_sequence(tmp_path):
    input_layer, output_path = _paths(tmp_path)
    arcpy = _FakeArcPy()
    events = worker.execute_request(
        _request({"input_layer": input_layer, "output_path": output_path,
                  "distance": _distance()}),
        arcpy, workspace_root=str(tmp_path), cancel_watch=_NeverCancel())
    assert _types(events) == ["ACCEPTED", "STARTED", "PROGRESS", "RESULT", "FINISHED"]
    assert events[-1]["payload"] == {"status": "succeeded"}
    assert len(arcpy.calls) == 1


def test_main_stdin_watcher_cancels_during_gp(monkeypatch, tmp_path):
    """main() 端到端：watcher 從 stdin 收到 CANCEL_REQUEST → 部分輸出被清掉。"""
    input_layer, output_path = _paths(tmp_path)
    request_line = json.dumps(
        {"protocol_version": "1.0", "event_type": "REQUEST", "run_id": RUN_ID,
         "sequence": 1,
         "payload": {"tool_id": "buffer",
                     "arguments": {"input_layer": input_layer,
                                   "output_path": output_path,
                                   "distance": _distance()},
                     "start_sequence": 2}},
        ensure_ascii=False).encode("utf-8")
    cancel_line = encode_message("CANCEL_REQUEST", RUN_ID, 99, {})
    gate, applied = threading.Event(), threading.Event()  # gate: GP 開跑；applied: 旗標已設

    class _ScriptedStdin:
        """REQUEST 給 main()；CANCEL_REQUEST 等 GP 開跑才送給 watcher。"""
        def __init__(self):
            self._served = 0

        def readline(self):
            self._served += 1
            if self._served == 1:
                return request_line
            if self._served == 2:
                assert gate.wait(5.0)
                return cancel_line
            return b""

    class _GpHoldingArcPy(_FakeArcPy):
        def Buffer_analysis(self, source, output, distance):
            gate.set()  # 放行 watcher 讀 CANCEL_REQUEST
            assert applied.wait(5.0)  # 等旗標真的被設上（不做睡眠競賽）
            with open(output, "w") as handle:
                handle.write("partial")
            self.calls.append((source, output, distance))

    arcpy_module = types.ModuleType("arcpy")
    fake = _GpHoldingArcPy()
    arcpy_module.Exists = lambda path: False
    arcpy_module.Buffer_analysis = fake.Buffer_analysis
    monkeypatch.setitem(sys.modules, "arcpy", arcpy_module)
    monkeypatch.setattr(worker.sys, "stdin", _ScriptedStdin())
    captured = _AsciiStdout()
    monkeypatch.setattr(worker.sys, "stdout", captured)

    real_watch_class = worker._CancelWatch

    class _SignallingWatch:
        """包裝真 _CancelWatch：旗標設上後發 applied 事件（測試儀器，非 mock 本體）。"""

        def __init__(self):
            self._inner = real_watch_class()

        def cancel_requested(self):
            return self._inner.cancel_requested()

        def request_cancel(self):
            self._inner.request_cancel()
            applied.set()

    monkeypatch.setattr(worker, "_CancelWatch", _SignallingWatch)
    worker.main()

    text = b"".join(captured.chunks).decode("utf-8")
    events = [json.loads(line) for line in text.splitlines()]
    assert _types(events) == ["ACCEPTED", "STARTED", "PROGRESS",
                              "CANCEL_ACK", "CLEANUP", "FINISHED"]
    assert events[4]["payload"] == {"status": "cleaned",
                                    "removed": [output_path], "retained": []}
    assert events[5]["payload"] == {"status": "cancelled"}
    assert os.path.exists(output_path) is False
    assert fake.calls == [(input_layer, output_path, "500 Meters")]


class _AsciiStdout:
    """收集 UTF-8 位元組輸出（_write_events 走 stdout.buffer 或 stdout）。"""

    def __init__(self):
        self.chunks = []

    def write(self, data):
        self.chunks.append(data if isinstance(data, bytes) else data.encode("utf-8"))

    def flush(self):
        return None
