# -*- coding: utf-8 -*-
"""B2：dist/ EXE 冒煙測試——遺失即失敗、落後原始碼即失敗、能啟動。

2026-10-21（商業化 B2）。EXE 是交付載體卻長期沒人驗證：`dist/` 兩顆產出停在
2026-10-06，而 `src/`＋`arcmap_mcp_server/` 有 59 個 `.py` 比它新，全專案零測試
啟動過它們。這支測試把三件事變成機械約束：

  1. **兩顆 EXE 必須存在**——遺失記 FAIL（不是 skip）：EXE 是必備交付物，
     訊息裡直接告訴你跑 `build_exe.ps1` 重建。
  2. **兩顆 EXE 必須比所有會進 bundle 的原始碼新**——漏重建即 FAIL，並列出
     擋到的檔案。「會進 bundle 的原始碼」不用手工列清單（手工清單正是
     2026-08-29 與 2026-10-21 兩次打包事故的根因），而是以 AST 從兩個入口
     `real_flow_gui.py`／`real_flow_cli.py` 走 import 閉包現算，涵蓋頂層
     `gui_*.py`／`real_flow_*.py` 與 `src/`、`arcmap_mcp_server/` 全庫。
  3. **CLI EXE 必須真的能啟動**（`--help` → exit 0）。

**這支測試的覆蓋邊界（如實記錄，2026-10-21 QA 獨立覆核後修訂）**：
`--help` 只能證明 Py3 端的啟動 import 鏈完好（入口腳本＋PyInstaller 分析進
PYZ 的模組）。**Py2.7 worker 端的壞軌它抓不到**——那次 `workspace_paths.py`
漏列就是證據：Py3 端有（在 PYZ 裡），只有 ArcMap 的 Py2.7 子行程讀 _MEIPASS
實體檔時才炸。worker 端由另外兩道把關：`tests/test_build_exe_data_coverage.py`
（AST 閉包 vs `--add-data` 清單的靜態比對）與真機全鏈驗收。

**按路徑載入的檔案另有第四道**（2026-11-01 補）：QGIS 可見模式的
`visible_qgis_driver.py`／`visible_qgis_driver_actions.py` 不經 `import`，
PyInstaller 的靜態分析看不到，只能靠 `--add-data` 進 CArchive。
`test_build_exe_data_coverage` 驗的是「建置腳本有列」，驗不到「產出的 EXE
裡真的有」——中間還隔著 PyInstaller 有沒有吃到、EXE 是不是在檔案存在前就
建好的。所以這裡直接開成品 EXE 的 CArchive 清單比對（見
`test_path_loaded_files_are_inside_the_artifact`）。

**已知取捨**：`dist/` 與 `*.exe` 都在 `.gitignore`，所以乾淨 clone 上這支測試
會恒定 2 failed／其餘 skip，直到有人跑過 `build_exe.ps1`。這是刻意的：
EXE 是交付物，「沒建過就該紅」正是 release gate 的意義；要在無 EXE 的環境
跳過，請用 `-k "not dist_exe_smoke"` 或 `--deselect`。

不在這裡跑完整流程（需要 LLM 金鑰＋真機 ArcMap，屬真機驗收，見 deliverables/
的驗收記錄）；也不斷言中文輸出（console codepage 亂碼是已知限制）。
"""
from __future__ import annotations

import ast
import os
import subprocess
from pathlib import Path

import pytest

# P0-5：EXE 新舊度護欄不進 pre-commit——改任何源碼都必然轉紅（AGENTS.md R6），
# 修法是重建 EXE，不是擋 commit。改由建置流程與 verify_status.py 負責。
pytestmark = pytest.mark.dist_smoke

REPO_ROOT = Path(__file__).resolve().parent.parent
DIST_DIR = REPO_ROOT / "dist"

CLI_EXE_NAME = "arcgis_automation_smoke_test_cli.exe"
GUI_EXE_NAME = "arcgis_automation_smoke_test_gui.exe"
EXE_NAMES = (CLI_EXE_NAME, GUI_EXE_NAME)

ENTRY_POINTS = ("real_flow_gui.py", "real_flow_cli.py")
# 套件名 → 其在 repo 內的根目錄（arcgis_automation 在 src/ 下，arcmap_mcp_server 在根）
PACKAGE_ROOTS = {"arcgis_automation": "src/arcgis_automation", "arcmap_mcp_server": "arcmap_mcp_server"}
MIN_EXE_BYTES = 1_000_000  # 兩顆都 30MB 上下；低於 1MB 視為截斷/損毀
LAUNCH_TIMEOUT_SEC = 180


# ── 會進 bundle 的原始碼：AST 走入口閉包，不手工列清單 ───────────────────────

