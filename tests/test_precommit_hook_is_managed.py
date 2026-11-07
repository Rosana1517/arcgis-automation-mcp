"""D-039：pre-commit hook 必須是版本控管內、可執行、且只委派給單一 gate。

背景（2026-11-07）：D-038 修好「工具版本被 PATH 換掉」之後，仍留下一個
結構性缺口——`.git/hooks/pre-commit` 是**未追蹤**的本機檔，新 clone 沒有
gate；AGENTS.md 只能靠文字提醒「請自行安裝 hook」。本輪改為追蹤
`.githooks/pre-commit` ＋ `scripts/install_hooks.py` 設定 core.hooksPath。

**覆蓋邊界**：本檔只驗證「模板存在／被追蹤／有執行位元／內容只委派給
`scripts/precommit_gate.py`」，以及安裝器的命令形狀。它**不**證明每位開發者
真的跑過 install_hooks.py（那是本機 `.git/config`，不在版控）、**不**證明 CI
跑 hook（CI 直接呼叫 gate）、**不**重跑 ruff／mypy／pytest、不連網。
"""
from __future__ import annotations

import importlib.util
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
HOOK_REL = ".githooks/pre-commit"
HOOK_PATH = REPO / HOOK_REL
INSTALLER_PATH = REPO / "scripts" / "install_hooks.py"
GATE = "scripts/precommit_gate.py"


def _load_installer():
    """依路徑載入安裝器（scripts/ 不是 package，且不在 sys.path 上）。"""
    spec = importlib.util.spec_from_file_location("install_hooks_under_test",
                                                  INSTALLER_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _tracked_mode(rel: str) -> str:
    """用 index 的 mode 判斷「被追蹤」與「可執行」，不看工作樹 filemode。"""
    out = subprocess.run(["git", "ls-files", "-s", "--", rel], cwd=str(REPO),
                         capture_output=True, text=True, check=True).stdout.strip()
    assert out, "%s 未被 git 追蹤（新 clone 會沒有 gate）" % rel
    return out.split()[0]


def _code_lines(text: str) -> str:
    """只留可執行行；註解／shebang 提到工具名稱不算第二份 gate。"""
    return "\n".join(line.strip() for line in text.splitlines()
                     if line.strip() and not line.lstrip().startswith("#"))


def hook_is_single_gate(text: str) -> bool:
    """模板只能 exec 單一 gate；自己跑 pytest／ruff／mypy 就是清單分歧。"""
    code = _code_lines(text)
    if GATE not in code:
        return False
    return not any(tool in code for tool in ("pytest", "ruff", "mypy"))


def test_hook_template_is_tracked_and_executable() -> None:
    assert HOOK_PATH.is_file(), "缺 .githooks/pre-commit"
    assert _tracked_mode(HOOK_REL) == "100755", "hook 必須被追蹤且有執行位元"


def test_hook_delegates_to_the_single_gate() -> None:
    text = HOOK_PATH.read_text(encoding="utf-8")
    assert hook_is_single_gate(text), "hook 不得自己維護第二份工具／排除清單"


def test_installer_points_hooksPath_at_the_tracked_template() -> None:
    installer = _load_installer()
    assert installer.HOOKS_DIR == ".githooks"
    assert installer.template_path(REPO) == HOOK_PATH
    assert installer.config_command() == ["git", "config", "--local",
                                          "core.hooksPath", ".githooks"]
    assert installer.repo_root() == REPO


def test_detector_bites_on_a_second_gate_or_missing_delegation() -> None:
    """負向自證：偵測器不是恆綠。"""
    assert not hook_is_single_gate("#!/bin/sh\nexec pytest -q\n")
    assert not hook_is_single_gate("#!/bin/sh\nexec ruff check src\n")
    assert not hook_is_single_gate("#!/bin/sh\nexec python scripts/precommit_gate.py\n"
                                   "pytest -q -m 'not gp'\n")
    assert not hook_is_single_gate("#!/bin/sh\nexit 0\n")
