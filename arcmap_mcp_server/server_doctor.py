# -*- coding: utf-8 -*-
"""doctor() 健康檢查的實作。

從 server.py 拆出來維持單檔 300 行上限（ARCH.md 第 11 節），跟
script_actions.py / script_helpers.py / script_templates.py 是同一種拆法。
server.py 只保留 @mcp.tool() 的薄殼，實際邏輯在這裡。
"""
from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path
from typing import Any, Callable

from arcgis_automation.engine_router import AdapterNotFoundError, detect_environment

from arcmap_mcp_server import scripts
from arcmap_mcp_server.runner import ArcGISExecutionResult

_DISCOVERY_ADVICE = [
    "確認 ArcMap（ArcGIS Desktop）已安裝且能正常啟動。",
    "可透過環境變數 ARCGIS_MAP_PYTHON 手動指定 python.exe 路徑。",
]


def _xy_staging_check() -> dict[str, Any]:
    """檢查 ArcMap 10.4.1 add_xy_table 所需的 ASCII staging 目錄。"""
    configured = os.environ.get("ARCGIS_XY_STAGING_DIR", "").strip()
    path = Path(configured) if configured else Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir())) / "ArcGISAutomation" / "xy-staging"
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".doctor-write-test"
        probe.write_text("ok", encoding="ascii")
        probe.unlink()
    except OSError as exc:
        return {"name": "xy_ascii_staging", "status": "fail", "message": "staging 目錄不可寫：%s" % exc, "details": {"path": str(path)}}
    if any(ord(char) > 127 for char in str(path)):
        return {"name": "xy_ascii_staging", "status": "warn", "message": "staging 路徑含非 ASCII 字元，ArcMap 10.4.1 可能失敗。", "details": {"path": str(path)}}
    return {"name": "xy_ascii_staging", "status": "pass", "message": "ASCII staging 可寫。", "details": {"path": str(path)}}


def _xls_provider_check() -> dict[str, Any]:
    """只檢查可用的轉換線索，不啟動 Excel 或讀取客戶檔案。"""
    libreoffice = shutil.which("soffice") or shutil.which("libreoffice")
    try:
        import importlib.util
        pywin32 = importlib.util.find_spec("win32com") is not None
    except Exception:  # pragma: no cover
        pywin32 = False
    if libreoffice or pywin32:
        return {"name": "xls_provider_hint", "status": "warn",
                "message": "找到 Excel/轉換工具線索；仍需使用隔離 .xls 實檔驗證。",
                "details": {"libreoffice": libreoffice, "pywin32": pywin32}}
    return {"name": "xls_provider_hint", "status": "warn",
            "message": "未找到 Excel COM 或 LibreOffice；.xls 真機流程不可宣稱已支援。",
            "details": {"libreoffice": None, "pywin32": False}}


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

    staging = _xy_staging_check()
    checks.append(staging)
    if staging["status"] == "fail" and overall == "ready":
        overall = "warning"
        recommendations.append("請建立可寫的 ASCII staging 目錄，或設定 ARCGIS_XY_STAGING_DIR。")

    checks.append(_xls_provider_check())
    recommendations.append(".xls 仍需用隔離實檔完成 ArcMap worker 驗證；provider hint 不是成功證據。")

    return {
        "status": overall,
        "server": server_name,
        "checks": checks,
        "recommendations": recommendations,
    }
