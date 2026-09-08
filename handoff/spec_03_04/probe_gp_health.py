# -*- coding: utf-8 -*-
"""SPEC 03/04 開工前必跑：確認本機 ArcMap GP 引擎目前是否健康。

背景：這台機器的授權子系統會間歇性故障——import arcpy、ProductInfo/CheckProduct
都可能秒回，但第一個真正呼叫 GP 引擎的工具（如 CreateFeatureclass_management）
卻無限期卡死。這個模式在 2026-08-25、2026-09-07（兩輪 SPEC 03/04 嘗試）都重現過，
且已用「完全不 import 本專案程式碼、直接呼叫 python27.exe」的方式獨立證實過，
排除是本專案 runner/bridge adapter 的 bug（見 project_state.md 相關段落）。

用法：
    python probe_gp_health.py

會依序測：
    1) import arcpy（應秒過）
    2) arcpy.CheckProduct('ArcInfo')（應秒過；若回 NotLicensed 也沒關係，
       polygon_to_point 用到的 FeatureToPoint 需要 Advanced/ArcInfo 授權，
       NotLicensed 常見於破解版但實務上通常仍可執行 GP 工具——不要因為看到
       NotLicensed 就提早放棄，繼續往下測才知道真的能不能跑）
    3) arcpy.CreateFeatureclass_management(...)（關鍵測試：GP 引擎本身）

若步驟 3 在逾時內完成 -> GP 引擎健康，可以放心開始 SPEC 03/04 的真機驗證。
若卡死 -> 不要再重試很多次浪費時間；記錄現象、換機或等機器恢復，不要嘗試
在程式碼裡「修好」這個問題（歷史證實這不是程式碼問題）。
"""
from __future__ import print_function

import os
import subprocess
import sys

PYTHON27 = r"C:\Python27\ArcGIS10.3\python.exe"
PROOF = "C:/Users/Tong/AppData/Local/Temp/gp_health_probe.txt"
WORKER_CODE_PATH = "C:/Users/Tong/AppData/Local/Temp/gp_health_probe_worker.py"
TIMEOUT_SECONDS = 30

_WORKER_CODE = (
    "import os\n"
    "p = '%s'\n"
    "open(p, 'w').write('step1_import_ok\\n')\n"
    "import arcpy\n"
    "open(p, 'a').write('step2_checkproduct=' + str(arcpy.CheckProduct('ArcInfo')) + '\\n')\n"
    "wk = 'C:/Users/Tong/AppData/Local/Temp/gp_health_probe_gdb'\n"
    "if not os.path.exists(wk):\n"
    "    os.makedirs(wk)\n"
    "open(p, 'a').write('step3_about_to_call_gp\\n')\n"
    "arcpy.CreateFeatureclass_management(wk, 'probe.shp', 'POINT')\n"
    "open(p, 'a').write('step4_gp_call_done\\n')\n"
) % PROOF


def main():
    if os.path.exists(PROOF):
        os.remove(PROOF)
    with open(WORKER_CODE_PATH, "w") as f:
        f.write(_WORKER_CODE)

    print("正在測試 GP 引擎健康度（最多等 %d 秒）..." % TIMEOUT_SECONDS)
    timed_out = False
    try:
        subprocess.run(
            [PYTHON27, WORKER_CODE_PATH],
            timeout=TIMEOUT_SECONDS,
            capture_output=True,
        )
    except subprocess.TimeoutExpired:
        timed_out = True

    proof_content = ""
    if os.path.exists(PROOF):
        with open(PROOF) as f:
            proof_content = f.read()

    print("--- proof 檔內容（逐行代表跑到哪一步）---")
    print(proof_content if proof_content else "(空，連 import arcpy 都沒完成)")
    print("---")

    if "step4_gp_call_done" in proof_content:
        print("[OK] GP 引擎健康，可以開始真機驗證。")
        return 0
    if timed_out:
        print("[BLOCKED] GP 引擎卡死（逾時 %ds）。" % TIMEOUT_SECONDS)
        print("這是已知的機器授權子系統間歇性故障，不是程式碼問題。")
        print("不要在此重試超過 2-3 次；請換機、或等這台機器的 GP 引擎恢復後再跑。")
        return 1
    print("[UNKNOWN] 沒逾時但也沒看到 step4，請人工檢查 proof 內容與上面的 subprocess 輸出。")
    return 2


if __name__ == "__main__":
    sys.exit(main())
