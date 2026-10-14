# -*- coding: utf-8 -*-
"""KF-016：ArcGISWorkerProcess 雙向 transport（stdin 保持開啟）。

舊版 communicate() 寫完 request 即關 stdin，取消沒有通道；新版：
- run(request) 逐行 yield stdout 事件（daemon reader 執行緒 + queue）
- send_cancel(run_id, sequence) 從同一條 stdin 寫 CANCEL_REQUEST
- wait_finished(timeout) / kill()（冪等）/ finished property

涵蓋 mock 層（管線行為）與真子程序整合層（合作取消／強制 kill 兩案例，
以 sys.executable spawn 測試自寫的假 worker——real_machine 優先於 mock）。
"""
from __future__ import annotations

import io
import sys
from unittest import mock

import pytest

from arcgis_automation.worker_process import ArcGISWorkerProcess, WorkerProcessError
from arcgis_automation.worker_protocol import encode_message


class _FakeStdin:
    def __init__(self):
        self.writes = []

    def write(self, data):
        self.writes.append(data)

    def flush(self):
        pass

    def close(self):
        pass


class _FakeStdout:
    def __init__(self, lines):
        self._lines = list(lines)

    def readline(self):
        return self._lines.pop(0) if self._lines else b""


class _FakeProcess:
    """足以騙過 transport 的 Popen 替代品（poll/wait/kill 可控）。"""

    def __init__(self, lines, returncode=0, running=True):
        self.stdin = _FakeStdin()
        self.stdout = _FakeStdout(lines)
        self.stderr = io.BytesIO(b"")
        self.returncode = returncode
        self._running = running
        self.kill_calls = 0

    def poll(self):
        return None if self._running else self.returncode

    def wait(self, timeout=None):
        self._running = False
        return self.returncode

    def kill(self):
        self.kill_calls += 1
        self._running = False


def _popen_with(lines, **kwargs):
    process = _FakeProcess(lines, **kwargs)
    return mock.patch("arcgis_automation.worker_process.subprocess.Popen",
                      return_value=process), process


def test_run_yields_valid_jsonl_and_keeps_stdin_open():
    lines = [encode_message("ACCEPTED", "run", 1, {}),
             encode_message("FINISHED", "run", 2, {"status": "succeeded"})]
    patcher, process = _popen_with(lines)
    with patcher as popen:
        events = list(ArcGISWorkerProcess("arcmap-python", "worker.py").run(
            ArcGISWorkerProcess.request("run", {})))
    assert [event["event_type"] for event in events] == ["ACCEPTED", "FINISHED"]
    assert process.stdin.writes == [ArcGISWorkerProcess.request("run", {})]
    assert "PATH" not in popen.call_args.kwargs["env"]


def test_run_rejects_non_protocol_stdout():
    patcher, _ = _popen_with([b"log noise\n"])
    with patcher:
        with pytest.raises(WorkerProcessError, match="non-protocol"):
            list(ArcGISWorkerProcess("x", "w").run(b"{}"))


def test_partial_line_at_eof_is_treated_as_eof():
    """強制 kill 切在 worker 寫到半行：殘行（無 \\n）視同 EOF，不拋錯。"""
    patcher, _ = _popen_with([b'{"protocol_version": "1.0", "event_typ'])
    handle = ArcGISWorkerProcess("x", "w")
    with patcher:
        events = list(handle.run(b"{}"))
    assert events == []
    assert handle.finished is False


def test_newline_terminated_garbage_is_still_rejected():
    """迴歸釘樁：殘行放寬不得過度——有 \\n 的無效訊息仍走非協定錯誤路徑。"""
    patcher, _ = _popen_with([b'{"protocol_version": "9.9", "event_type": "ACCEPTED", '
                             b'"run_id": "r", "sequence": 1, "payload": {}}\n'])
    with patcher:
        with pytest.raises(WorkerProcessError, match="non-protocol"):
            list(ArcGISWorkerProcess("x", "w").run(b"{}"))


def test_run_reports_nonzero_exit_with_stderr_tail():
    lines = [encode_message("ACCEPTED", "run", 1, {})]
    patcher, process = _popen_with(lines, returncode=1, running=True)
    # transport 自建 stderr 暫存檔；讓它帶內容以驗證錯誤訊息附上尾端
    with mock.patch("arcgis_automation.worker_process.tempfile.TemporaryFile",
                    return_value=io.BytesIO(b"boom details")):
        with patcher:
            with pytest.raises(WorkerProcessError, match="exited with 1") as excinfo:
                list(ArcGISWorkerProcess("x", "w").run(b"{}"))
    assert "boom details" in str(excinfo.value)
    assert process.kill_calls == 0  # exit 已在 wait 回報，不誤殺


