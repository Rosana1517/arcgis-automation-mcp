# -*- coding: utf-8 -*-
"""SPEC 04 Step 2（Excel Sheet1$）confirm_commit 失敗根因診斷。

背景：propose_change 對 xy_table.xlsx\\Sheet1$ 成功，但 confirm_commit 對
同一份 change_token 失敗，ERROR 000212: Cannot create XY event source。
這支腳本按接手指示的第二/三階段跑：先看資料面（pending 裡的 change_spec
到底是什麼、CSV 還在不在、內容對不對），再做兩個對照實驗排除變因。

⚠️ 前提：先跑 probe_gp_health.py 確認 GP 引擎健康，這支腳本會真的呼叫
MakeXYEventLayer_management/CopyFeatures_management。

用法：
    python diag_spec04_step2.py
"""
from __future__ import print_function
from __future__ import unicode_literals

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

PROJ = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(PROJ, "src"))
sys.path.insert(0, PROJ)

from arcgis_automation.adapters.arcpy_legacy_bridge_adapter import (  # noqa: E402
    ArcMapLegacyBridgeAdapter,
)
from arcgis_automation.jobs_store import JobsStore  # noqa: E402
from arcgis_automation.mcp_tools import MCPTools  # noqa: E402
from arcgis_automation.engine_router import detect_environment  # noqa: E402

HEREDIR = os.path.dirname(os.path.abspath(__file__))
FIXTURES = os.path.join(HEREDIR, "fixtures")
SEED_MXD = os.path.join(PROJ, "blank_seed.mxd")


def _dump(label, obj):
    print("\n--- %s ---" % label)
    print(json.dumps(obj, ensure_ascii=False, indent=2, default=str))


def _read_csv_head(path, n=6):
    if not os.path.exists(path):
        return "(檔案不存在：%s)" % path
    with open(path, "rb") as f:
        raw = f.read(2000)
    has_bom = raw.startswith(b"\xef\xbb\xbf")
    try:
        text = raw.decode("utf-8-sig" if has_bom else "utf-8")
    except UnicodeDecodeError as exc:
        return "(解碼失敗：%s；前 40 bytes: %r)" % (exc, raw[:40])
    lines = text.splitlines()[:n]
    return {"has_bom": has_bom, "lines": lines}


def fresh_job_mxd(tag):
    """複製一份全新 blank_seed.mxd 當這次診斷專用的 job mxd（不共用累積狀態）。"""
    if not os.path.exists(SEED_MXD):
        print("[ERROR] 找不到 %s" % SEED_MXD)
        sys.exit(1)
    out = os.path.join(tempfile.mkdtemp(prefix="diag_spec04_"), "job_%s.mxd" % tag)
    shutil.copy2(SEED_MXD, out)
    return out.replace("\\", "/")


