"""將 worker terminal result 轉成 output promotion 或 temporary recovery。"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from arcgis_automation.output_commit import FileCommitStrategy
from arcgis_automation.recovery import TemporaryOutputRecovery


@dataclass(frozen=True)
class FinalizationResult:
    status: str
    output_path: str | None = None
    cleaned_count: int = 0


class ResultFinalizer:
    def __init__(self, temporary_root: Path | str, commit_strategy: FileCommitStrategy | None = None) -> None:
        self._recovery = TemporaryOutputRecovery(temporary_root)
        self._commit = commit_strategy or FileCommitStrategy()

    def finalize_success(self, temporary_path: Path | str, output_path: Path | str) -> FinalizationResult:
        commit = self._commit.promote(temporary_path, output_path)
        return FinalizationResult("promoted", commit.output_path)

    def finalize_unsuccessful(self, temporary_candidates: list[Path | str]) -> FinalizationResult:
        recovery = self._recovery.cleanup(temporary_candidates)
        return FinalizationResult("cleaned", cleaned_count=len(recovery.removed))
