# -*- coding: utf-8 -*-
"""doctor() 健康檢查的實作。

從 server.py 拆出來維持單檔 300 行上限（ARCH.md 第 11 節），跟
script_actions.py / script_helpers.py / script_templates.py 是同一種拆法。
server.py 只保留 @mcp.tool() 的薄殼，實際邏輯在這裡。
"""
from __future__ import annotations

from typing import Any, Callable

from arcgis_automation.engine_router import AdapterNotFoundError, detect_environment

from arcmap_mcp_server import scripts
from arcmap_mcp_server.runner import ArcGISExecutionResult

_DISCOVERY_ADVICE = [
    "確認 ArcMap（ArcGIS Desktop）已安裝且能正常啟動。",
    "可透過環境變數 ARCGIS_MAP_PYTHON 手動指定 python.exe 路徑。",
]


def run_doctor(
    server_name: str,
    run: Callable[..., ArcGISExecutionResult],
    detect: Callable[[], Any] = detect_environment,
) -> dict[str, Any]:
    """執行完整健康檢查，包含環境探測、arcpy 可用性、建議事項。

    run 與 detect 都由呼叫端注入（server._run / server.detect_environment），
    這樣這支就不必回頭 import server 造成循環相依。detect 一定要用注入的、
    而不是直接呼叫本模組匯入的 detect_environment：既有測試是 patch
    server 模組上的那個名字，寫死在這裡會讓那個 patch 失效。
    """
    checks: list[dict[str, Any]] = []
    recommendations: list[str] = []
    overall = "ready"

    # 檢查 1：Python 環境探測
    try:
        env = detect()
        checks.append({
            "name": "arcmap_python_discovery",
            "status": "pass",
            "message": "已找到 ArcMap Python：{}".format(env.python_exe),
            "details": {"python_exe": env.python_exe, "adapter": env.adapter_used},
        })
    except AdapterNotFoundError as exc:
        overall = "unavailable"
        checks.append(
            {"name": "arcmap_python_discovery", "status": "fail", "message": str(exc)})
        recommendations.extend(_DISCOVERY_ADVICE)

    # 檢查 2：arcpy 功能
    if overall != "unavailable":
        result = run(scripts.build_arcpy_health_code(), timeout_seconds=30)
        if result.status == "success":
            checks.append({
                "name": "arcpy_runtime",
                "status": "pass",
                "message": "arcpy 正常",
                "details": result.data,
            })
            if not result.data.get("is_licensed", True):
                overall = "warning"
                checks.append({
                    "name": "license_status",
                    "status": "warn",
                    "message": ("ProductInfo 回傳 NotLicensed"
                                "（常見於破解版 ArcMap，通常仍可正常使用）。"),
                })
        else:
            overall = "warning"
            checks.append({
                "name": "arcpy_runtime",
                "status": "fail",
                "message": result.error.get("message") if result.error else "arcpy 執行失敗",
                "details": result.to_dict(),
            })

    if overall == "ready":
        recommendations.append("下一步可呼叫 detect_arcmap_environment 或讀取 .mxd 檔案。")

    return {
        "status": overall,
        "server": server_name,
        "checks": checks,
        "recommendations": recommendations,
    }
