"""儲存媒體特定 output promotion 的第一版：一般檔案。"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


class OutputCommitError(RuntimeError):
    pass


@dataclass(frozen=True)
class CommitResult:
    status: str
    output_path: str
    temporary_path: str


class FileCommitStrategy:
    """同一 volume 內以 os.replace promotion；不允許覆寫既有 persistent output。"""

    def promote(self, temporary_path: Path | str, output_path: Path | str) -> CommitResult:
        temporary, output = Path(temporary_path), Path(output_path)
        if not temporary.is_file():
            raise OutputCommitError("temporary output is missing")
        if output.exists():
            raise OutputCommitError("persistent output already exists")
        if temporary.drive.lower() != output.drive.lower():
            raise OutputCommitError("cross-volume promotion is not atomic")
        output.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.replace(temporary, output)
        except OSError as exc:
            raise OutputCommitError("output promotion failed") from exc
        return CommitResult("promoted", str(output), str(temporary))
