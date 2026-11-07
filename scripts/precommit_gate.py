#!/usr/bin/env python3
"""pre-commit 閘門：ruff → mypy → pytest（排除真機與已登記 flaky）。

P0-5。原本的 hook 直接 `pytest -q` 跑全套件，於是每一次 commit 都必然紅：

- `dist_smoke`（`tests/test_dist_exe_smoke.py`）要求 dist/ EXE 比所有源碼新。
  改一行程式就轉紅，修法是重建 EXE（AGENTS.md R6），不該擋 commit。
- `realmachine`（`tests/test_realmachine_scripts_wired.py` 等）要可用的
  ArcMap／GP 引擎，這台機器上引擎是掛的。
- `tests/FLAKY_REGISTRY.txt` 登記的 flaky（R5）在全套件負載下偶發失敗。

本腳本把三類排除，並把「排除了什麼」印出來——不靜默少跑。真機與 EXE 護欄
改由 `verify_status.py` 與建置流程負責。

D-038（2026-11-07）：三個工具改由 `sys.executable -m <module>` 呼叫。
原本用裸命令名，子行程會重新查一次 PATH；本機 PATH 上 Py3.12 的
`pytest.EXE` 排在 Py3.9 user Scripts 前面，gate 明明跑在 Py3.9 卻叫到
Py3.12 的 pytest 9.0.3 → 該環境無 psutil → `reset_gp_engine.py` 在收集期
`sys.exit(2)` → pytest INTERNALERROR。綁定 `sys.executable` 後，工具版本
就是跑 gate 的那個直譯器，PATH 順序再也換不掉驗證基準；`verify_status.py`
早已是這個做法（`[PYTEST_BIN, "-m", "pytest", ...]`），本檔是在對齊它。

用法：`python scripts/precommit_gate.py`
"""
from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FLAKY_REGISTRY = ROOT / "tests" / "FLAKY_REGISTRY.txt"
TOOL_MODULES = ("ruff", "mypy", "pytest")

# 排除清單是**單一真相來源**：`verify_status_report.EXCLUDED_MARKERS`。
# 本檔與 verify_status.py 都要用同一份清單——「兩套人工維持、但宣稱一致」的
# 清單就是下一個會悄悄分歧的地方（FINDING-004 的連帶修正）。
# `python scripts/precommit_gate.py` 時 sys.path[0] 是 scripts/ 而非 repo 根，
# 所以要自己把根目錄放進去才 import 得到。
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from verify_status_report import EXCLUDED_MARKERS  # noqa: E402


def load_flaky() -> list[str]:
    """讀 FLAKY_REGISTRY.txt（與 verify_status.py 同一格式與同一份檔）。"""
    if not FLAKY_REGISTRY.is_file():
        return []
    tokens = []
    for line in FLAKY_REGISTRY.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            tokens.append(line)
    return tokens


def tool_argv(module: str, *args: str) -> list[str]:
    """把工具綁到跑 gate 的同一個直譯器，不讓 PATH 決定版本（D-038）。

    `ruff` 雖然是獨立二進位，但它的 wheel 自帶 `ruff/__main__.py`，
    `python -m ruff` 在 Windows／Linux 都可用；三個工具因此能統一處理。
    """
    return [sys.executable, "-m", module, *args]


def preflight() -> int:
    """fail-closed：直譯器缺工具時明確報錯，不要讓 INTERNALERROR 冒充測試失敗。"""
    missing = [name for name in TOOL_MODULES if importlib.util.find_spec(name) is None]
    if missing:
        sys.stderr.write(
            "pre-commit gate：目前直譯器 %s 缺少模組 %s。\n"
            "工具現在綁定 sys.executable -m；請用裝有 ci lock 的 Python 3.9 "
            "執行 gate（本機：PATH=\"/c/Program Files/Python39:$PATH\"）。\n"
            % (sys.executable, ", ".join(missing))
        )
        return 2
    return 0


def pytest_argv() -> list[str]:
    """回傳 pytest 的參數（不含程式名；由 tool_argv("pytest", ...) 組裝）。"""
    argv = ["-q", "-p", "no:cacheprovider",
            "-m", " and ".join("not " + m for m in EXCLUDED_MARKERS)]
    flaky = load_flaky()
    if flaky:
        # FLAKY_REGISTRY 的標記是「節點 id 子串」，用 -k 表達式排除。
        argv += ["-k", " and ".join("not " + token for token in flaky)]
    return argv


def run(argv: list[str], label: str) -> int:
    print("== %s ==" % label, flush=True)
    result = subprocess.run(argv, cwd=str(ROOT), check=False)
    if result.returncode != 0:
        print("%s FAILED (exit %d)" % (label, result.returncode), flush=True)
        return result.returncode
    return 0


def main() -> int:
    rc = preflight()
    if rc:
        return rc
    print("工具直譯器：%s" % sys.executable, flush=True)
    print("排除 marker：%s" % ", ".join(EXCLUDED_MARKERS), flush=True)
    flaky = load_flaky()
    print("排除 flaky：%s" % (", ".join(flaky) if flaky else "（無）"), flush=True)

    rc = 0
    rc |= run(tool_argv("ruff", "check", "src", "tests"), "ruff (lint)")
    rc |= run(tool_argv("mypy"), "mypy (型別檢查)")
    rc |= run(tool_argv("pytest", *pytest_argv()), "pytest (測試)")
    if rc == 0:
        print("== pre-commit gate: ALL GREEN ==", flush=True)
    return rc


if __name__ == "__main__":
    sys.exit(main())
