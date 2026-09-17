# -*- coding: utf-8 -*-
"""SPEC 03/04 真機驗證 launcher（10.4 專用）。

用法：
    python verify_104_launcher.py
"""
from __future__ import print_function
from __future__ import unicode_literals

import os
import sys
import tempfile
from pathlib import Path

HEREDIR = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.abspath(os.path.join(HEREDIR, "..", ".."))
sys.path.insert(0, os.path.join(PROJ, "src"))
sys.path.insert(0, PROJ)

PY27_104 = r"C:\Python27\ArcGIS10.4\python.exe"

from arcgis_automation.adapters.arcpy_legacy_bridge_adapter import (  # noqa: E402
    ArcMapLegacyBridgeAdapter,
)
from arcgis_automation.engine_router import (  # noqa: E402
    ADAPTER_ARCPY_LEGACY,
)
from arcgis_automation.jobs_store import JobsStore  # noqa: E402
from arcgis_automation.mcp_tools import MCPTools  # noqa: E402

sys.path.insert(0, HEREDIR)
from verify_helpers import (  # noqa: E402
    FIXTURES,
    PROOF_PATH,
    set_arcpy_python_exe,
)
from verify_spec03_realmachine import run_spec03  # noqa: E402
from verify_spec04_realmachine import run_spec04  # noqa: E402


def main():
    if os.path.exists(PROOF_PATH):
        os.remove(PROOF_PATH)

    if not os.path.exists(PY27_104):
        print("[ERROR] 找不到 Python 2.7 10.4：%s" % PY27_104)
        return 1

    print("使用 Python 2.7 10.4：%s" % PY27_104)
    set_arcpy_python_exe(PY27_104)

    adapter = ArcMapLegacyBridgeAdapter(
        python27_exe=PY27_104,
        timeout_seconds=120,
    )
    store = JobsStore(tempfile.mktemp())
    tools = MCPTools(store, {ADAPTER_ARCPY_LEGACY: adapter}, preview_dir=Path(PROJ))

    mxd_path = os.path.join(FIXTURES, "spec03_fixture.mxd").replace("\\", "/")
    if not os.path.exists(mxd_path):
        print("[ERROR] 找不到 spec03_fixture.mxd：%s" % mxd_path)
        return 1

    job_id_spec03 = store.create_job(mxd_path, ADAPTER_ARCPY_LEGACY, {"layers_needed": ["polygons"]})
    job_id_spec04 = store.create_job(mxd_path, ADAPTER_ARCPY_LEGACY, {"layers_needed": ["csv_points"]})

    spec03_passed = run_spec03(tools, job_id_spec03)
    spec04_passed = run_spec04(tools, job_id_spec04)
    all_passed = spec03_passed and spec04_passed

    print("\n===== 驗證結果 =====")
    if all_passed:
        print("所有 SPEC 03/04 真機驗證通過（10.4 機器）。")
        print("Proof 檔：%s" % PROOF_PATH)
        return 0
    else:
        print("部分驗證失敗，請查看上方輸出與 proof 檔：%s" % PROOF_PATH)
        return 1


if __name__ == "__main__":
    sys.exit(main())
