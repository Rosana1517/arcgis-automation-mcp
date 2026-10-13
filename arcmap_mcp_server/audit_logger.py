# -*- coding: utf-8 -*-
"""ArcMap MCP Server — 操作審計日誌模組。

負責在所有 propose / commit / rollback / list_changes 呼叫兩端記錄結構化日誌，
供事後稽核與問題追溯使用。
"""
from __future__ import annotations

import logging
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path

_PROJECT_ROOT = Path(__file__).parent.parent
_LOG_DIR = _PROJECT_ROOT / "logs"
_LOG_FILE = _LOG_DIR / "arcmap_audit.log"

FORMAT = "%(asctime)s | %(levelname)s | %(message)s"


class SafeTimedRotatingFileHandler(TimedRotatingFileHandler):
    """Windows 多進程競爭輪替檔案時，不讓 audit logging 產生例外噪音。"""

    def doRollover(self) -> None:  # noqa: N802 - logging API 名稱
        try:
            super().doRollover()
        except PermissionError:
            # 另一個 MCP process 正在 rename 同一檔案；保留目前檔案並把
            # 下一次嘗試延後，避免遺失本次 audit event 或污染 stderr。
            self.rolloverAt = self.computeRollover(int(self.rolloverAt))


def get_logger(name: str = "arcmap_audit") -> logging.Logger:
    """回傳已設定的審計日誌記錄器。

    * 日誌寫入 <專案根目錄>/logs/arcmap_audit.log，每天自動輪替，保留 30 天。
    * 同時將訊息輸出至 stderr，方便即時觀察。
    """
    _LOG_DIR.mkdir(parents=True, exist_ok=True)

    logger = logging.getLogger(name)
    if logger.handlers:
        return logger

    logger.setLevel(logging.INFO)

    formatter = logging.Formatter(FORMAT)

    # 每日輪替檔 handler（保留 30 份）
    file_handler = SafeTimedRotatingFileHandler(
        _LOG_FILE,
        when="midnight",
        backupCount=30,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    # stderr console handler
    console_handler = logging.StreamHandler(stream=None)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    return logger
