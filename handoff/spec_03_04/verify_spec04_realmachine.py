# -*- coding: utf-8 -*-
"""SPEC 04 真機驗證：add_xy_table（CSV/Excel 座標表格）。

從 verify_spec03_04_realmachine.py 拆出來維持 300 行上限（ARCH.md 第 11 節）。
被 verify_spec03_04_realmachine.py 呼叫，也可以直接 import run_spec04() 單獨測。
"""
from __future__ import print_function
from __future__ import unicode_literals

import os

from verify_helpers import FIXTURES, log, point_count, read_points, rm_shp


def run_spec04(tools, job_id):
    """跑完 SPEC 04 全部步驟，回傳 all_passed（bool）。"""
    all_passed = True

    print("\n===== SPEC 04: add_xy_table =====")

    csv_wgs84 = os.path.join(FIXTURES, "points_wgs84.csv").replace("\\", "/")
    xlsx_path = os.path.join(FIXTURES, "xy_table.xlsx").replace("\\", "/")

    # Step 1: CSV WGS84 真機跑通 + 座標值抽查
    # add_xy_table 把輸出存到 data_path 同目錄下的 _xy_converted/{layer_name}.shp
    csv_out = os.path.join(FIXTURES, "_xy_converted", "csv_points.shp").replace("\\", "/")
    rm_shp(csv_out)
    r = tools.propose_change(job_id, {
        "action": "add_xy_table",
        "layer": "csv_points",
        "data_path": csv_wgs84,
        "x_field": "lon",
        "y_field": "lat",
        "spatial_reference": 4326,
    })
    log("spec04_csv_propose", {"token": r.get("change_token") is not None})
    if not r.get("change_token"):
        print("[FAIL] add_xy_table CSV propose 失敗：%s" % r)
        all_passed = False
    else:
        commit_r = tools.confirm_commit(job_id, r["change_token"])
        log("spec04_csv_commit", commit_r)
        cnt = point_count(csv_out)
        log("spec04_csv_count", {"count": cnt})
        if cnt != 3:
            print("[FAIL] CSV 輸出點數 %s != 3" % cnt)
            all_passed = False
        else:
            pts = read_points(csv_out, 3)
            log("spec04_csv_coords", {"points": pts})
            known = [
                (121.5645, 25.0339),
                (120.6839, 24.1469),
                (120.3020, 22.6132),
            ]
            ok = True
            if pts is None:
                print("[FAIL] read_points 回傳 None，座標抽查無法執行")
                all_passed = False
                ok = False
            else:
                for i, (ex, ey) in enumerate(known):
                    if i < len(pts):
                        dx = abs(pts[i][0] - ex)
                        dy = abs(pts[i][1] - ey)
                        if dx > 0.001 or dy > 0.001:
                            print("[FAIL] 點 %d 座標偏移過大: got (%.6f, %.6f) expected (%.6f, %.6f)"
                                  % (i, pts[i][0], pts[i][1], ex, ey))
                            ok = False
                if ok:
                    print("[OK] add_xy_table CSV: 3 點座標值抽查正確")

    # Step 2: Excel 分頁路徑（Sheet1$）
    # add_xy_table 的輸出目錄由 os.path.dirname(table_path) 決定；
    # Excel 路徑經 propose_change 的 preprocess_change_spec 轉成 temp CSV 後，
    # table_path = temp CSV 路徑，因此輸出落在 temp 目錄的 _xy_converted/，
    # 不在 fixtures 下。用 propose_change 回傳的 preprocessed_data_path 計算。
    sheet1_data_path = xlsx_path.replace("\\", "/") + "\\Sheet1$"
    r = tools.propose_change(job_id, {
        "action": "add_xy_table",
        "layer": "sheet1_points",
        "data_path": sheet1_data_path,
        "x_field": "lon",
        "y_field": "lat",
        "spatial_reference": 4326,
    })
    log("spec04_sheet1_propose", {"token": r.get("change_token") is not None})
    if not r.get("change_token"):
        print("[FAIL] add_xy_table Excel Sheet1 propose 失敗：%s" % r)
        all_passed = False
    else:
        # 從 preprocess 後的 data_path 算出輸出路徑
        pp_dp = r.get("preprocessed_data_path", "")
        if pp_dp:
            sheet1_out = os.path.join(os.path.dirname(pp_dp), "_xy_converted", "sheet1_points.shp").replace("\\", "/")
        else:
            # fallback：preprocess 沒有改 data_path（不該發生但防守用）
            sheet1_out = os.path.join(FIXTURES, "_xy_converted", "sheet1_points.shp").replace("\\", "/")
        rm_shp(sheet1_out)
        commit_r = tools.confirm_commit(job_id, r["change_token"])
        log("spec04_sheet1_commit", commit_r)
        if os.path.exists(sheet1_out):
            cnt = point_count(sheet1_out)
            log("spec04_sheet1_count", {"count": cnt})
            if cnt == 2:
                print("[OK] add_xy_table Excel Sheet1: 2 點輸出正確（Sheet1 有 2 筆資料）")
            else:
                print("[FAIL] add_xy_table Excel Sheet1: 點數 %s != 2" % cnt)
                all_passed = False
        else:
            print("[FAIL] add_xy_table Excel Sheet1: 輸出檔案不存在：%s" % sheet1_out)
            all_passed = False

    # Step 3: Excel 多分頁選擇生效（「座標資料」分頁）
    # 同 Step 2：Excel → temp CSV，輸出落在 temp 目錄，用 preprocessed_data_path 計算。
    sheet2_data_path = xlsx_path.replace("\\", "/") + "\\座標資料$"
    r = tools.propose_change(job_id, {
        "action": "add_xy_table",
        "layer": "sheet2_points",
        "data_path": sheet2_data_path,
        "x_field": "lon",
        "y_field": "lat",
        "spatial_reference": 4326,
    })
    log("spec04_sheet2_propose", {"token": r.get("change_token") is not None})
    if not r.get("change_token"):
        print("[FAIL] add_xy_table Excel 座標資料 propose 失敗：%s" % r)
        all_passed = False
    else:
        pp_dp = r.get("preprocessed_data_path", "")
        if pp_dp:
            sheet2_out = os.path.join(os.path.dirname(pp_dp), "_xy_converted", "sheet2_points.shp").replace("\\", "/")
        else:
            sheet2_out = os.path.join(FIXTURES, "_xy_converted", "sheet2_points.shp").replace("\\", "/")
        rm_shp(sheet2_out)
        commit_r = tools.confirm_commit(job_id, r["change_token"])
        log("spec04_sheet2_commit", commit_r)
        if os.path.exists(sheet2_out):
            cnt = point_count(sheet2_out)
            log("spec04_sheet2_count", {"count": cnt})
            if cnt == 3:
                print("[OK] add_xy_table Excel 座標資料: 3 點輸出正確（分頁選擇生效）")
            else:
                print("[FAIL] add_xy_table Excel 座標資料: 點數 %s != 3" % cnt)
                all_passed = False
        else:
            print("[FAIL] add_xy_table Excel 座標資料: 輸出檔案不存在：%s" % sheet2_out)
            all_passed = False

    # Step 4: 缺 spatial_reference → SpatialReferenceRequiredError
    try:
        tools.propose_change(job_id, {
            "action": "add_xy_table",
            "layer": "no_srs",
            "data_path": csv_wgs84,
            "x_field": "lon",
            "y_field": "lat",
        })
        print("[FAIL] 缺 spatial_reference 應拋 SpatialReferenceRequiredError")
        all_passed = False
    except Exception as e:
        err_type = type(e).__name__
        log("spec04_no_srs", {"error_type": err_type, "message": str(e)[:100]})
        if "SpatialReferenceRequired" in err_type:
            print("[OK] 缺 spatial_reference 正確拋出 SpatialReferenceRequiredError")
        else:
            print("[FAIL] 錯誤類型不符：%s" % e)
            all_passed = False

    return all_passed
