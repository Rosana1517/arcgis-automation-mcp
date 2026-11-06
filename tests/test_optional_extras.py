# -*- coding: utf-8 -*-
"""選用依賴的三方一致性（P2 FINDING-001）。

`pyproject.toml` 的 `[project.optional-dependencies]`、產品碼的實際 import、與
`快速開始.md` 的說明三者必須一致。修正前的狀態是三者全空：客戶在乾淨環境下
匯出 Excel 或起 MCP server 只會拿到裸 `ModuleNotFoundError`，文件也查不到
該補什麼、更分不清是「沒裝」還是「壞了」。

刻意「掃原始碼」而不是「真的 import 看看」：`mcp`／`pywebview` 在 CI 上不一定
裝得起來，但「有沒有宣告」是純文字事實，不需要執行。

刻意不引入 TOML 解析器：Py3.9 沒有 `tomllib`，加 `tomli` 等於讓這個測試自己
多一個未宣告依賴（正是它要防的那種事）。改為只解析本檔需要的形狀，並用
`test_parser_actually_found_the_known_extras` 擋住「解析器靜默失敗 → 測試恆綠」。
"""
from __future__ import annotations

import re
import sys
import sysconfig
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
PRODUCT_ROOTS = (REPO / "src", REPO / "arcmap_mcp_server", REPO / "gui-redesign")

# 根目錄單層 .py 同樣是交付／維運腳本（workflow_server.py、reset_gp_engine.py …），
# 卻曾經完全不在掃描範圍內：2026-11-06 前 `flask`／`psutil` 已 import 卻未宣告，
# 測試還是全綠，就是這個盲區造成的。刻意用 glob("*.py") 而非 rglob("*.py")：
# tests/、.tmp/、.venv*/、dist/ 裡的開發期 import 不該被算成產品依賴。
ROOT_SCRIPTS = tuple(sorted(REPO.glob("*.py")))

# 引擎安裝提供、不經 pip 的模組。裝進 site-packages 會蓋掉引擎自己的版本。
# `qgis`（PyQGIS）與 `arcpy` 同類：它只存在於 QGIS 自帶的 Python 環境，
# PyPI 上的 `qgis` 不是 PyQGIS，寫成依賴反而會蓋掉正確版本——所以它既不該
# 進 core 也不該進 extra，只能靠 QGIS 安裝提供。
ENGINE_PROVIDED = {"arcpy", "arcgisscripting", "qgis"}

# 「import 名稱」與「套件名稱」不同的情況（套件名才是 pyproject 要寫的那個）。
# 新增選用依賴時若撞到同樣狀況，補在這裡——漏補會被
# test_every_third_party_import_is_declared 抓到。
MODULE_ALIASES = {"webview": "pywebview"}

_ARRAY_LINE = re.compile(r"^\s*([A-Za-z0-9_.-]+)\s*=\s*\[(.*?)\]\s*(?:#.*)?$")


# ── pyproject.toml（最小解析）──────────────────────────────────────────
def _read_arrays(path: Path) -> dict[str, dict[str, list[str]]]:
    """解析 `[section]` 下的單行 `key = ["a", "b"]`；其他形狀忽略。"""
    tables: dict[str, dict[str, list[str]]] = {}
    section = ""
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line.strip("[]").strip()
            tables.setdefault(section, {})
            continue
        match = _ARRAY_LINE.match(line)
        if match and section:
            tables[section][match.group(1)] = re.findall(r'"([^"]*)"', match.group(2))
    return tables


def _pyproject() -> tuple[list[str], dict[str, list[str]]]:
    tables = _read_arrays(REPO / "pyproject.toml")
    core = tables.get("project", {}).get("dependencies", [])
    extras = tables.get("project.optional-dependencies", {})
    assert extras, "pyproject.toml 缺 [project.optional-dependencies]（FINDING-001）"
    return core, extras


def _pkg_name(requirement: str) -> str:
    """`openpyxl>=3; python_version<'3'` → `openpyxl`。"""
    return re.split(r"[<>=!~;\[ ]", requirement.strip())[0].lower()


def _declared() -> dict[str, str]:
    """模組名 → 宣告它的地方（`core` 或 extra 名）。"""
    core, extras = _pyproject()
    declared = {_pkg_name(r): "core" for r in core}
    for extra, requirements in extras.items():
        for requirement in requirements:
            declared[_pkg_name(requirement)] = extra
    return declared


# ── 產品碼的 import 掃描 ───────────────────────────────────────────────
def _product_sources() -> list[Path]:
    """產品碼 .py；根目錄只取單層，三個產品根目錄遞迴但跳過 tests/。"""
    sources: list[Path] = list(ROOT_SCRIPTS)
    for root in PRODUCT_ROOTS:
        for path in root.rglob("*.py"):
            if "__pycache__" in path.parts or "tests" in path.parts:
                continue
            sources.append(path)
    return sources


