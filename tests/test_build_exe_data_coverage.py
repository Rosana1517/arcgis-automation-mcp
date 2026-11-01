# -*- coding: utf-8 -*-
"""B1 護欄：build_exe.ps1 的 --add-data 必須覆蓋 worker 端的 import 閉包。

2026-10-21（商業化 B1）真機驗收當場抓到：`arcpy_adapter_utils.py:15` import 的
`workspace_paths.py` 沒被列進 `build_exe.ps1` 的 `--add-data`，PyInstaller 把它
編進 PYZ（Py3 端用得到），但 ArcMap 的 Py2.7 worker 是**外部行程**，只認磁碟上
真實存在的 .py——於是 `ImportError: No module named workspace_paths`，EXE 在
GP 健康檢查就死。這與 2026-08-29 那次（`arcpy_legacy_data_sources.py` 漏列）
是同一型事故，而 build_exe.ps1 的註解早已明言「這份清單必須手動同步維護」。

本支測試把「手動同步」變成機械約束：以 AST 走 `legacy_bridge_worker.py` 的
`arcgis_automation.*` import 閉包，斷言每一個模組檔都出現在打包腳本的
`--add-data` 清單裡。漏一個就紅，並告訴你漏了哪幾個。

不在這裡跑 PyInstaller（建置屬 build_exe.ps1 的職責，見
tests/test_dist_exe_smoke.py 管 EXE 本身的存在性與新舊度）。
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = REPO_ROOT / "src"
BUILD_SCRIPT = REPO_ROOT / "build_exe.ps1"
WORKER_ENTRY = SRC_DIR / "arcgis_automation" / "legacy_bridge_worker.py"
PACKAGE = "arcgis_automation"


def _module_to_path(module_name: str) -> Path | None:
    """`arcgis_automation.adapters.x` → src/arcgis_automation/adapters/x.py。"""
    candidate = SRC_DIR.joinpath(*module_name.split("."))
    if candidate.with_suffix(".py").is_file():
        return candidate.with_suffix(".py")
    package_init = candidate / "__init__.py"
    if package_init.is_file():
        return package_init
    return None


def _imported_package_modules(source_file: Path) -> set[str]:
    """以 AST 抽出該檔 import 的本套件模組（含相對匯入的展開）。"""
    tree = ast.parse(source_file.read_text(encoding="utf-8"))
    relative_parts = source_file.relative_to(SRC_DIR).with_suffix("").parts
    if relative_parts and relative_parts[-1] == "__init__":
        relative_parts = relative_parts[:-1]

    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(
                alias.name for alias in node.names if alias.name.startswith(PACKAGE + ".")
            )
        elif isinstance(node, ast.ImportFrom):
            if node.level:  # 相對匯入：往上找套件前綴
                prefix = relative_parts[: len(relative_parts) - (node.level - 1)]
                base = ".".join(prefix + ([node.module] if node.module else []))
                targets = [base] if base else []
                targets += [f"{base}.{a.name}" for a in node.names] if base else []
                found.update(t for t in targets if t.startswith(PACKAGE))
            elif node.module and node.module.startswith(PACKAGE + "."):
                found.add(node.module)
                found.update(f"{node.module}.{a.name}" for a in node.names)
    return {m for m in found if m.startswith(PACKAGE)}


def worker_closure() -> set[Path]:
    """worker 入口的 `arcgis_automation.*` import 閉包（所有 .py 檔）。"""
    seen: set[Path] = set()
    queue = [WORKER_ENTRY]
    while queue:
        current = queue.pop()
        if current in seen:
            continue
        seen.add(current)
        for module_name in _imported_package_modules(current):
            resolved = _module_to_path(module_name)
            if resolved is not None and resolved not in seen:
                queue.append(resolved)
    return seen


def _add_data_sources() -> set[str]:
    """build_exe.ps1 裡所有 --add-data 的來源路徑（正斜線規一化）。

    條目形如 `"src/arcgis_automation/x.py;arcgis_automation"`，來源與目標以
    分號分隔，所以擷取到分號或引號為止。
    """
    text = BUILD_SCRIPT.read_text(encoding="utf-8", errors="replace")
    raw = re.findall(r'"((?:src|\.)[\\/][^";]+)[;"]', text)
    return {entry.replace("\\", "/") for entry in raw}


def test_worker_entry_is_packaged():
    """worker 入口本身必須在清單裡，否則 Py2.7 行程連脚本都找不到。"""
    listed = _add_data_sources()
    expected = "src/arcgis_automation/legacy_bridge_worker.py"
    assert expected in listed, f"{expected} 不在 build_exe.ps1 的 --add-data 清單中"


def test_every_worker_module_is_packaged():
    """閉包內每個模組檔都必須被 --add-data 帶進 exe（漏一個 → 真機 ImportError）。"""
    if not BUILD_SCRIPT.is_file():
        pytest.fail(f"找不到打包腳本 {BUILD_SCRIPT}")
    listed = _add_data_sources()
    closure = worker_closure()
    assert closure, "worker import 閉包是空的——測試本身壞了，請檢查 AST 走訪"

    missing = sorted(
        path.relative_to(REPO_ROOT).as_posix()
        for path in closure
        if path.relative_to(REPO_ROOT).as_posix() not in listed
    )
    assert not missing, (
        f"build_exe.ps1 的 --add-data 漏了 {len(missing)} 個 worker 端模組，"
        f"Py2.7 worker 會在真機 ImportError：{missing}。"
        f"請把這些檔案照現有格式加進 $allArcGisData"
        f"（目標目錄分別是 arcgis_automation 或 arcgis_automation/adapters）。"
    )


def test_closure_has_no_undeclared_external_dependency():
    """worker 端不得依賴第三方套件——ArcGIS 自帶 Py2.7 環境沒有它們。

    用封鎖清單而非列舉標準庫：Py3.9 沒有 `sys.stdlib_module_names`，正面列舉
    標準庫會隨版本漂移而產生假警報。這裡只擋已知會在專案中出現的第三方名稱；
    真正完整的依賴審計屬於人工 review（每新增一個 import 都該被注意到）。
    """
    externals: set[str] = set()
    for path in worker_closure():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                externals.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and not node.level and node.module:
                externals.add(node.module.split(".")[0])

    known_third_party = {"requests", "numpy", "pandas", "lxml", "openpyxl", "PIL", "psutil"}
    unexpected = sorted(externals & known_third_party)
    assert not unexpected, (
        f"worker 閉包 import 了第三方模組 {unexpected}；這些在 ArcGIS 自帶 "
        f"Py2.7 環境不存在，打包與部署假設需要重寫。"
    )


# 可見模式的 driver 不經 import：QGIS 以 `--code <路徑>` 載入 driver，
# driver 再用 exec 載入 actions。PyInstaller 的模組圖只看得到 import，
# 所以這兩個檔案**必須**靠 --add-data 解壓到 _MEIPASS，否則 EXE 的可見模式
# 一啟動就找不到檔案——而原始碼執行時完全正常，dist_exe_smoke 只驗 CLI 也
# 抓不到，只有「使用者真的按了可見模式」才會炸。
VISIBLE_MODE_DATA_FILES = (
    "src/arcgis_automation/visible_qgis_driver.py",
    "src/arcgis_automation/visible_qgis_driver_actions.py",
)


def test_visible_mode_driver_files_are_packaged():
    """按路徑載入的 driver／actions 必須在 --add-data 清單裡。"""
    listed = _add_data_sources()
    missing = [p for p in VISIBLE_MODE_DATA_FILES if p not in listed]
    assert not missing, (
        f"build_exe.ps1 的 --add-data 漏了可見模式檔案 {missing}；"
        f"EXE 按「顯示引擎視窗」時 QGIS 會找不到 --code 的腳本。"
    )
