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

用法：`python scripts/precommit_gate.py`
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FLAKY_REGISTRY = ROOT / "tests" / "FLAKY_REGISTRY.txt"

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


def pytest_argv() -> list[str]:
    argv = ["pytest", "-q", "-p", "no:cacheprovider",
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
    print("排除 marker：%s" % ", ".join(EXCLUDED_MARKERS), flush=True)
    flaky = load_flaky()
    print("排除 flaky：%s" % (", ".join(flaky) if flaky else "（無）"), flush=True)

    rc = 0
    rc |= run(["ruff", "check", "src", "tests"], "ruff (lint)")
    rc |= run(["mypy"], "mypy (型別檢查)")
    rc |= run(pytest_argv(), "pytest (測試)")
    if rc == 0:
        print("== pre-commit gate: ALL GREEN ==", flush=True)
    return rc


if __name__ == "__main__":
    sys.exit(main())