def _imported_names() -> dict[str, list[str]]:
    pattern = re.compile(r"^\s*(?:from|import)\s+([A-Za-z_]\w*)", re.M)
    imported: dict[str, list[str]] = {}
    for path in _product_sources():
        text = path.read_text(encoding="utf-8", errors="replace")
        for name in pattern.findall(text):
            imported.setdefault(name, []).append(str(path.relative_to(REPO)))
    return imported


def _stdlib_names() -> set[str]:
    """Py3.9 沒有 `sys.stdlib_module_names`，改由標準庫目錄推導。"""
    names = set(sys.builtin_module_names) | {"__future__"}
    stdlib = Path(sysconfig.get_paths()["stdlib"])
    if stdlib.is_dir():
        for entry in stdlib.iterdir():
            if entry.suffix == ".py":
                names.add(entry.stem)
            elif entry.is_dir() and (entry / "__init__.py").exists():
                names.add(entry.name)
    return names


def _first_party_names() -> set[str]:
    names = {root.name for root in PRODUCT_ROOTS}
    # 根目錄腳本彼此互相 import（real_flow_cli → real_flow_core 等），
    # 不登記會被誤判成「未宣告的第三方套件」。
    names.update(path.stem for path in ROOT_SCRIPTS)
    for root in PRODUCT_ROOTS:
        for path in root.rglob("*.py"):
            if "__pycache__" in path.parts:
                continue
            names.add(path.stem)
        for path in root.rglob("__init__.py"):
            names.add(path.parent.name)
    return names


def _third_party_imports() -> dict[str, list[str]]:
    skip = _stdlib_names() | _first_party_names() | ENGINE_PROVIDED
    return {name: where for name, where in _imported_names().items() if name not in skip}


# ── 測試 ───────────────────────────────────────────────────────────────
def test_parser_actually_found_the_known_extras():
    """解析器若靜默失敗，下面每條都會變成空集合的恆綠——先把這件事釘死。"""
    _core, extras = _pyproject()
    assert {"excel", "mcp", "console"} <= set(extras), \
        "已知的 extra 沒被解析出來，代表 pyproject 格式變了或解析器壞了：%r" % (extras,)


def test_every_third_party_import_is_declared():
    """產品碼 import 的每個第三方套件，都必須在 pyproject 宣告。"""
    declared = _declared()
    undeclared = {name: where for name, where in _third_party_imports().items()
                  if MODULE_ALIASES.get(name, name) not in declared}
    assert not undeclared, (
        "以下第三方 import 沒有在 pyproject.toml 宣告（新增功能時要補 extra）：\n"
        + "\n".join("%s ← %s" % (name, ", ".join(paths[:3]))
                    for name, paths in sorted(undeclared.items())))


def test_root_scripts_are_inside_the_import_scan():
    """護欄自身：根目錄腳本必須真的被掃，已知的根目錄 import 要被看見。

    少了這條，把 ROOT_SCRIPTS 拿掉會讓整組測試「掃不到 → 恆綠」，
    正是 FINDING-001 盲區當初長期沒被發現的原因。
    """
    sources = {path.name for path in _product_sources()}
    assert {"workflow_server.py", "workflow_server_run_api.py",
            "reset_gp_engine.py"} <= sources, "根目錄腳本不在掃描範圍內"
    seen = _third_party_imports()
    assert {"flask", "psutil"} <= set(seen), (
        "根目錄的 flask/psutil import 沒被抓到，掃描已失效：%r" % (sorted(seen),))


def test_optional_packages_are_not_core_dependencies():
    """選用套件不得進核心 dependencies——否則「核心零依賴」的宣稱就是假的。"""
    core, extras = _pyproject()
    optional = {_pkg_name(r) for reqs in extras.values() for r in reqs}
    leaked = sorted(optional & {_pkg_name(r) for r in core})
    assert not leaked, "以下套件同時是核心依賴與選用依賴，請擇一：%s" % leaked


def test_engine_provided_is_never_a_pip_dependency():
    """ArcPy／PyQGIS 由引擎安裝提供；寫進 pip 依賴會蓋掉引擎的 site-packages。"""
    declared = _declared()
    offenders = sorted(ENGINE_PROVIDED & set(declared))
    assert not offenders, "引擎提供的模組不得出現在 pip 依賴：%s" % offenders


@pytest.mark.parametrize("extra,package", [
    ("excel", "openpyxl"),
    ("mcp", "mcp"),
    ("console", "pywebview"),
])
def test_known_optional_packages_map_to_their_extra(extra, package):
    """宣告位置被改名／搬動時要紅——文件是照這個對應寫的。"""
    declared = _declared()
    assert declared.get(package) == extra, \
        "%s 應宣告在 extra %r，實得 %r" % (package, extra, declared.get(package))


def test_quickstart_documents_every_extra():
    """`快速開始.md` 必須列出每個 extra，否則使用者查不到「該補什麼」。"""
    _core, extras = _pyproject()
    text = (REPO / "快速開始.md").read_text(encoding="utf-8")
    missing = sorted(name for name in extras if ("`%s`" % name) not in text)
    assert not missing, "快速開始.md 未說明以下 extra：%s" % missing
