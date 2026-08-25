# -*- coding: utf-8 -*-
"""獨立診斷腳本：在新機器上重新驗證「原始資料集（.shp/.kml）會不會讓 arcpy 卡死」
這條限制還成不成立。

背景：這條限制是在另一台 ArcMap 10.3 機器上真機測出來的（對原始資料集呼叫
arcpy.mapping.Layer() / MakeFeatureLayer_management() / KMLToLayer_conversion 都會
無限期卡死），後來根查到那台機器的授權子系統本身壞掉——不確定是那台機器特有的
問題，還是所有 ArcMap 機器都會這樣。這支腳本刻意**不透過** arcgis_automation 套件
（那邊的 Adapter 已經把原始資料集擋掉了），直接測 arcpy 本身，才能驗證新機器上
這個限制到底還成不成立。

⚠️ 定位：跟 real_flow_cli.py 一樣不是 v1 正式對外介面，只服務「拿到另一台機器上
重新驗證一個技術假設」這個具體需求，放在專案根目錄、不算進 src/ 套件邊界。

⚠️ 設計取捨（第一版用 threading + join(timeout) 實測失敗後改的）：每一步的 arcpy
呼叫都在**獨立子行程**裡執行，不是同行程的背景執行緒——實測發現 arcpy 有些函式
（如 arcpy.management.*）在非主執行緒呼叫會直接炸 TypeError，不是真正線程安全，
改用子行程才能既隔離又能在逾時時真的 kill 掉（背景執行緒逾時了也殺不掉，還可能
繼續卡著佔資源；子行程 Popen.kill() 是真的能中止）。

跑法（在目標機器上，用 ArcMap 自帶的 python.exe，不是系統 Python）：
    C:\\Python27\\ArcGIS10.4\\python.exe raw_dataset_diagnostic.py
    C:\\Python27\\ArcGIS10.4\\python.exe raw_dataset_diagnostic.py --shp "C:\\data\\real.shp" --kml "C:\\data\\real.kml"

不給 --shp/--kml 就自動產生最小測試檔案。
"""
from __future__ import print_function
from __future__ import unicode_literals

import argparse
import codecs
import json
import os
import subprocess
import sys
import tempfile
import time

# Python 2 的 print 對著沒有宣告編碼的輸出（導向檔案／管線時常見）預設用 ascii，
# 中文字直接 UnicodeEncodeError——這個專案在 legacy_bridge_worker.py／
# arcpy_legacy_adapter.py 都踩過同一類地雷，這裡用同一套修法：沒有編碼可用時
# 強制包成 UTF-8 writer，寧可主控台顯示亂碼（codepage 顯示問題，資料本身沒壞），
# 也不要腳本直接死在印字這一步。
if sys.stdout.encoding is None:
    sys.stdout = codecs.getwriter("utf-8")(sys.stdout)

_STEP_TIMEOUT_SECONDS = 60
_POLL_INTERVAL_SECONDS = 0.5


def _run_snippet(python_exe, code, timeout_seconds):
    """在獨立子行程跑一段 Python 程式碼，逾時真的能 kill 掉。

    Python 2.7 的 subprocess.Popen 沒有 wait(timeout=...) 這個參數（3.3+ 才有），
    這裡自己用 poll() 迴圈手動實作逾時判斷，維持 2/3 相容。子行程把結果印成單行
    JSON 到 stdout，這裡只解析最後一行——中間不管印了什麼雜訊都不會污染解析
    （跟 legacy_bridge_worker.py 的做法一致）。
    """
    t0 = time.time()
    proc = subprocess.Popen(
        [python_exe, "-c", code], stdout=subprocess.PIPE, stderr=subprocess.PIPE
    )
    while proc.poll() is None:
        if time.time() - t0 > timeout_seconds:
            proc.kill()
            proc.wait()
            return {
                "ok": False,
                "timeout": True,
                "elapsed_seconds": time.time() - t0,
                "error": "超過 %d 秒沒有回應，已強制中止子行程" % timeout_seconds,
            }
        time.sleep(_POLL_INTERVAL_SECONDS)

    elapsed = time.time() - t0
    stdout, stderr = proc.communicate()
    stdout = stdout.decode("utf-8", "replace").strip()
    stderr = stderr.decode("utf-8", "replace").strip()

    if proc.returncode != 0:
        return {"ok": False, "timeout": False, "elapsed_seconds": elapsed, "error": stderr or stdout}

    last_line = stdout.splitlines()[-1] if stdout else ""
    try:
        payload = json.loads(last_line)
    except ValueError:
        return {
            "ok": False,
            "timeout": False,
            "elapsed_seconds": elapsed,
            "error": "子行程沒有輸出合法 JSON：%r" % (stdout,),
        }
    payload["elapsed_seconds"] = elapsed
    payload["timeout"] = False
    return payload


