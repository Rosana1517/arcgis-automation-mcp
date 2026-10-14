"""地基規則：單一檔案不超過 300 行（ARCH.md 第 11 節）。

機械化釘住，不能只靠人記得檢查——掃描範圍刻意含整個專案根目錄下所有 .py，
不是只掃 src/，避免像 vibe-coding-blocks 文件裡提到的「漏掃根目錄」那種事故。
"""
from __future__ import annotations

from pathlib import Path

MAX_LINES = 300
PROJECT_ROOT = Path(__file__).resolve().parent.parent

# 具名排除集合（D-016）：非產品碼，不受 300 行上限約束——虛擬環境、
# 位元組碼快取、gitignore 的暫存腳本。未列進本集合的 .py 一律掃描：
# 收窄掃描範圍等於對未列目錄變相豁免（違反 D-010/D-014 的不豁免原則）。
EXCLUDED_DIR_NAMES = ("venv", "__pycache__", ".tmp")


def _is_excluded(path: Path) -> bool:
    return any(
        part in EXCLUDED_DIR_NAMES or part.startswith(".venv") for part in path.parts
    )


def _all_python_files() -> list[Path]:
    return [p for p in PROJECT_ROOT.rglob("*.py") if not _is_excluded(p)]


def test_no_python_file_exceeds_300_lines():
    offenders = []
    for path in _all_python_files():
        line_count = len(path.read_text(encoding="utf-8").splitlines())
        if line_count > MAX_LINES:
            offenders.append(f"{path.relative_to(PROJECT_ROOT)}: {line_count} 行")

    assert not offenders, "以下檔案超過 300 行上限，請拆檔：\n" + "\n".join(offenders)
