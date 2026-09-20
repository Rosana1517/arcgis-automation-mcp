"""結構化日誌：把每次 run_flow 的輸出同時寫到 console 與 timestamped 檔案。

格式（每一行）：
    [2026-09-18T14:32:01] [INFO] === 0. 環境偵測 ===
    [2026-09-18T14:32:01] [ERROR] [失敗] 找不到專案檔案：...
    [2026-09-18T14:32:01] [WARN]  [警告] 副檔名 '.mxdx' 非標準 ...
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Callable


def _detect_severity(line: str) -> str:
    stripped = line.strip()
    if stripped.startswith("[失敗]"):
        return "ERROR"
    if stripped.startswith("[警告]"):
        return "WARN"
    if stripped.startswith("[重試"):
        return "INFO"
    return "INFO"


class StructuredLogger:
    """同時寫到 console（或任何 callable）與一個 timestamped log 檔案。"""

    _LOG_DIR_NAME = "logs"

    def __init__(
        self,
        log_fn: Callable[[str], None],
        *,
        log_dir: Path | None = None,
    ) -> None:
        self._log_fn = log_fn
        self._log_dir = (
            log_dir.resolve() if log_dir is not None else executable_dir() / self._LOG_DIR_NAME
        )
        self._log_dir.mkdir(parents=True, exist_ok=True)
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
        self._log_path = self._log_dir / f"run_{ts}.log"
        self._f = open(self._log_path, "w", encoding="utf-8")  # noqa: SIM115 — 由 logger 自行關閉

    def __call__(self, message: str) -> None:
        self._log_fn(message)
        severity = _detect_severity(message)
        ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
        self._f.write(f"[{ts}] [{severity}] {message.rstrip()}\n")
        self._f.flush()

    def close(self) -> None:
        try:
            self._f.close()  # type: ignore[attr-defined]
        except AttributeError:
            pass

    @property
    def log_path(self) -> Path:
        return self._log_path


def executable_dir() -> Path:
    import sys
    from pathlib import Path
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent
