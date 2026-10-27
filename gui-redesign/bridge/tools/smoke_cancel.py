# -*- coding: utf-8 -*-
"""取消回归：无论取消落在哪个窗口，run 都必须落终态（不得停在 running）。"""
import json
import time
import urllib.request

BASE = "http://127.0.0.1:8765"


def get(path):
    with urllib.request.urlopen(BASE + path, timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


def post(path, body):
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode("utf-8"),
                                 headers={"Content-Type": "application/json",
                                          "X-ArcGIS-Bridge": "1"}, method="POST")
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def start_run(label):
    """G-A1 两段式：先 plan（拿 digest）→ 再 execute（digest + 核准者）。"""
    plan = post("/api/plan", {"text": label})
    d = post("/api/execute", {"arguments": plan["arguments"],
                              "preview_digest": plan["digest"],
                              "approved_by": "smoke-cancel",
                              "label": plan["label"]})
    return d["run_id"]


def find(rid):
    for r in get("/api/runs")["runs"]:
        if r["run_id"] == rid:
            return r
    return None


TERMINAL = ("succeeded", "failed", "cancelled")
results = []

for i, delay in enumerate((2.0, 8.0, 13.0)):
    rid = start_run("取消回归 #%d (t=%.0fs)" % (i + 1, delay))
    time.sleep(delay)
    post("/api/cancel", {"run_id": rid})
    t0 = time.time()
    status = "?"
    while time.time() - t0 < 90:
        r = find(rid)
        status = r["status"]
        if status in TERMINAL:
            break
        time.sleep(1.5)
    r = find(rid)
    chain = " ".join(e["event_type"] for e in r["events"])
    diag = get("/api/diagnostics")
    print("#%d 取消於 t=%.0fs → %-9s (%.1fs 收斂) cancel=%s" % (
        i + 1, delay, status, time.time() - t0, diag["last_cancel"]))
    print("    chain:", chain)
    results.append(status in TERMINAL)

print("\nALL TERMINAL:", all(results), results)