_LICENSE_SNIPPET = (
    "import arcpy, json\n"
    "print(json.dumps({'ok': True, "
    "'ProductInfo': arcpy.ProductInfo(), "
    "'CheckProduct_ArcInfo': arcpy.CheckProduct('ArcInfo')}))\n"
)

_GP_BASELINE_SNIPPET = (
    "import arcpy, json, os\n"
    "scratch = r'{scratch}'\n"
    "arcpy.management.CreateFeatureclass(scratch, 'baseline.shp', 'POINT')\n"
    "print(json.dumps({{'ok': True, 'out': os.path.join(scratch, 'baseline.shp')}}))\n"
)

_MAKE_SHP_SNIPPET = (
    "import arcpy, json\n"
    "base = r'{shp_path}'\n"
    "if arcpy.Exists(base):\n"
    "    arcpy.management.Delete(base)\n"
    "arcpy.management.CreateFeatureclass(r'{folder}', r'{name}', 'POINT')\n"
    "with arcpy.da.InsertCursor(base, ['SHAPE@XY']) as cur:\n"
    "    cur.insertRow([(121.5, 25.05)])\n"
    "print(json.dumps({{'ok': True, 'out': base}}))\n"
)

_SHP_LAYER_SNIPPET = (
    "import arcpy, json\n"
    "layer = arcpy.mapping.Layer(r'{shp_path}')\n"
    "print(json.dumps({{'ok': True, 'layer_name': layer.name}}))\n"
)

_SHP_MAKEFEATURELAYER_SNIPPET = (
    "import arcpy, json\n"
    "arcpy.management.MakeFeatureLayer(r'{shp_path}', 'diag_lyr')\n"
    "print(json.dumps({{'ok': True}}))\n"
)

_KML_CONVERT_SNIPPET = (
    "import arcpy, json, os\n"
    "out_dir = r'{kml_out}'\n"
    "if not os.path.exists(out_dir):\n"
    "    os.makedirs(out_dir)\n"
    "arcpy.conversion.KMLToLayer(r'{kml_path}', out_dir, 'diag_kml')\n"
    "print(json.dumps({{'ok': True, 'out': out_dir}}))\n"
)


def _write_test_kml(path):
    content = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<kml xmlns="http://www.opengis.net/kml/2.2">\n'
        "  <Document>\n"
        "    <name>diagnostic_test</name>\n"
        "    <Placemark>\n"
        "      <name>point1</name>\n"
        "      <Point><coordinates>121.5,25.05,0</coordinates></Point>\n"
        "    </Placemark>\n"
        "  </Document>\n"
        "</kml>\n"
    )
    with open(path, "wb") as f:
        f.write(content.encode("utf-8"))
    return path


