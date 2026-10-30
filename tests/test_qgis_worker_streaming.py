# -*- coding: utf-8 -*-
"""QGIS worker 的事件串流契約（P0-5）。

UX 審計 2026-10-29 第 5 條：執行期十餘秒內 0 筆事件、status 一直 `accepted`，
結束瞬間才全部湧出，UI 對應現象是 `STEP 0/0`、`PCT 0.0%` 全程不動。

根因不是前端輪詢，而是 `QgisWorker._execute_events` 原本**先把整個 list 建完
才回傳**——阻塞的 `confirm_commit` 期間一筆都送不到 store。

本檔釘住「開跑事件必須在阻塞運算之前落地」。把實作改回「先收集再回傳」，
第一個斷言就會卡住／失敗。
"""
from __future__ import annotations

import threading

from arcgis_automation.qgis_worker import QgisWorker


class _SlowAdapter:
    """confirm_commit 會卡住直到測試放行，用來觀察阻塞期間有沒有事件可用。"""

    def __init__(self):
        self.entered = threading.Event()
        self.release = threading.Event()

    def confirm_commit(self, project_path, change_spec):
        self.entered.set()
        assert self.release.wait(10), "測試沒有放行 confirm_commit"
        return {"diff_summary": "ok"}


def _payload(tmp_path):
    return {
        "tool_id": "buffer",
        "arguments": {
            "input_layer": str(tmp_path / "in.shp"),
            "output_path": str(tmp_path / "out.shp"),
            "distance": {"value": 100, "unit": "meter"},
        },
        "start_sequence": 1,
    }


def test_started_and_progress_land_before_blocking_commit(tmp_path):
    adapter = _SlowAdapter()
    worker = QgisWorker(adapter=adapter)
    stream = worker.run(QgisWorker.request("run-1", _payload(tmp_path)))

    first, second, third = next(stream), next(stream), next(stream)

    assert [first["event_type"], second["event_type"], third["event_type"]] == [
        "ACCEPTED", "STARTED", "PROGRESS"]
    # 關鍵：三筆都拿到了，而 confirm_commit 連進都還沒進。
    assert not adapter.entered.is_set(), "阻塞運算之前就必須先送出開跑事件"

    adapter.release.set()
    rest = list(stream)
    assert [e["event_type"] for e in rest] == ["RESULT", "FINISHED"]
    assert rest[-1]["payload"]["status"] == "succeeded"


def test_event_sequence_and_order_are_unchanged(tmp_path):
    """串流化不得改變事件順序或 sequence 編號（RunStore 靠它排序）。"""
    adapter = _SlowAdapter()
    adapter.release.set()                       # 不阻塞，直接跑完
    worker = QgisWorker(adapter=adapter)
    events = list(worker.run(QgisWorker.request("run-2", _payload(tmp_path))))

    assert [e["event_type"] for e in events] == [
        "ACCEPTED", "STARTED", "PROGRESS", "RESULT", "FINISHED"]
    assert [e["sequence"] for e in events] == [1, 2, 3, 4, 5]


def test_validation_error_still_terminates(tmp_path):
    """串流化後，早退路徑（引數不合法）仍必須給出終態，不能只留 ERROR。"""
    adapter = _SlowAdapter()
    adapter.release.set()
    worker = QgisWorker(adapter=adapter)
    payload = _payload(tmp_path)
    payload["arguments"].pop("distance")
    events = list(worker.run(QgisWorker.request("run-3", payload)))

    assert [e["event_type"] for e in events] == ["ACCEPTED", "ERROR", "FINISHED"]
    assert events[-1]["payload"]["status"] == "failed"
    assert not adapter.entered.is_set(), "引數不合法不該進到真正的運算"
