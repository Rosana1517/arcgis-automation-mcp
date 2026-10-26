"""StructuredLogger 測試：驗證同時寫 console 與 log 檔案，格式正確。"""
from __future__ import annotations

import sys
import tempfile
import types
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


def test_console_survives_unencodable_characters(tmp_path: Path, monkeypatch) -> None:
    """2026-10-23 真機實測：cp950 主控台遇到錯誤摘要的 🔵 emoji 直接
    UnicodeEncodeError 炸掉整個流程（commit 已成功、匯總段猝死）。主控台
    輸出必須編碼安全降級；log 檔案仍收完整 UTF-8 原文。"""
    calls = []

    def fake_console(message: str) -> None:
        # 模擬 cp950 主控台：遇到 emoji 就拋，跟真的 print 一樣
        message.encode("cp950")
        calls.append(message)

    # 忠實模擬：讓 sys.stdout.encoding 真的是 cp950（pytest 下預設是 utf-8）
    monkeypatch.setattr(sys, "stdout", types.SimpleNamespace(encoding="cp950"))

    logger = StructuredLogger(fake_console, log_dir=tmp_path)
    logger("=== 錯誤摘要 ===\n🔵 SEV4 [步驟 2] output exists")
    logger.close()

    # 主控台只收到 1 次成功呼叫：原樣那次在 fake 內就拋錯（append 前），
    # 其餘資訊經 cp950 替身後送達
    assert len(calls) == 1
    assert "🔵" not in calls[0]  # 替身已把 emoji 換掉
    assert "SEV4" in calls[0] and "錯誤摘要" in calls[0]  # 其餘資訊（含中文）保留
    # 檔案端是完整原文
    content = list(tmp_path.glob("run_*.log"))[0].read_text(encoding="utf-8")
    assert "🔵 SEV4" in content
