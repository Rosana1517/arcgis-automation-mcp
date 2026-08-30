# -*- coding: utf-8 -*-
"""獨立診斷腳本：在新機器上重新驗證「原始資料集（.shp/.kml）會不會讓 arcpy 卡死」
這條限制還成不成立。

片段常數與 _run_snippet / _write_test_kml 抽出到 _diagnostic_snippets.py，
讓主腳本維持在 300 行以內。

背景：這條限制是在另一台 ArcMap 10.3 機器上真機測出來的（對原始資料集呼叫
arcpy.mapping.Layer() / MakeFeatureLayer_management() / KMLToLayer_conversion 都會
無限期卡死），後來根查到那台機器的授權子系統本身壞掉——不確定是那台機器特有的
問題，還是所有 ArcMap 機器都會這樣。這支腳本刻意**不透過** arcgis_automation 套件
（那邊的 Adapter 已經把原始資料集擋掉了），直接測 arcpy 本身，才能驗證新機器上
這個限制到底還成不成立。

⚠️ 定位：跟 real_flow_cli.py 一樣不是 v1 正式對外介面，只服務「拿到另一台機器上
重新驗證一個技術假設」這個具體需求，放在專案根目錄、不算進 src/ 套件邊界。

⚠️ 設計取捨：每一步的 arcpy 呼叫都在**獨立子行程**裡執行，不是同行程的背景執行緒——
arcpy 有些函式在非主執行緒呼叫會直接炸 TypeError，改用子行程才能既隔離又能在逾時
時真的 kill 掉。

跑法（在目標機器上，用 ArcMap 自帶的 python.exe，不是系統 Python）：
    C:\\Python27\\ArcGIS10.4\\python.exe raw_dataset_diagnostic.py
    C:\\Python27\\ArcGIS10.4\\python.exe raw_dataset_diagnostic.py --shp "C:\\data\\real.shp" --kml "C:\\data\\real.kml"

不給 --shp/--kml 就自動產生最小測試檔案。

2026-08-29 補充：加了 --mxd 參數，單獨測 arcpy.mapping.MapDocument()。
    C:\\Python27\\ArcGIS10.4\\python.exe raw_dataset_diagnostic.py --mxd "C:\\data\\real.mxd"
"""
from __future__ import print_function, unicode_literals

import argparse
import codecs
import json
import os
import sys
import tempfile

from _diagnostic_snippets import (  # noqa: PLC0415
    _GP_BASELINE_SNIPPET,
    _KML_CONVERT_SNIPPET,
    _LICENSE_SNIPPET,
    _MAKE_SHP_SNIPPET,
    _MXD_OPEN_SNIPPET,
    _SHP_LAYER_SNIPPET,
    _SHP_MAKEFEATURELAYER_SNIPPET,
)
from _diagnostic_snippets import (
    run_snippet as _run_snippet,
)
from _diagnostic_snippets import (
    write_test_kml as _write_test_kml,
)

if sys.stdout.encoding is None:
    sys.stdout = codecs.getwriter("utf-8")(sys.stdout)


def main():
    parser = argparse.ArgumentParser(description="原始資料集（.shp/.kml）技術驗證診斷")
    parser.add_argument("--shp", help="現成的 .shp 路徑，不給就自動產生測試檔")
    parser.add_argument("--kml", help="現成的 .kml 路徑，不給就自動產生測試檔")
    parser.add_argument(
        "--mxd",
        help=(
            "要測試 arcpy.mapping.MapDocument() 開啟的 .mxd 路徑（例如卡住的那份"
            "真實專案 .mxd，或另存一份全新空白 .mxd 拿來對照）。不給就跳過這步。"
        ),
    )
    parser.add_argument(
        "--timeout", type=int, default=60, help="每一步的逾時秒數（預設 60）"
    )
    args = parser.parse_args()
    timeout = args.timeout
    python_exe = sys.executable

    if not args.mxd:
        try:
            _ask = raw_input  # noqa: F821 - Python 2 only
        except NameError:
            _ask = input
        print(
            "\n要測試 arcpy.mapping.MapDocument()（開啟 .mxd）嗎？\n"
            "要測的話，把 .mxd 完整路徑貼進來再按 Enter；不想測就直接按 Enter 略過："
        )
        answer = _ask("> ").strip().strip('"')
        if answer:
            args.mxd = answer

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

    if args.mxd:
        print("\n-- 6. arcpy.mapping.MapDocument()（目前卡住的那個 API）--")
        print("測試路徑：%s" % args.mxd)
        report["mxd_open"] = _run_snippet(
            python_exe, _MXD_OPEN_SNIPPET.format(mxd_path=args.mxd), timeout
        )
        report["mxd_open"]["tested_path"] = args.mxd
        print(json.dumps(report["mxd_open"], ensure_ascii=False))
    else:
        print("\n(跳過 MapDocument 測試：沒有加 --mxd 參數)")

    print("\n=== 摘要 ===")
    for step in (
        "license",
        "gp_baseline",
        "shp_layer",
        "shp_makefeaturelayer",
        "kml_convert",
        "mxd_open",
    ):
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
