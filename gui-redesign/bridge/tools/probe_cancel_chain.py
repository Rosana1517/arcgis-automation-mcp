# -*- coding: utf-8 -*-
"""启动期取消复现：观察事件链是否完整（S8 改动后）。"""
import json
import time
import urllib.request

BASE = "http://127.0.0.1:8765"


def get(p):
    with urllib.request.urlopen(BASE + p, timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


def post(p, b):
    req = urllib.request.Request(BASE + p, data=json.dumps(b).encode("utf-8"),
                                 headers={"Content-Type": "application/json",
                                          "X-ArcGIS-Bridge": "1"}, method="POST")
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def start_run(label):
    """G-A1 两段式：先 plan（拿 digest）→ 再 execute（digest + 核准者）。"""
    plan = post("/api/plan", {"text": label})
    d = post("/api/execute", {"arguments": plan["arguments"],
                              "preview_digest": plan["digest"],
                              "approved_by": "probe-cancel-chain",
                              "label": plan["label"]})
    return d["run_id"]


def find(rid):
    for r in get("/api/runs")["runs"]:
        if r["run_id"] == rid:
            return r
    return None


for delay in (1.0, 3.0):
    rid = start_run("取消链检查 %.0fs" % delay)
    time.sleep(delay)
    post("/api/cancel", {"run_id": rid})
    t0 = time.time()
    while time.time() - t0 < 60:
        r = find(rid)
        if r["status"] in ("succeeded", "failed", "cancelled"):
            break
        time.sleep(1.0)
    r = find(rid)
    diag = get("/api/diagnostics")
    print("delay=%.0fs → %s (%.0fs)" % (delay, r["status"], time.time() - t0))
    print("  chain :", " → ".join("%s#%s" % (e["event_type"], e["sequence"]) for e in r["events"]))
    print("  cancel:", diag["last_cancel"], "| last_error:", diag["last_error"])
