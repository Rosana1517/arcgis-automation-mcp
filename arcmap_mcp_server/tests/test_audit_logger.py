from __future__ import annotations

from logging.handlers import TimedRotatingFileHandler
from unittest import mock

from arcmap_mcp_server.audit_logger import SafeTimedRotatingFileHandler


def test_rollover_permission_error_is_deferred(tmp_path):
    handler = SafeTimedRotatingFileHandler(
        tmp_path / "audit.log", when="midnight", backupCount=2, encoding="utf-8"
    )
    original_rollover = handler.rolloverAt
    with mock.patch.object(
        TimedRotatingFileHandler, "doRollover", side_effect=PermissionError()
    ):
        handler.doRollover()
    assert handler.rolloverAt >= original_rollover
    handler.close()
