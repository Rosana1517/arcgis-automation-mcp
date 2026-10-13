"""產生可交付給支援人員的最小診斷包；刻意不收集秘密或完整環境變數。"""
from __future__ import annotations

import json
import os
import platform
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from arcmap_mcp_server import __version__

_SECRET_WORDS = ("KEY", "TOKEN", "SECRET", "PASSWORD", "AUTH", "LICENSE")


def _safe_env() -> dict[str, str]:
    return {k: ("<redacted>" if any(w in k.upper() for w in _SECRET_WORDS) else v)
            for k, v in os.environ.items() if k.startswith("ARCGIS_") or k.startswith("MCP_")}


def _arcmap_summary() -> dict[str, Any]:
    """以既有 engine router／runner 收集非敏感 ArcMap runtime 摘要。"""
    try:
        from arcgis_automation.engine_router import detect_environment
        from arcmap_mcp_server import runner, scripts

        environment = detect_environment()
        result = runner.run_in_arcmap(
            scripts.build_arcpy_health_code(),
            python_exe=environment.python_exe,
            timeout_seconds=30,
        )
        return {
            "status": result.status,
            "adapter": environment.adapter_used,
            "python_exe": environment.python_exe,
            "health": result.data if result.status == "success" else {"error": result.error},
        }
    except Exception as exc:  # diagnostics must still be deliverable when ArcMap is absent
        return {"status": "unavailable", "error_type": type(exc).__name__, "message": str(exc)}


def collect_diagnostics(
    output_dir: str | Path,
    *,
    audit_log: str | Path | None = None,
    include_arcmap: bool = False,
) -> Path:
    """寫出 diagnostics.json 與 ZIP，回傳 ZIP 路徑。"""
    target = Path(output_dir)
    target.mkdir(parents=True, exist_ok=True)
    payload: dict[str, Any] = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "application_version": __version__,
        "python": platform.python_version(),
        "platform": platform.platform(),
        "environment": _safe_env(),
        "mcp": {"server": "arcmap_mcp_server", "raw_arcpy_enabled": os.environ.get("ARCMAP_ALLOW_RAW_ARCPY") == "1"},
        "arcmap": _arcmap_summary() if include_arcmap else {"status": "not_probed"},
    }
    json_path = target / "diagnostics.json"
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    zip_path = target / "arcgis-automation-diagnostics.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.write(json_path, "diagnostics.json")
        if audit_log and Path(audit_log).is_file():
            archive.write(audit_log, "audit.log")
    return zip_path
