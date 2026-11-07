# -*- coding: utf-8 -*-
"""把本機 git 的 pre-commit hook 指到被追蹤的 `.githooks/`（D-039）。

為什麼不用「複製到 .git/hooks/」：那會產生第二份未追蹤副本，改了模板忘記
同步就又回到「本機有、新 clone 沒有」的狀態。`core.hooksPath` 讓 git 直接
執行版本控管內的檔案——單一來源、零複本、改模板即改所有人的 gate。

用法（在 repo 根目錄，每個 clone 一次）：
    python scripts/install_hooks.py

邊界：寫的是本機 `.git/config`（不在版控、不進 PR）；CI 不跑 hook，
`.github/workflows/ci.yml` 直接呼叫 `scripts/precommit_gate.py`。
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

HOOKS_DIR = ".githooks"
HOOK_NAME = "pre-commit"


def repo_root() -> Path:
    """由本檔位置推 repo 根，不靠 cwd、不靠 git 指令。"""
    return Path(__file__).resolve().parent.parent


def template_path(root: Path) -> Path:
    return root / HOOKS_DIR / HOOK_NAME


def config_command() -> list[str]:
    """單一命令形狀；測試直接驗它，不在測試裡真的改使用者的 git config。"""
    return ["git", "config", "--local", "core.hooksPath", HOOKS_DIR]


def main() -> int:
    root = repo_root()
    template = template_path(root)
    if not template.is_file():
        sys.stderr.write("找不到 hook 模板：%s\n" % template)
        return 2
    result = subprocess.run(config_command(), cwd=str(root), check=False)
    if result.returncode != 0:
        sys.stderr.write("設定 core.hooksPath 失敗（git config 回 %d）\n"
                         % result.returncode)
        return result.returncode
    print("已設定 core.hooksPath=%s；pre-commit 會執行 %s/%s"
          % (HOOKS_DIR, HOOKS_DIR, HOOK_NAME))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
