"""檢查 build_exe.ps1 引用的打包來源檔案；不執行安裝或 PyInstaller。"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SCRIPT = ROOT / "build_exe.ps1"


def validate() -> dict[str, object]:
    text = SCRIPT.read_text(encoding="utf-8")
    sources = re.findall(r'"--add-data",\s*"([^;"]+);', text)
    unresolved = [path for path in sources if path.startswith("$")]
    missing = [path for path in sources if not path.startswith("$")
               and not (ROOT / path).is_file()]
    expected = ["real_flow_gui.py", "real_flow_cli.py", "src/arcgis_automation/workflow"]
    expected += [
        "src/arcgis_automation/adapters/arcpy_legacy_adapter.py",
        "src/arcgis_automation/adapters/arcpy_legacy_data_sources.py",
        "src/arcgis_automation/adapters/arcpy_legacy_geoprocessing.py",
        "src/arcgis_automation/adapters/arcpy_legacy_editing.py",
        "src/arcgis_automation/adapters/arcpy_legacy_bridge_temp.py",
        "src/arcgis_automation/adapters/arcpy_legacy_license_fallback.py",
    ]
    missing_expected = [path for path in expected
                        if not (ROOT / path).exists()]
    return {"script": str(SCRIPT), "source_count": len(sources),
            "missing_sources": missing, "unresolved_sources": unresolved,
            "missing_expected": missing_expected,
            "ready": not missing and not missing_expected}


def main() -> int:
    report = validate()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ready"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
