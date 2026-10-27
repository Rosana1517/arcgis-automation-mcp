# -*- coding: utf-8 -*-
"""KF-017：真機驗收腳本接線——有 ArcGIS 的機器自動執行，無則跳過。

真機腳本（realmachine_*.py）此前只靠人工執行，真機退化不會有任何自動
訊號（KF-017 的原始抱怨）。本包裝把 v2.5 Buffer 垂直切片的兩支驗收腳本
接進 pytest：

- `realmachine_workspace_boundary_acceptance.py`（KF-015/SA-01 邊界政策）
- `realmachine_buffer_orchestrator_acceptance.py`（KF-012 端到端全鏈路）

跳過條件是 ArcGIS Python 不存在（客戶機器無 ArcGIS 時如實跳過，
`-rs` 可查原因）；存在時逐支以子程序執行，exit code 非 0 即失敗。
案例級的 PASS／NOT_RUN 細節在腳本輸出的 JSON 摘要（資產缺失或 arcpy
不可用時腳本如實回報 NOT_RUN 且 exit 0——那是環境限制訊號，不是 PASS
宣稱；本測試釘的是「腳本能跑且沒有案例 FAIL」）。

四支 MCP stdio 驗收腳本（stdio/csv_chinese/xls/xlsx）需要 MCP server
生命週期管理，維持人工執行，由 VALIDATION_STATUS.md 引用保持探索性。
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

# P0-5：本檔以 subprocess 跑真機驗收腳本，需要可用的 ArcMap／GP 引擎。
# 不進 pre-commit（該機器上引擎可能掛掉），改由 verify_status.py 手動／nightly 跑。
pytestmark = pytest.mark.realmachine

TESTS_DIR = Path(__file__).parent
ARCGIS_PYTHON = Path(r"C:\Python27\ArcGIS10.4\python.exe")

_SLICE_SCRIPTS = (
    "realmachine_workspace_boundary_acceptance.py",
    "realmachine_buffer_orchestrator_acceptance.py",
)


def _arcgis_python_available() -> bool:
    return ARCGIS_PYTHON.exists()


@pytest.mark.skipif(
    not _arcgis_python_available(),
    reason="本機無 ArcGIS Python（%s），真機驗收腳本無法執行" % ARCGIS_PYTHON,
)
@pytest.mark.parametrize("script", _SLICE_SCRIPTS)
def test_realmachine_slice_acceptance_script_passes(script):
    result = subprocess.run(
        [sys.executable, str(TESTS_DIR / script)],
        capture_output=True,
        text=True,
        timeout=600,
    )
    assert result.returncode == 0, "%s 失敗（exit %d）：\n%s" % (
        script, result.returncode, (result.stdout or "")[-2000:],
    )