def main():
    parser = argparse.ArgumentParser(description="原始資料集（.shp/.kml）技術驗證診斷")
    parser.add_argument("--shp", help="現成的 .shp 路徑，不給就自動產生測試檔")
    parser.add_argument("--kml", help="現成的 .kml 路徑，不給就自動產生測試檔")
    parser.add_argument(
        "--timeout", type=int, default=_STEP_TIMEOUT_SECONDS, help="每一步的逾時秒數（預設 60）"
    )
    args = parser.parse_args()
    timeout = args.timeout
    python_exe = sys.executable

    print("=== 原始資料集技術驗證診斷 ===")
    print("Python: %s" % sys.version)
    print("python_exe: %s" % python_exe)

    scratch = tempfile.mkdtemp(prefix="arcgis_diag_")
    print("暫存目錄：%s" % scratch)

    report = {}

    print("\n-- 1. 授權狀態 --")
    report["license"] = _run_snippet(python_exe, _LICENSE_SNIPPET, timeout)
    print(json.dumps(report["license"], ensure_ascii=False))

    print("\n-- 2. GP 引擎基本健檢（CreateFeatureclass，不碰原始資料集）--")
    report["gp_baseline"] = _run_snippet(
        python_exe, _GP_BASELINE_SNIPPET.format(scratch=scratch), timeout
    )
    print(json.dumps(report["gp_baseline"], ensure_ascii=False))

    shp_path = args.shp
    if not shp_path:
        print("\n-- 準備測試用 .shp（自動產生）--")
        shp_path = os.path.join(scratch, "raw_test.shp")
        gen = _run_snippet(
            python_exe,
            _MAKE_SHP_SNIPPET.format(shp_path=shp_path, folder=scratch, name="raw_test.shp"),
            timeout,
        )
        print(json.dumps(gen, ensure_ascii=False))
        if not gen.get("ok"):
            shp_path = None

    if shp_path:
        print("\n-- 3. arcpy.mapping.Layer() 對原始 .shp（舊機器卡死的那個呼叫）--")
        report["shp_layer"] = _run_snippet(
            python_exe, _SHP_LAYER_SNIPPET.format(shp_path=shp_path), timeout
        )
        print(json.dumps(report["shp_layer"], ensure_ascii=False))

        print("\n-- 4. arcpy.MakeFeatureLayer_management() 對原始 .shp --")
        report["shp_makefeaturelayer"] = _run_snippet(
            python_exe, _SHP_MAKEFEATURELAYER_SNIPPET.format(shp_path=shp_path), timeout
        )
        print(json.dumps(report["shp_makefeaturelayer"], ensure_ascii=False))
    else:
        print("\n(跳過 .shp 測試：沒有可用的測試檔案)")

    kml_path = args.kml
    if not kml_path:
        print("\n-- 準備測試用 .kml（自動產生）--")
        kml_path = os.path.join(scratch, "raw_test.kml")
        _write_test_kml(kml_path)
        print(json.dumps({"ok": True, "out": kml_path}, ensure_ascii=False))

    if kml_path:
        print("\n-- 5. arcpy.KMLToLayer_conversion() --")
        kml_out = os.path.join(scratch, "kml_out")
        report["kml_convert"] = _run_snippet(
            python_exe,
            _KML_CONVERT_SNIPPET.format(kml_path=kml_path, kml_out=kml_out),
            timeout,
        )
        print(json.dumps(report["kml_convert"], ensure_ascii=False))
    else:
        print("\n(跳過 .kml 測試：沒有可用的測試檔案)")

    print("\n=== 摘要 ===")
    for step in ("license", "gp_baseline", "shp_layer", "shp_makefeaturelayer", "kml_convert"):
        result = report.get(step)
        if result is None:
            print("%-22s %-8s (跳過)" % (step, "SKIP"))
            continue
        status = "TIMEOUT" if result.get("timeout") else ("PASS" if result.get("ok") else "FAIL")
        print(
            "%-22s %-8s %6.2fs  %s"
            % (step, status, result.get("elapsed_seconds", 0.0), result.get("error", ""))
        )

    report_path = os.path.join(scratch, "diagnostic_report.json")
    with open(report_path, "w") as f:
        json.dump(report, f, indent=2)
    print("\n完整報告：%s" % report_path)


if __name__ == "__main__":
    main()
