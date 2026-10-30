# -*- coding: utf-8 -*-
"""`/api/runs` 的引擎欄位契約（P0-4 的資料前提）。

UX 審計 2026-10-29 第 4 條：事件日誌寫「ArcMap worker 已接手」，但該 run 的
`runtime_id` 其實是 `qgis`——留痕內容不實。前端已改成由 `runtime_id` 決定旁白，
因此「`/api/runs` 一定帶得出 runtime_id」變成一條必須釘住的契約：

- 有值就原樣透出（`qgis` / `arcmap`）；
- 真的沒有就給 None，前端顯示「未知引擎」——不得偽造成 ArcMap。
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request

from runs_view import list_runs


class _FakeStore:
    """只實作 runs_view 會用到的兩個方法（不動 SQLite）。"""

    def __init__(self, summaries, events_by_run):
        self._summaries = summaries
        self._events = events_by_run

    def list_runs(self, limit=50):
        return self._summaries[:limit]

    def replay_events_many(self, run_ids):
        return {rid: self._events.get(rid, []) for rid in run_ids}


def _summary(run_id, runtime_id, status="succeeded"):
    return {"run_id": run_id, "status": status, "runtime_id": runtime_id,
            "created_at": "2026-10-29T10:00:00Z"}


def test_runtime_id_is_passed_through_for_qgis():
    store = _FakeStore([_summary("r-q", "qgis")], {})
    assert list_runs(store, {}, {})[0]["runtime_id"] == "qgis"


def test_runtime_id_is_passed_through_for_arcmap():
    store = _FakeStore([_summary("r-a", "arcmap")], {})
    assert list_runs(store, {}, {})[0]["runtime_id"] == "arcmap"


def test_missing_runtime_id_stays_none():
    """不得用預設值偽造引擎——前端靠 None 顯示「未知引擎」。"""
    store = _FakeStore([{"run_id": "r-x", "status": "succeeded",
                         "created_at": "2026-10-29T10:00:00Z"}], {})
    assert list_runs(store, {}, {})[0]["runtime_id"] is None


def test_runaccepted_payload_carries_runtime_id():
    """事件本身也要帶 runtime_id——這是前端旁白的首要來源。"""
    events = {"r-q": [
        {"event_type": "RunAccepted", "sequence": 1, "timestamp": "t",
         "payload": {"tool_id": "buffer", "runtime_id": "qgis"}},
    ]}
    store = _FakeStore([_summary("r-q", "qgis")], events)
    row = list_runs(store, {}, {})[0]
    accepted = [e for e in row["events"] if e["event_type"] == "RunAccepted"][0]
    assert accepted["payload"]["runtime_id"] == "qgis"


# ── GET /api/runs/<id>：單筆即時狀態（P0-5 的第二段）────────────────
def _get(base, path):
    req = urllib.request.Request("%s%s" % (base, path))
    req.add_header("Host", "127.0.0.1:%d" % int(base.rsplit(":", 1)[1]))
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8") or "{}")


def test_http_run_detail_returns_status_and_runtime(live_server):
    base, bridge = live_server
    rid = bridge.orchestrator._run_store.create_run("proj", "digest", "qgis")
    status, body = _get(base, "/api/runs/" + rid)
    assert status == 200, body
    assert body["run_id"] == rid
    assert body["runtime_id"] == "qgis"
    assert body["status"]


def test_http_run_detail_unknown_returns_404(live_server):
    base, _ = live_server
    status, body = _get(base, "/api/runs/does-not-exist")
    assert status == 404
    assert "error" in body


def test_http_run_events_still_works(live_server):
    """新增 /api/runs/<id> 不得吃掉既有的 /events 路由。"""
    base, bridge = live_server
    rid = bridge.orchestrator._run_store.create_run("proj", "digest", "qgis")
    status, body = _get(base, "/api/runs/%s/events" % rid)
    assert status == 200, body
    assert body["run_id"] == rid
    assert body["events"] == []
