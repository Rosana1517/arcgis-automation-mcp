# -*- coding: utf-8 -*-
"""ArcMap 10.4 機器健康檢查探針。

在 Python 3 環境中執行，啟動 Python 2.7 (ArcGIS 10.4) 子行程，
用 subprocess timeout 強制攔截 GP 引擎卡死的情況。

驗證順序：
  1) import arcpy                          → 秒過為正常
  2) arcpy.CheckProduct('ArcInfo')         → 記錄結果（NotLicensed 仍可繼續）
  3) arcpy.CreateFeatureclass_management   → 關鍵測試：GP 引擎是否真能動

結論判讀：
  proof 檔出現 step4_gp_call_done        → GP 引擎健康，可開始真機驗證
  逾時（>30s）或 step3 之後就停          → 授權子系統問題，跟 10.3 那台一樣
"""
from __future__ import print_function

import os
import subprocess
import sys

PYTHON27_104 = r"C:\Python27\ArcGIS10.4\python.exe"
PROOF = r"C:\Users\Tong\AppData\Local\Temp\gp_health_probe_104.txt"
WORKER_CODE_PATH = r"C:\Users\Tong\AppData\Local\Temp\gp_health_probe_worker_104.py"
TIMEOUT_SECONDS = 30

_WORKER_CODE = (
    "# -*- coding: utf-8 -*-\n"
    "import os\n"
    "p = '%s'\n"
    "open(p, 'w').write('step1_import_ok\\n')\n"
    "import arcpy\n"
    "open(p, 'a').write('step2_checkproduct=' + str(arcpy.CheckProduct('ArcInfo')) + '\\n')\n"
    "wk = r'C:/Users/Tong/AppData/Local/Temp/gp_health_probe_gdb_104'\n"
    "if not os.path.exists(wk):\n"
    "    os.makedirs(wk)\n"
    "open(p, 'a').write('step3_about_to_call_gp\\n')\n"
    "arcpy.CreateFeatureclass_management(wk, 'probe.shp', 'POINT')\n"
    "open(p, 'a').write('step4_gp_call_done\\n')\n"
    "print('GP tool OK')\n"
) % PROOF


def main():
    # 確認 python27 10.4 存在
    if not os.path.exists(PYTHON27_104):
        print("[ERROR] 找不到 ArcGIS 10.4 Python：{}".format(PYTHON27_104))
        return 2

    print("=" * 60)
    print("ArcMap 10.4 GP 引擎健康檢查")
    print("Python 路徑：{}".format(PYTHON27_104))
    print("最多等待 {} 秒".format(TIMEOUT_SECONDS))
    print("=" * 60)

    if os.path.exists(PROOF):
        os.remove(PROOF)
    with open(WORKER_CODE_PATH, "w", encoding="utf-8") as f:
        f.write(_WORKER_CODE)

    timed_out = False
    stdout_text = ""
    stderr_text = ""
    try:
        result = subprocess.run(
            [PYTHON27_104, WORKER_CODE_PATH],
            timeout=TIMEOUT_SECONDS,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
        )
        stdout_text = result.stdout
        stderr_text = result.stderr
        print("[subprocess exit code] {}".format(result.returncode))
    except subprocess.TimeoutExpired as exc:
        timed_out = True
        print("[subprocess] 逾時已強制終止")
        if exc.stdout:
            stdout_text = exc.stdout.decode("utf-8", errors="replace")
        if exc.stderr:
            stderr_text = exc.stderr.decode("utf-8", errors="replace")

    proof_content = ""
    if os.path.exists(PROOF):
        with open(PROOF, encoding="utf-8") as f:
            proof_content = f.read()

    print("")
    print("--- proof 檔內容（逐行代表跑到哪一步）---")
    print(proof_content if proof_content else "(空，連 import arcpy 都沒完成)")
    print("---")

    if stdout_text:
        print("[stdout] " + stdout_text.strip())
    if stderr_text:
        print("[stderr] " + stderr_text.strip())

    print("")
    if "step4_gp_call_done" in proof_content:
        print("[OK] GP 引擎健康，可以開始真機驗證。")
        return 0
    if timed_out:
        print("[BLOCKED] GP 引擎卡死（逾時 %ds）。".format(TIMEOUT_SECONDS))
        print("這是授權子系統問題，跟 10.3 那台現象一樣。")
        return 1
    print("[UNKNOWN] 沒逾時但也沒看到 step4，請人工檢查 proof 內容與上面的輸出。")
    return 2


if __name__ == "__main__":
    sys.exit(main())