def _module_to_path(module_name: str) -> Path | None:
    """模組名 → 專案內的 .py 檔；非本專案模組回傳 None。"""
    parts = module_name.split(".")
    if parts[0] in PACKAGE_ROOTS:
        candidate = REPO_ROOT.joinpath(PACKAGE_ROOTS[parts[0]], *parts[1:])
    elif len(parts) == 1:
        candidate = REPO_ROOT / parts[0]  # 頂層模組（gui_theme、real_flow_core…）
    else:
        return None
    if candidate.with_suffix(".py").is_file():
        return candidate.with_suffix(".py")
    package_init = candidate / "__init__.py"
    if package_init.is_file():
        return package_init
    return None


def _imported_modules(source_file: Path) -> set[str]:
    """以 AST 抽出該檔 import 的本專案模組（含相對匯入展開）。"""
    tree = ast.parse(source_file.read_text(encoding="utf-8"))
    own_parts = source_file.relative_to(REPO_ROOT).with_suffix("").parts
    if own_parts and own_parts[-1] == "__init__":
        own_parts = own_parts[:-1]

    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:  # 相對匯入
                prefix = own_parts[: len(own_parts) - (node.level - 1)]
                base = ".".join(prefix + ([node.module] if node.module else []))
                targets = [base] + [f"{base}.{a.name}" for a in node.names] if base else []
                found.update(targets)
            elif node.module:
                found.add(node.module)
                found.update(f"{node.module}.{a.name}" for a in node.names)
    return found


def _bundled_sources() -> set[Path]:
    """兩個入口的 import 閉包（只算本專案模組），外加打包腳本本身。"""
    sources = {REPO_ROOT / "build_exe.ps1"}
    seen: set[Path] = set()
    queue = [REPO_ROOT / name for name in ENTRY_POINTS]
    while queue:
        current = queue.pop()
        if current in seen or not current.is_file():
            continue
        seen.add(current)
        sources.add(current)
        for module_name in _imported_modules(current):
            resolved = _module_to_path(module_name)
            if resolved is not None and resolved not in seen:
                queue.append(resolved)
    return sources


def _newest_source() -> Path:
    return max(_bundled_sources(), key=lambda p: p.stat().st_mtime)


# ── 測試 ────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("exe_name", EXE_NAMES)
def test_exe_exists(exe_name: str):
    """兩顆 EXE 必須存在。遺失不是「跳過」，是 FAIL——EXE 是交付物。"""
    exe = DIST_DIR / exe_name
    assert exe.is_file(), (
        f"找不到 {exe}。EXE 是必備交付載體，請以 Py3.9（唯一裝有 PyInstaller "
        f"的環境）執行：powershell -ExecutionPolicy Bypass -File build_exe.ps1"
    )


