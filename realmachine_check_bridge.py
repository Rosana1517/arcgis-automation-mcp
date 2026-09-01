# -*- coding: utf-8 -*-
"""真機檢查：透過 subprocess 橋接呼叫 ArcMapLegacyBridgeAdapter.read_state()。

⚠️ 這不是 pytest 測試，是要在「裝了 ArcMap 的機器」上手動執行的檢查腳本。
檔名刻意不用 test_ 開頭：這支在 import 階段就會實際去開 .mxd，被 pytest
收集到的話，光是「收集測試」就會跑起真的 arcpy 操作。

跑法：
    python realmachine_check_bridge.py

ArcMap 的 Python 2.7 路徑預設交給 engine_router 自動偵測，需要指定時用環境變數：
    set ARCGIS_MAP_PYTHON=C:\\Python27\\ArcGIS10.4\\python.exe
"""
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_HERE, "src"))

from arcgis_automation.adapters.arcpy_legacy_bridge_adapter import (  # noqa: E402
    ArcMapLegacyBridgeAdapter,
)


def _python27_exe() -> str:
    """找出 ArcMap 自帶的 python.exe。

    原本寫死 C:\\Python27\\ArcGIS10.3\\python.exe，但這個專案的部署目標是
    ArcMap 10.4.1，寫死的路徑在目標機器上根本不存在。
    """
    override = os.environ.get("ARCGIS_MAP_PYTHON", "").strip()
    if override:
        return override
    from arcgis_automation.engine_router import detect_environment

    return detect_environment().python_exe


def _fixture_mxd() -> str:
    """要檢查的 .mxd：優先用 %TEMP% 下的，否則退回 repo 內附的樣本。"""
    from_temp = os.path.join(os.environ.get("TEMP", ""), "test_project.mxd")
    if os.path.isfile(from_temp):
        return from_temp
    return os.path.join(_HERE, "test_project.mxd")


def main() -> int:
    mxd_path = _fixture_mxd()
    if not os.path.isfile(mxd_path):
        sys.stderr.write("找不到 .mxd：%s\n" % mxd_path)
        return 1
    sys.stderr.write("使用 .mxd：%s\n" % mxd_path)
    adapter = ArcMapLegacyBridgeAdapter(
        python27_exe=_python27_exe(),
        timeout_seconds=60,
    )
    print(json.dumps(adapter.read_state(mxd_path), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
