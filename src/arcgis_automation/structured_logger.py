"""結構化日誌：把每次 run_flow 的輸出同時寫到 console 與 timestamped 檔案。

格式（每一行）：
    [2026-09-18T14:32:01] [INFO] === 0. 環境偵測 ===
    [2026-09-18T14:32:01] [ERROR] [失敗] 找不到專案檔案：...
    [2026-09-18T14:32:01] [WARN]  [警告] 副檔名 '.mxdx' 非標準 ...
"""
from __future__ import annotations

import sys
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
        self._console(message)
        severity = _detect_severity(message)
        ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
        self._f.write(f"[{ts}] [{severity}] {message.rstrip()}\n")
        self._f.flush()

    def _console(self, message: str) -> None:
        """主控台編碼可能容不下所有字元——2026-10-23 真機實測：Windows cp950
        主控台遇到錯誤摘要的 SEV 標記（🔵 等 emoji）直接 UnicodeEncodeError，
        把整個流程行程炸掉（commit 已成功、匯總段猝死）。先以主控台編碼的替身
        重試（中文保留、emoji 換掉）；再不行退回純 ASCII 至少不崩。log 檔案端
        仍寫完整 UTF-8 原文，資訊不丟。"""
        try:
            self._log_fn(message)
            return
        except UnicodeEncodeError:
            pass
        encoding = getattr(sys.stdout, "encoding", None) or "ascii"
        for enc in (encoding, "ascii"):
            try:
                self._log_fn(message.encode(enc, "replace").decode(enc, "replace"))
                return
            except UnicodeEncodeError:
                continue

    def close(self) -> None:
        try:
            self._f.close()  # type: ignore[attr-defined]
        except AttributeError:
            pass

    @property
    def log_path(self) -> Path:
        return self._log_path


def executable_dir() -> Path:
    """日誌目錄的基準目錄。

    語意與 `licensing.executable_dir()` **完全相同**（FINDING-002）。原本這裡是
    第三份獨立實作——三份同名函式遲早會各自漂移，改成委派 licensing 那一份。
    licensing 只依賴標準函式庫、不依賴本模組，所以委派沒有循環風險。
    """
    from arcgis_automation import licensing

    return licensing.executable_dir()
