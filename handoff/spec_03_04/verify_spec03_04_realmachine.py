# -*- coding: utf-8 -*-
"""SPEC 03 / SPEC 04 真機驗證腳本（薄殼 orchestrator）。

透過真實 ArcMapLegacyBridgeAdapter（Python 3 → Python 2.7 subprocess）跑通：

SPEC 03（見 verify_spec03_realmachine.py）：
  - polygon_to_point CENTROID / INSIDE 兩種模式，輸出點數應 == 輸入面數（3）
  - kml_export .kml / .kmz 兩種副檔名（LayerToKML 在 ArcMap 10.3 無效，
    已由 _apply_kml_export 裡的 pure-Python fallback 處理）
  - 找不到圖層時正確拋出 LayerNotFoundError（跨行程序列化）

SPEC 04（見 verify_spec04_realmachine.py）：
  - add_xy_table CSV（WGS84 3 點），抽查座標值
  - add_xy_table Excel 分頁路徑語法（file.xlsx\\Sheet1$）
  - add_xy_table Excel 多分頁選擇生效（指定非第一分頁）
  - 缺 spatial_reference → SpatialReferenceRequiredError（在 arcpy 呼叫前擋下）

每步都用磁碟上的獨立證據確認（proof 檔 + 檔案存在檢查 + 座標值抽查），
不單單依賴 propose_change / confirm_commit 回傳的 success: True。

這支檔案只負責建環境、建 job、依序呼叫兩個 SPEC 的驗證函式、印總結——
邏輯本身在 verify_spec03_realmachine.py / verify_spec04_realmachine.py /
verify_helpers.py（拆檔維持 300 行上限，ARCH.md 第 11 節）。

用法：
    python verify_spec03_04_realmachine.py
"""
from __future__ import print_function
from __future__ import unicode_literals

import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from verify_helpers import FIXTURES, PROJ, PROOF_PATH  # noqa: E402
from verify_spec03_realmachine import run_spec03  # noqa: E402
from verify_spec04_realmachine import run_spec04  # noqa: E402

from arcgis_automation.adapters.arcpy_legacy_bridge_adapter import (  # noqa: E402
    ArcMapLegacyBridgeAdapter,
)
from arcgis_automation.jobs_store import JobsStore  # noqa: E402
from arcgis_automation.mcp_tools import MCPTools  # noqa: E402
from arcgis_automation.engine_router import detect_environment  # noqa: E402


def main():
    if os.path.exists(PROOF_PATH):
        os.remove(PROOF_PATH)

    env = detect_environment()
    print("偵測到環境：%s (python=%s)" % (env.adapter_used, env.python_exe))

    adapter = ArcMapLegacyBridgeAdapter(
        python27_exe=env.python_exe,
        timeout_seconds=120,
    )
    store = JobsStore(tempfile.mktemp())
    tools = MCPTools(store, {env.adapter_used: adapter}, preview_dir=Path(PROJ))

    mxd_path = os.path.join(FIXTURES, "spec03_fixture.mxd").replace("\\", "/")
    if not os.path.exists(mxd_path):
        print("[ERROR] 找不到 spec03_fixture.mxd，請先跑 build_fixture_mxd.py")
        return 1

    job_id_spec03 = store.create_job(mxd_path, env.adapter_used, {"layers_needed": ["polygons"]})
    job_id_spec04 = store.create_job(mxd_path, env.adapter_used, {"layers_needed": ["csv_points"]})

    spec03_passed = run_spec03(tools, job_id_spec03)
    spec04_passed = run_spec04(tools, job_id_spec04)
    all_passed = spec03_passed and spec04_passed

    print("\n===== 驗證結果 =====")
    if all_passed:
        print("所有 SPEC 03/04 真機驗證通過。")
        print("Proof 檔：%s" % PROOF_PATH)
        return 0
    else:
        print("部分驗證失敗，請查看上方輸出與 proof 檔：%s" % PROOF_PATH)
        return 1


if __name__ == "__main__":
    sys.exit(main())
