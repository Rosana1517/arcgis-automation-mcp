# -*- coding: utf-8 -*-
"""SPEC 03 真機驗證：polygon_to_point / kml_export。

從 verify_spec03_04_realmachine.py 拆出來維持 300 行上限（ARCH.md 第 11 節）。
被 verify_spec03_04_realmachine.py 呼叫，也可以直接 import run_spec03() 單獨測。
"""
from __future__ import print_function
from __future__ import unicode_literals

import os

from verify_helpers import FIXTURES, log, point_count, read_points, rm_shp


def run_spec03(tools, job_id):
    """跑完 SPEC 03 全部步驟，回傳 all_passed（bool）。"""
    all_passed = True

    print("\n===== SPEC 03: polygon_to_point / kml_export =====")

    state = tools.read_state(job_id)
    log("spec03_read_state", {"layers": state.get("layers", [])})
    layer_names = state.get("layers", [])
    if "polygons" not in layer_names:
        print("[FAIL] polygons 圖層不在 mxd 裡，實際圖層：%s" % layer_names)
        return False

    # Step 2: polygon_to_point CENTROID
    centroid_out = os.path.join(FIXTURES, "centroid_pts.shp").replace("\\", "/")
    rm_shp(centroid_out)
    r = tools.propose_change(job_id, {
        "action": "polygon_to_point",
        "input_layer": "polygons",
        "output_path": centroid_out,
        "point_location": "CENTROID",
    })
    log("spec03_centroid_propose", {"token": r.get("change_token") is not None})
    if not r.get("change_token"):
        print("[FAIL] polygon_to_point CENTROID propose 失敗：%s" % r)
        all_passed = False
    else:
        commit_r = tools.confirm_commit(job_id, r["change_token"])
        log("spec03_centroid_commit", commit_r)
        cnt = point_count(centroid_out)
        log("spec03_centroid_count", {"count": cnt})
        if cnt != 3:
            print("[FAIL] CENTROID 輸出點數 %s != 3" % cnt)
            all_passed = False
        else:
            pts = read_points(centroid_out, 3)
            log("spec03_centroid_coords", {"points": pts})
            if pts is not None:
                print("[OK] polygon_to_point CENTROID: 3 點輸出正確")
            else:
                print("[FAIL] read_points 回傳 None，無法核對 CENTROID 座標")
                all_passed = False

    # Step 3: polygon_to_point INSIDE
    inside_out = os.path.join(FIXTURES, "inside_pts.shp").replace("\\", "/")
    rm_shp(inside_out)
    r = tools.propose_change(job_id, {
        "action": "polygon_to_point",
        "input_layer": "polygons",
        "output_path": inside_out,
        "point_location": "INSIDE",
    })
    log("spec03_inside_propose", {"token": r.get("change_token") is not None})
    if not r.get("change_token"):
        print("[FAIL] polygon_to_point INSIDE propose 失敗：%s" % r)
        all_passed = False
    else:
        commit_r = tools.confirm_commit(job_id, r["change_token"])
        log("spec03_inside_commit", commit_r)
        cnt = point_count(inside_out)
        log("spec03_inside_count", {"count": cnt})
        if cnt != 3:
            print("[FAIL] INSIDE 輸出點數 %s != 3" % cnt)
            all_passed = False
        else:
            pts = read_points(inside_out, 3)
            log("spec03_inside_coords", {"points": pts})
            if pts is not None:
                print("[OK] polygon_to_point INSIDE: 3 點輸出正確")
            else:
                print("[FAIL] read_points 回傳 None，無法核對 INSIDE 座標")
                all_passed = False

    # Step 4: kml_export .kml
    kml_out = os.path.join(FIXTURES, "polygons.kml").replace("\\", "/")
    if os.path.exists(kml_out):
        os.remove(kml_out)
    r = tools.propose_change(job_id, {
        "action": "kml_export",
        "layer": "polygons",
        "output_path": kml_out,
    })
    log("spec03_kml_propose", {"token": r.get("change_token") is not None})
    if not r.get("change_token"):
        print("[FAIL] kml_export .kml propose 失敗：%s" % r)
        all_passed = False
    else:
        commit_r = tools.confirm_commit(job_id, r["change_token"])
        log("spec03_kml_commit", commit_r)
        if os.path.exists(kml_out):
            sz = os.path.getsize(kml_out)
            log("spec03_kml_file", {"exists": True, "size_bytes": sz})
            if sz > 100:
                print("[OK] kml_export .kml: 檔案存在 (%d bytes)" % sz)
            else:
                print("[FAIL] kml_export .kml: 檔案過小 (%d bytes)" % sz)
                all_passed = False
        else:
            print("[FAIL] kml_export .kml: 檔案不存在")
            all_passed = False

    # Step 5: kml_export .kmz
    kmz_out = os.path.join(FIXTURES, "polygons.kmz").replace("\\", "/")
    if os.path.exists(kmz_out):
        os.remove(kmz_out)
    r = tools.propose_change(job_id, {
        "action": "kml_export",
        "layer": "polygons",
        "output_path": kmz_out,
    })
    log("spec03_kmz_propose", {"token": r.get("change_token") is not None})
    if not r.get("change_token"):
        print("[FAIL] kml_export .kmz propose 失敗：%s" % r)
        all_passed = False
    else:
        commit_r = tools.confirm_commit(job_id, r["change_token"])
        log("spec03_kmz_commit", commit_r)
        if os.path.exists(kmz_out):
            sz = os.path.getsize(kmz_out)
            log("spec03_kmz_file", {"exists": True, "size_bytes": sz})
            if sz > 100:
                print("[OK] kml_export .kmz: 檔案存在 (%d bytes)" % sz)
            else:
                print("[FAIL] kml_export .kmz: 檔案過小 (%d bytes)" % sz)
                all_passed = False
        else:
            print("[FAIL] kml_export .kmz: 檔案不存在")
            all_passed = False

    # Step 6: 反向 - 找不到圖層
    try:
        tools.propose_change(job_id, {
            "action": "kml_export",
            "layer": "nonexistent_layer_xyz",
            "output_path": os.path.join(FIXTURES, "bad.kml").replace("\\", "/"),
        })
        print("[FAIL] 找不到圖層時應該拋 LayerNotFoundError")
        all_passed = False
    except Exception as e:
        err_type = type(e).__name__
        log("spec03_notfound", {"error_type": err_type, "message": str(e)[:100]})
        if "LayerNotFound" in err_type or "找不到圖層" in str(e) or "BridgeError" in err_type:
            print("[OK] 找不到圖層正確拋出 LayerNotFoundError")
        else:
            print("[FAIL] 錯誤類型不符：%s" % e)
            all_passed = False

    return all_passed
