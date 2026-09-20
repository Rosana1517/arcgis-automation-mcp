"""StructuredLogger 測試：驗證同時寫 console 與 log 檔案，格式正確。"""
from __future__ import annotations

import tempfile
from pathlib import Path
from unittest.mock import MagicMock


from arcgis_automation.structured_logger import StructuredLogger


def test_writes_to_underlying_log_fn() -> None:
    fake = MagicMock()
    logger = StructuredLogger(fake, log_dir=Path(tempfile.gettempdir()))
    logger("=== 0. 環境偵測 ===")
    fake.assert_called_once_with("=== 0. 環境偵測 ===")
    logger.close()


def test_creates_log_file(tmp_path: Path) -> None:
    logger = StructuredLogger(print, log_dir=tmp_path)
    logger("test message")
    logger.close()
    files = list(tmp_path.glob("run_*.log"))
    assert len(files) == 1
    content = files[0].read_text(encoding="utf-8")
    assert "test message" in content


def test_timestamp_format_in_file(tmp_path: Path) -> None:
    logger = StructuredLogger(print, log_dir=tmp_path)
    logger("hello")
    logger.close()
    line = list(tmp_path.glob("run_*.log"))[0].read_text(encoding="utf-8").strip()
    assert line.startswith("[20")
    assert "] [INFO] hello" in line


def test_error_line_gets_error_severity(tmp_path: Path) -> None:
    logger = StructuredLogger(print, log_dir=tmp_path)
    logger("[失敗] something broke")
    logger.close()
    line = list(tmp_path.glob("run_*.log"))[0].read_text(encoding="utf-8").strip()
    assert "[ERROR]" in line


def test_warning_line_gets_warn_severity(tmp_path: Path) -> None:
    logger = StructuredLogger(print, log_dir=tmp_path)
    logger("[警告] deprecated path")
    logger.close()
    line = list(tmp_path.glob("run_*.log"))[0].read_text(encoding="utf-8").strip()
    assert "[WARN]" in line


def test_log_path_accessible(tmp_path: Path) -> None:
    logger = StructuredLogger(print, log_dir=tmp_path)
    assert logger.log_path.exists()  # 檔案在 __init__ 就開啟建立
    logger("x")
    logger.close()
