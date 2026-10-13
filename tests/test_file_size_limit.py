"""地基規則：單一檔案不超過 300 行（ARCH.md 第 11 節）。

機械化釘住，不能只靠人記得檢查——掃描範圍刻意含整個專案根目錄下所有 .py，
不是只掃 src/，避免像 vibe-coding-blocks 文件裡提到的「漏掃根目錄」那種事故。
"""
from __future__ import annotations

from pathlib import Path

MAX_LINES = 300
PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _all_python_files() -> list[Path]:
    return [
        p
        for p in PROJECT_ROOT.rglob("*.py")
        if not any(
            part == "venv" or part.startswith(".venv") or part == "__pycache__"
            for part in p.parts
        )
    ]


def test_no_python_file_exceeds_300_lines():
    offenders = []
    for path in _all_python_files():
        line_count = len(path.read_text(encoding="utf-8").splitlines())
        if line_count > MAX_LINES:
            offenders.append(f"{path.relative_to(PROJECT_ROOT)}: {line_count} 行")

    assert not offenders, "以下檔案超過 300 行上限，請拆檔：\n" + "\n".join(offenders)