@pytest.mark.parametrize("exe_name", EXE_NAMES)
def test_exe_is_newer_than_all_sources(exe_name: str):
    """EXE 不得落後於任何會進 bundle 的原始碼——漏重建就在這裡紅。"""
    exe = DIST_DIR / exe_name
    if not exe.is_file():
        pytest.skip(f"{exe_name} 不存在（由 test_exe_exists 負責失敗）")
    exe_mtime = exe.stat().st_mtime
    stale = sorted(
        (p for p in _bundled_sources() if p.stat().st_mtime > exe_mtime),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    assert not stale, (
        f"{exe_name}（{exe_mtime:.0f}）落後於 {len(stale)} 個會進 bundle 的來源檔，"
        f"最新的是 {stale[0].relative_to(REPO_ROOT).as_posix()}。請重建 EXE："
        f"powershell -ExecutionPolicy Bypass -File build_exe.ps1；"
        f"擋到清單（前 10）：{[p.relative_to(REPO_ROOT).as_posix() for p in stale[:10]]}"
    )


@pytest.mark.parametrize("exe_name", EXE_NAMES)
def test_exe_is_intact_pe_binary(exe_name: str):
    """基本完整性：MZ 頭＋合理體積，擋下傳輸截斷／空殼。"""
    exe = DIST_DIR / exe_name
    if not exe.is_file():
        pytest.skip(f"{exe_name} 不存在（由 test_exe_exists 負責失敗）")
    size = exe.stat().st_size
    with exe.open("rb") as fh:
        magic = fh.read(2)
    assert magic == b"MZ", f"{exe_name} 不是 Windows PE 執行檔（頭兩位元組 {magic!r}）"
    assert size >= MIN_EXE_BYTES, f"{exe_name} 只有 {size} 位元組，疑似截斷"


def test_cli_exe_launches_successfully():
    """CLI EXE 用 --help 真啟一次：Py3 端 import 鏈壞掉就在這裡紅。

    注意覆蓋邊界：這只驗到 PyInstaller 分析進 PYZ 的模組；Py2.7 worker 端
    的 _MEIPASS 實體檔壞軌抓不到（見模組 docstring 與
    tests/test_build_exe_data_coverage.py）。
    """
    exe = DIST_DIR / CLI_EXE_NAME
    if not exe.is_file():
        pytest.skip(f"{CLI_EXE_NAME} 不存在（由 test_exe_exists 負責失敗）")
    proc = subprocess.run(
        [str(exe), "--help"],
        capture_output=True,
        timeout=LAUNCH_TIMEOUT_SEC,
        cwd=str(DIST_DIR),
    )
    assert proc.returncode == 0, (
        f"{CLI_EXE_NAME} --help 結束碼 {proc.returncode}（預期 0）。\n"
        f"stdout: {proc.stdout.decode('utf-8', 'replace')[:2000]}\n"
        f"stderr: {proc.stderr.decode('utf-8', 'replace')[:2000]}"
    )
    # 只斷言 ASCII 部分：中文說明受 console codepage 影響會亂碼（已知限制）
    assert b"usage:" in proc.stdout.lower(), (
        f"{CLI_EXE_NAME} --help 輸出找不到 usage 標頭，可能不是預期的 argparse 介面："
        f"{proc.stdout.decode('utf-8', 'replace')[:500]}"
    )


def _path_loaded_files() -> list[str]:
    """不經 import、只能靠 `--add-data` 進 bundle 的檔案（取基底名）。

    唯一真相是 `visible_qgis.DRIVER_PATH`／`DRIVER_ACTIONS_PATH`——QGIS 用
    `--code <路徑>` 載入前者，前者再 `exec` 載入後者，兩者都不在 import 圖裡。
    從常數推導而不是在這裡另列清單，才不會出現「改了常數、這裡忘了跟」。
    """
    from arcgis_automation import visible_qgis

    return [
        os.path.basename(visible_qgis.DRIVER_PATH),
        os.path.basename(visible_qgis.DRIVER_ACTIONS_PATH),
    ]


@pytest.mark.parametrize("exe_name", EXE_NAMES)
def test_path_loaded_files_are_inside_the_artifact(exe_name: str):
    """成品 EXE 的 CArchive 裡必須真的有按路徑載入的檔案。

    `test_build_exe_data_coverage` 驗的是「`build_exe.ps1` 有列 `--add-data`」，
    驗不到「EXE 裡真的有」：中間還隔著 PyInstaller 有沒有吃到、以及 EXE 是不是
    在這些檔案存在之前就建好的。缺了它們，GUI 能開、CLI `--help` 也能過，
    只有使用者按下「可見模式」時才炸——正是 2026-08-29／10-21 兩次打包事故
    的形狀。
    """
    exe = DIST_DIR / exe_name
    if not exe.is_file():
        pytest.skip(f"{exe_name} 不存在（由 test_exe_exists 負責失敗）")
    try:
        from PyInstaller.archive.readers import CArchiveReader
    except ImportError:  # pragma: no cover - 只有 Py3.9 裝了 PyInstaller
        pytest.skip("本環境沒有 PyInstaller，無法讀取 CArchive（請用 Py3.9 跑）")

    packed = {os.path.basename(name.replace("\\", "/")) for name in CArchiveReader(str(exe)).toc}
    missing = [name for name in _path_loaded_files() if name not in packed]
    assert not missing, (
        f"{exe_name} 的 CArchive 缺少按路徑載入的檔案：{missing}。"
        f"這些檔案不經 import，PyInstaller 靜態分析看不到，必須在 build_exe.ps1 "
        f"以 --add-data 打包；請重建 EXE（powershell -ExecutionPolicy Bypass "
        f"-File build_exe.ps1）。"
    )


def test_bundled_source_walk_covers_entry_points():
    """自我檢查：閉包走訪必須含兩個入口與其實作主體，否則新舊度比對失去意義。

    2026-10-21 QA 獨立覆核抓到：早期版本手工列的 SOURCE_GLOBS 漏掉根目錄
    23 個頂層 .py（gui_* 與 real_flow_support.py 等），那些確實經
    real_flow_gui_main.py／real_flow_core.py 進 bundle。改為 AST 走訪後，
    這支測試釘住「走訪結果真的涵蓋它們」，防止未來又退化成手工清單。
    """
    bundled = {p.relative_to(REPO_ROOT).as_posix() for p in _bundled_sources()}
    for entry in ENTRY_POINTS:
        assert entry in bundled, f"閉包走訪漏掉入口 {entry}"
    for expected in (
        "real_flow_gui_main.py",
        "real_flow_core.py",
        "real_flow_support.py",
        "gui_theme.py",
        "gui_handlers.py",
        "build_exe.ps1",
    ):
        assert expected in bundled, (
            f"閉包走訪漏掉 {expected}；它確實會進 frozen bundle，"
            f"新舊度比對因此有盲區。請檢查 _module_to_path／_imported_modules。"
        )
    assert any(p.startswith("src/arcgis_automation/") for p in bundled), (
        "閉包走訪沒涵蓋 src/ 套件"
    )
