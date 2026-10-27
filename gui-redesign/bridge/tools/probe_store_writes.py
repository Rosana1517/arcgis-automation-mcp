# -*- coding: utf-8 -*-
"""RunStore 写压测：在桥接同时运行时，反复写事件，统计 OperationalError。"""
import sys
import time
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))

from arcgis_automation.application_contracts import ApplicationEvent, utc_now  # noqa: E402
from arcgis_automation.run_store import RunStoreRepository  # noqa: E402

DB = Path(__file__).resolve().parents[1] / "runs.db"
store = RunStoreRepository(DB)
run_id = store.create_run("stress", "digest", "arcmap")
errors = {}
ok = 0
for i in range(1, 301):
    try:
        store.append_event(ApplicationEvent(
            str(uuid4()), run_id, "Progress", utc_now(), {"i": i}, i, run_id))
        ok += 1
    except Exception as exc:
        key = "%s: %s" % (type(exc).__name__, exc)
        errors[key] = errors.get(key, 0) + 1
    if i % 50 == 0:
        time.sleep(0.05)
print("writes ok:", ok)
for k, v in errors.items():
    print("  ERR x%d  %s" % (v, k))
print("events stored:", len(store.replay_events(run_id)))
