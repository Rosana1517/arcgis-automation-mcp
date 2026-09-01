# -*- coding: utf-8 -*-
"""真機檢查：確認 .mxd 能被 arcpy.mapping.MapDocument 正常開啟。

⚠️ 這不是 pytest 測試，是要用「ArcMap 自帶的 Python 2.7」執行的檢查腳本。
檔名刻意不用 test_ 開頭：這支在 import 階段就 import arcpy 並實際開檔，
被 pytest 收集到的話，光是「收集測試」就會跑起真的 arcpy 操作（在沒有
ArcMap 的開發機上則是直接 collection error）。

跑法（用 ArcMap 的 python.exe，不是開發機的 Python 3）：
    "C:\\Python27\\ArcGIS10.4\\python.exe" realmachine_check_mxd_open.py
"""
import json
import os
import sys

import arcpy


def main():
    mxd_path = os.path.join(os.environ["TEMP"], "test_project.mxd")
    if not os.path.isfile(mxd_path):
        sys.stderr.write("找不到 .mxd：%s\n" % mxd_path)
        return 1

    mxd = arcpy.mapping.MapDocument(mxd_path)
    data_frames = arcpy.mapping.ListDataFrames(mxd)
    layers = []
    for df in data_frames:
        for layer in arcpy.mapping.ListLayers(mxd, "", df):
            layers.append(layer.name)

    print(json.dumps({
        "ok": True,
        "data_frames": [d.name for d in data_frames],
        "layers": layers,
        "mxd_path": mxd_path,
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
