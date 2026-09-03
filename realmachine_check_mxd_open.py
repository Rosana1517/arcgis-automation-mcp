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
import locale
import os
import sys

import arcpy

# ArcMap 10.3 的 arcpy 在中文 Windows 上回傳的圖層名稱是 cp950 位元組字串（str），
# 不是 unicode。直接丟給 json.dumps(ensure_ascii=False) 會炸：
#   UnicodeDecodeError: 'ascii' codec can't decode byte 0xa6
# （實測於本機 ArcMap 10.3，圖層名含中文）。先解碼成 unicode 再序列化。
_ENC = locale.getpreferredencoding() or "cp950"


def _u(value):
    """Python 2 的位元組字串解成 unicode；已是 unicode 或其他型別就原樣回傳。"""
    if isinstance(value, bytes):
        return value.decode(_ENC, "replace")
    return value


def _fixture_mxd():
    """要檢查的 .mxd：優先用 %TEMP% 下的，否則退回 repo 內附的樣本。"""
    from_temp = os.path.join(os.environ.get("TEMP", ""), "test_project.mxd")
    if os.path.isfile(from_temp):
        return from_temp
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_project.mxd")


def main():
    mxd_path = _fixture_mxd()
    if not os.path.isfile(mxd_path):
        sys.stderr.write("找不到 .mxd：%s\n" % mxd_path)
        return 1
    sys.stderr.write("使用 .mxd：%s\n" % mxd_path)

    mxd = arcpy.mapping.MapDocument(mxd_path)
    data_frames = arcpy.mapping.ListDataFrames(mxd)
    layers = []
    for df in data_frames:
        for layer in arcpy.mapping.ListLayers(mxd, "", df):
            layers.append(_u(layer.name))

    payload = json.dumps({
        "ok": True,
        "data_frames": [_u(d.name) for d in data_frames],
        "layers": layers,
        "mxd_path": _u(mxd_path),
    }, ensure_ascii=False)
    # 這支只會用 ArcMap 自帶的 Python 2.7 跑，payload 是 unicode。
    # Windows console 的 codepage 未必是 UTF-8，明確編碼再寫出，
    # 讓輸出無論被導向到檔案或管線都是穩定的 UTF-8。
    sys.stdout.write(payload.encode("utf-8"))
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