def test_send_cancel_writes_cancel_request_line():
    patcher, process = _popen_with([])
    with patcher:
        handle = ArcGISWorkerProcess("x", "w")
        handle._process = process  # noqa: SLF001 - 直接對已啟動的 process 測 send_cancel
        handle.send_cancel("run-7", 3)
    assert process.stdin.writes == [encode_message("CANCEL_REQUEST", "run-7", 3, {})]


def test_send_cancel_to_dead_worker_raises():
    patcher, process = _popen_with([], running=False)
    with patcher:
        handle = ArcGISWorkerProcess("x", "w")
        handle._process = process  # noqa: SLF001
        with pytest.raises(WorkerProcessError, match="not running"):
            handle.send_cancel("run", 1)


def test_wait_finished_times_out_before_any_event():
    handle = ArcGISWorkerProcess("x", "w")
    assert handle.finished is False
    assert handle.wait_finished(0.01) is False


def test_kill_is_idempotent():
    patcher, process = _popen_with([])
    with patcher:
        handle = ArcGISWorkerProcess("x", "w")
        handle._process = process  # noqa: SLF001
        handle.kill()
        process._running = False  # 程序已死；第二次 kill 不得再呼叫 process.kill()
        handle.kill()
    assert process.kill_calls == 1


# ── 真子程序整合（real subprocess，sys.executable spawn 假 worker）──────────

_COOPERATIVE_WORKER = '''
import json, sys

def _encode(event_type, sequence, payload):
    message = {"protocol_version": "1.0", "event_type": event_type,
               "run_id": "run", "sequence": sequence, "payload": payload}
    return (json.dumps(message, ensure_ascii=False) + "\\n").encode("utf-8")

_out = getattr(sys.stdout, "buffer", None) or sys.stdout
_out.write(_encode("ACCEPTED", 1, {}))
_out.write(_encode("STARTED", 2, {}))
sys.stdout.flush()
while True:
    line = sys.stdin.readline()
    if not line:
        break
    message = json.loads(line)  # Py3 stdin 為文字模式；json.loads 亦接受 bytes
    if message.get("event_type") == "CANCEL_REQUEST":
        _out.write(_encode("CANCEL_ACK", 3, {}))
        _out.write(_encode("CLEANUP", 4, {"status": "nothing_to_clean"}))
        _out.write(_encode("FINISHED", 5, {"status": "cancelled"}))
        sys.stdout.flush()
        break
'''

_STUBBORN_WORKER = '''
import sys, time

_out = getattr(sys.stdout, "buffer", None) or sys.stdout
_out.write(b'{"protocol_version": "1.0", "event_type": "ACCEPTED", '
           b'"run_id": "run", "sequence": 1, "payload": {}}\\n')
sys.stdout.flush()
time.sleep(30)  # 忽略 stdin，不回應取消
'''


def test_real_subprocess_cooperative_cancel(tmp_path):
    script = tmp_path / "cooperative_worker.py"
    script.write_text(_COOPERATIVE_WORKER, encoding="utf-8")
    handle = ArcGISWorkerProcess(sys.executable, script)
    events = []
    for event in handle.run(ArcGISWorkerProcess.request("run", {"tool_id": "buffer"})):
        events.append(event)
        if event["event_type"] == "STARTED":
            handle.send_cancel("run", 3)
    assert [event["event_type"] for event in events] == [
        "ACCEPTED", "STARTED", "CANCEL_ACK", "CLEANUP", "FINISHED"]
    assert events[-1]["payload"] == {"status": "cancelled"}
    assert handle.finished is True
    assert handle.wait_finished(1.0) is True


def test_real_subprocess_forced_cancel(tmp_path):
    script = tmp_path / "stubborn_worker.py"
    script.write_text(_STUBBORN_WORKER, encoding="utf-8")
    handle = ArcGISWorkerProcess(sys.executable, script)
    stream = handle.run(ArcGISWorkerProcess.request("run", {"tool_id": "buffer"}))
    assert next(stream)["event_type"] == "ACCEPTED"
    handle.send_cancel("run", 2)
    assert handle.wait_finished(0.5) is False  # 合作窗口內沒有 FINISHED
    handle.kill()
    assert handle.finished is False  # 強制路徑：沒有任何取消事件
    stream.close()
