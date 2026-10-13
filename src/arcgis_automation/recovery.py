"""取消與失敗後的 temporary output recovery。"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


class RecoveryError(ValueError):
    pass


@dataclass(frozen=True)
class RecoveryResult:
    status: str
    removed: tuple[str, ...]
    retained: tuple[str, ...]


class TemporaryOutputRecovery:
    def __init__(self, temporary_root: Path | str) -> None:
        self._root = Path(temporary_root).resolve()

    def cleanup(self, candidates: list[Path | str]) -> RecoveryResult:
        removed, retained = [], []
        for candidate in candidates:
            path = Path(candidate).resolve()
            if path == self._root or self._root not in path.parents:
                raise RecoveryError("temporary output escapes recovery root")
            if path.is_dir():
                raise RecoveryError("directory cleanup requires a storage-specific strategy")
            if path.exists():
                path.unlink()
                removed.append(str(path))
            else:
                retained.append(str(path))
        return RecoveryResult("cleaned", tuple(removed), tuple(retained))