def main():
    env = detect_environment()
    print("環境：%s (python=%s)" % (env.adapter_used, env.python_exe))

    xlsx_path = os.path.join(FIXTURES, "xy_table.xlsx").replace("\\", "/")
    if not os.path.exists(xlsx_path):
        print("[ERROR] 找不到 %s，請先跑 make_fixtures.py" % xlsx_path)
        return 1

    sheet1_data_path = xlsx_path + "\\Sheet1$"

    # ── Stage 2：走完整 MCPTools，檢查 pending change 的資料面 ─────────────

    print("\n===== Stage 2：檢查 propose 後 pending change 的資料面 =====")

    adapter = ArcMapLegacyBridgeAdapter(python27_exe=env.python_exe, timeout_seconds=120)
    store = JobsStore(tempfile.mktemp())
    tools = MCPTools(store, {env.adapter_used: adapter}, preview_dir=Path(tempfile.mkdtemp()))

    mxd_a = fresh_job_mxd("stageA")
    job_id = store.create_job(mxd_a, env.adapter_used, {})

    change_spec = {
        "action": "add_xy_table",
        "layer": "diag_sheet1_points",
        "data_path": sheet1_data_path,
        "x_field": "lon",
        "y_field": "lat",
        "spatial_reference": 4326,
    }
    r = tools.propose_change(job_id, dict(change_spec))
    _dump("propose_change 回傳", r)
    if not r.get("change_token"):
        print("[STOP] propose_change 本身就失敗了，現況跟交接文件描述不同，"
              "不要往下猜 confirm_commit，先處理 propose 這一步。")
        return 1

    pending = store.get_pending_change(job_id)
    _dump("store.get_pending_change() 拿到的 pending", pending)

    data_path_in_store = pending["change_spec"].get("data_path")
    print("\n[Q1] pending change_spec 是否為預處理後的 CSV 路徑？")
    print("     data_path =", data_path_in_store)
    print("     是 CSV：", data_path_in_store and data_path_in_store.lower().endswith(".csv"))

    print("\n[Q2] 該 CSV 在 confirm_commit 呼叫前是否存在？")
    exists = os.path.exists(data_path_in_store) if data_path_in_store else False
    print("     os.path.exists ->", exists)

    print("\n[Q3] CSV 內容前幾行（判斷有無 BOM、欄名是否真的是 lon/lat）：")
    csv_head = _read_csv_head(data_path_in_store) if data_path_in_store else None
    _dump("CSV 內容", csv_head)

    print("\n[Q4] x_field/y_field/layer 是否與 propose 時一致？")
    for key in ("x_field", "y_field", "layer", "spatial_reference"):
        print("     %s: propose=%r  pending=%r  一致=%s"
              % (key, change_spec[key], pending["change_spec"].get(key),
                 change_spec[key] == pending["change_spec"].get(key)))

    print("\n===== 現在呼叫 confirm_commit =====")
    try:
        commit_r = tools.confirm_commit(job_id, r["change_token"])
        _dump("confirm_commit 回傳", commit_r)
        print("[RESULT] confirm_commit 成功" if commit_r.get("success") else "[RESULT] confirm_commit 回傳失敗（非例外）")
    except Exception as exc:
        print("[RESULT] confirm_commit 拋例外：%s: %s" % (type(exc).__name__, exc))

    # ── 實驗 A 已經包含在上面（全新 mxd，只跑 Step 2，沒有先跑 SPEC03/Step1）──

    # ── 實驗 B：繞過 MCPTools，直接對 adapter 呼叫，用同一份 preprocessed spec ──

    print("\n===== 實驗 B：繞過 MCPTools/JobsStore，直接呼叫 adapter =====")
    mxd_b = fresh_job_mxd("stageB")
    raw_spec = {
        "action": "add_xy_table",
        "layer": "diag_direct_points",
        "data_path": sheet1_data_path,
        "x_field": "lon",
        "y_field": "lat",
        "spatial_reference": 4326,
    }
    preprocessed = adapter.preprocess_change_spec(dict(raw_spec))
    _dump("adapter.preprocess_change_spec() 直接呼叫結果", preprocessed)
    print("     這份 preprocessed spec 的 data_path CSV 是否存在：",
          os.path.exists(preprocessed.get("data_path", "")))

    preview_path = os.path.join(tempfile.mkdtemp(), "preview_b.png")
    try:
        propose_direct = adapter.propose_change(mxd_b, dict(preprocessed), preview_path)
        _dump("adapter.propose_change() 直接呼叫結果", propose_direct)
    except Exception as exc:
        print("[RESULT] adapter.propose_change 直接呼叫拋例外：%s: %s" % (type(exc).__name__, exc))
        return 1

    print("\n     propose 之後、confirm 之前，CSV 還在嗎：",
          os.path.exists(preprocessed.get("data_path", "")))

    try:
        commit_direct = adapter.confirm_commit(mxd_b, dict(preprocessed))
        _dump("adapter.confirm_commit() 直接呼叫結果", commit_direct)
        print("[RESULT] 繞過 MCPTools 直接呼叫：confirm_commit 成功"
              if commit_direct.get("success") else "[RESULT] 繞過 MCPTools 直接呼叫：confirm_commit 回傳失敗")
    except Exception as exc:
        print("[RESULT] 繞過 MCPTools 直接呼叫：confirm_commit 拋例外：%s: %s" % (type(exc).__name__, exc))

    print("\n===== 診斷結束，請對照上面每個 [Q]/[RESULT] 判斷根因 =====")
    return 0


if __name__ == "__main__":
    sys.exit(main())
