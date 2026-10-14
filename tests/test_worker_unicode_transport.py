# -*- coding: utf-8 -*-
"""真機抓到的 P0：中文路徑 Buffer 成功落盤，worker 卻以 UnicodeEncodeError 崩潰。

`arcmap_buffer_worker.main()` 原本用 `sys.stdout.write(json.dumps(..., ensure_ascii=False))`。
ArcMap Python 2.7 的 stdout 在 pipe 下預設編碼是 ascii，任何含非 ASCII 字元的路徑
（中文檔名／目錄）都會讓 write 拋 UnicodeEncodeError，worker 以 exit 1 收場。
客戶端只會看到 `worker exited with 1`，看不到 RESULT 與 FINISHED。

本測試以 fake arcpy + 假 stdout（`sys.stdout` 沒有 `.buffer`）模擬 Py2 的 ascii 寫出行為，
釘住「輸出必須是合法 UTF-8 位元組、且中文路徑完整保留」。

KF-015/SA-01 後記：中文目錄改為建在 tmp_path 之下（session fixture 的
ARCGIS_WORKSPACE_ROOT 政策根內），邊界政策與中文路徑迴歸兩個目的都守住。
"""
from __future__ import annotations

import io
import json
import sys
import types

import pytest

from arcgis_automation import arcmap_buffer_worker as worker

RUN_ID = "33333333-4444-4555-8666-777777777777"


class _AsciiOnlyStdout(io.TextIOBase):
    """模擬 Py2.7 pipe stdout：不接受非 ASCII 的 unicode 寫入。"""

    def __init__(self) -> None:
        self.chunks: list[bytes] = []

    def write(self, text) -> int:  # noqa: ANN001 - 允許 str/bytes
        if isinstance(text, bytes):
            self.chunks.append(text)
            return len(text)
        text.encode("ascii")  # 模擬 Py2 的 ascii stdout：非 ASCII 立即失敗
        self.chunks.append(text.encode("utf-8"))
        return len(text)

    def flush(self) -> None:  # pragma: no cover - 介面相容
        return None


class _FakeArcPy:
    def Exists(self, path) -> bool:  # noqa: ANN001
        return False

    def Buffer_analysis(self, in_layer, out_layer, distance) -> None:  # noqa: ANN001
        return None


@pytest.fixture()
def arcpy_in_sys_modules(monkeypatch):
    module = types.ModuleType("arcpy")
    for name in ("Exists", "Buffer_analysis"):
        setattr(module, name, getattr(_FakeArcPy(), name))
    monkeypatch.setitem(sys.modules, "arcpy", module)
    return module


def _zh_paths(tmp_path):
    """中文目錄＋中文檔名的輸入/輸出路徑（位於 session 工作區政策根內）。"""
    zh_dir = tmp_path / "中文路徑測試_緩衝區"
    return str(zh_dir / "trace_points3.shp"), str(zh_dir / "緩衝輸出.shp")


def _request(input_layer, output_path):
    return {
        "protocol_version": "1.0",
        "event_type": "REQUEST",
        "run_id": RUN_ID,
        "sequence": 1,
        "payload": {
            "tool_id": "buffer",
            "arguments": {
                "input_layer": input_layer,
                "output_path": output_path,
                "distance": {"value": 100, "unit": "meter"},
            },
            "start_sequence": 2,
        },
    }


def test_ascii_stdout_emits_utf8_bytes_without_crashing(arcpy_in_sys_modules, monkeypatch, tmp_path):
    """中文路徑不得讓 worker 崩潰；輸出必須是合法 UTF-8 位元組。"""
    fake_out = _AsciiOnlyStdout()
    monkeypatch.setattr(worker.sys, "stdout", fake_out)
    input_layer, output_path = _zh_paths(tmp_path)

    events = worker.execute_request(_request(input_layer, output_path), arcpy_in_sys_modules)
    worker._write_events(events)

    raw = b"".join(fake_out.chunks)
    # 必須是合法 UTF-8（舊版會在 ascii 寫入時直接拋 UnicodeEncodeError）
    text = raw.decode("utf-8")
    lines = [json.loads(line) for line in text.splitlines()]
    assert [event["event_type"] for event in lines] == [
        "ACCEPTED", "STARTED", "PROGRESS", "RESULT", "FINISHED",
    ]
    result = lines[3]["payload"]["outputs"][0]["path"]
    assert result == output_path
    assert lines[-1]["payload"]["status"] == "succeeded"


def test_end_to_end_main_with_chinese_path_exits_cleanly(arcpy_in_sys_modules, monkeypatch, tmp_path):
    """完整走 main()：stdin 為 UTF-8 位元組（Py2 行為），stdout 為 ascii-only。"""
    fake_out = _AsciiOnlyStdout()
    monkeypatch.setattr(worker.sys, "stdout", fake_out)
    input_layer, output_path = _zh_paths(tmp_path)

    payload = json.dumps(_request(input_layer, output_path), ensure_ascii=False)

    class _Stdin:
        """KF-016：REQUEST 只發一次，之後 EOF——main() 的 stdin watcher
        daemon（逐行讀取）需要 EOF 才會結束，否則永遠空轉同一行。"""

        def __init__(self):
            self._served = False

        def readline(self) -> bytes:
            if not self._served:
                self._served = True
                return payload.encode("utf-8")
            return b""

    monkeypatch.setattr(worker.sys, "stdin", _Stdin())
    worker.main()

    text = b"".join(fake_out.chunks).decode("utf-8")
    types_ = [json.loads(line)["event_type"] for line in text.splitlines()]
    assert types_ == ["ACCEPTED", "STARTED", "PROGRESS", "RESULT", "FINISHED"]
