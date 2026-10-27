# -*- coding: utf-8 -*-
"""Run 列表的呈現層轉換（自 service.py 拆出：單檔 300 行上限，ARCH.md 第 11 節）。

只做形狀轉換，不含業務判斷：把 store 的 summary + 事件 + 側表（標籤／規格）
合成 GUI 可直接渲染的一列。雙引擎共用同一份 store，故這裡不需要知道引擎。
"""
from __future__ import annotations


def list_runs(run_store, specs: dict, labels: dict, limit: int = 50) -> list[dict]:
    summaries = run_store.list_runs(limit=limit)
    # 批量讀取（一條 IN 查詢一次連接）：逐個 replay_events 會把 51 次
    # SQLite 連接串進輪詢路徑，Windows 上響應被拖到 5s+（2026-10-18 實測）。
    events_by_run = run_store.replay_events_many([s["run_id"] for s in summaries])
    out = []
    for s in summaries:
        rid = s["run_id"]
        events = events_by_run.get(rid, [])
        progress = None
        result_outputs = None
        for ev in events:
            if ev["event_type"] == "Progress":
                progress = ev["payload"]
            elif ev["event_type"] == "Result":
                result_outputs = ev["payload"].get("outputs")
        out.append({
            "run_id": rid,
            "status": s["status"],
            "runtime_id": s.get("runtime_id"),
            "created_at": s.get("created_at"),
            "label": labels.get(rid, "Buffer run · " + rid[:8]),
            "events": events,
            "progress": progress,
            "result": result_outputs,
            "spec": specs.get(rid),  # submit 當下落的規格側表（運行記錄→範本的數據源）
        })
    return out


__all__ = ["list_runs"]
