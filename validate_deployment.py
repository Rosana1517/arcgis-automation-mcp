"""部署前置檢查；回傳非零代表目前不適合交付。"""
from __future__ import annotations

import json
import importlib.util
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
from validate_packaging_manifest import validate as validate_packaging_manifest


def checks() -> list[dict[str, str]]:
    results = []
    def add(name: str, ok: bool, message: str) -> None:
        results.append({"name": name, "status": "pass" if ok else "fail", "message": message})
    add("mcp_server", (ROOT / "arcmap_mcp_server" / "server.py").is_file(), "server.py")
    add("mcp_config", (ROOT / ".mcp.json").is_file(), ".mcp.json")
    add("quick_start", (ROOT / "快速開始.md").is_file(), "快速開始.md")
    add("support_matrix", (ROOT / "SUPPORT_MATRIX.md").is_file(), "SUPPORT_MATRIX.md")
    add("acceptance_checklist", (ROOT / "客戶試點驗收清單.md").is_file(), "客戶試點驗收清單.md")
    add("commercial_status", (ROOT / "COMMERCIAL_READINESS_STATUS.md").is_file(), "COMMERCIAL_READINESS_STATUS.md")
    packaging = validate_packaging_manifest()
    add("packaging_manifest", bool(packaging["ready"]),
        "build_exe.ps1 來源檔案完整" if packaging["ready"] else str(packaging))
    add("raw_arcpy_default_off", os.environ.get("ARCMAP_ALLOW_RAW_ARCPY", "0") != "1", "raw ArcPy 必須關閉")
    staging = os.environ.get("ARCGIS_XY_STAGING_DIR", "").strip()
    add("xy_staging", bool(staging) and Path(staging).is_dir(), staging or "未設定 ARCGIS_XY_STAGING_DIR")
    openpyxl_available = importlib.util.find_spec("openpyxl") is not None
    add("openpyxl_runtime", openpyxl_available,
        "openpyxl 可用" if openpyxl_available else "缺少 openpyxl；.xlsx workflow 無法執行")
    return results


def main() -> int:
    results = checks()
    print(json.dumps({"ready": all(r["status"] == "pass" for r in results), "checks": results}, ensure_ascii=False, indent=2))
    return 0 if all(r["status"] == "pass" for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
