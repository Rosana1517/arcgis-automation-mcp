# -*- coding: utf-8 -*-
"""真機抓到的 P0：中文路徑 Buffer 成功落盤，worker 卻以 UnicodeEncodeError 崩潰。

`arcmap_buffer_worker.main()` 原本用 `sys.stdout.write(json.dumps(..., ensure_ascii=False))`。
ArcMap Python 2.7 的 stdout 在 pipe 下預設編碼是 ascii，任何含非 ASCII 字元的路徑
（中文檔名／目錄）都會讓 write 拋 UnicodeEncodeError，worker 以 exit 1 收場。
客戶端只會看到 `worker exited with 1`，看不到 RESULT 與 FINISHED。

本測試以 fake arcpy + 假 stdout（`sys.stdout` 沒有 `.buffer`）模擬 Py2 的 ascii 寫出行為，
釘住「輸出必須是合法 UTF-8 位元組、且中文路徑完整保留」。
"""
from __future__ import annotations

import io
import json
import sys
import types

import pytest

from arcgis_automation import arcmap_buffer_worker as worker

RUN_ID = "33333333-4444-4555-8666-777777777777"
ZH_DIR = "C:/Users/Tong/AppData/Local/Temp/中文路徑測試_緩衝區"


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


def _request(output_path: str) -> dict:
    return {
        "protocol_version": "1.0",
        "event_type": "REQUEST",
        "run_id": RUN_ID,
        "sequence": 1,
        "payload": {
            "tool_id": "buffer",
            "arguments": {
                "input_layer": "%s/trace_points3.shp" % ZH_DIR,
                "output_path": output_path,
                "distance": {"value": 100, "unit": "meter"},
            },
            "start_sequence": 2,
        },
    }


def test_ascii_stdout_emits_utf8_bytes_without_crashing(arcpy_in_sys_modules, monkeypatch):
    """中文路徑不得讓 worker 崩潰；輸出必須是合法 UTF-8 位元組。"""
    fake_out = _AsciiOnlyStdout()
    monkeypatch.setattr(worker.sys, "stdout", fake_out)

    worker._write_events(
        worker.execute_request(_request("%s/緩衝輸出.shp" % ZH_DIR), arcpy_in_sys_modules)
    )

    raw = b"".join(fake_out.chunks)
    # 必須是合法 UTF-8（舊版會在 ascii 寫入時直接拋 UnicodeEncodeError）
    text = raw.decode("utf-8")
    lines = [json.loads(line) for line in text.splitlines()]
    assert [event["event_type"] for event in lines] == [
        "ACCEPTED", "STARTED", "PROGRESS", "RESULT", "FINISHED",
    ]
    result = lines[3]["payload"]["outputs"][0]["path"]
    assert result == "%s/緩衝輸出.shp" % ZH_DIR
    assert lines[-1]["payload"]["status"] == "succeeded"


def test_end_to_end_main_with_chinese_path_exits_cleanly(arcpy_in_sys_modules, monkeypatch):
    """完整走 main()：stdin 為 UTF-8 位元組（Py2 行為），stdout 為 ascii-only。"""
    fake_out = _AsciiOnlyStdout()
    monkeypatch.setattr(worker.sys, "stdout", fake_out)

    payload = json.dumps(_request("%s/緩衝輸出.shp" % ZH_DIR), ensure_ascii=False)

    class _Stdin:
        def readline(self) -> bytes:
            return payload.encode("utf-8")

    monkeypatch.setattr(worker.sys, "stdin", _Stdin())
    worker.main()

    text = b"".join(fake_out.chunks).decode("utf-8")
    types = [json.loads(line)["event_type"] for line in text.splitlines()]
    assert types == ["ACCEPTED", "STARTED", "PROGRESS", "RESULT", "FINISHED"]
