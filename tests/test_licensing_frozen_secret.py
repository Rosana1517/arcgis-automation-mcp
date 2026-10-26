# -*- coding: utf-8 -*-
"""exe 版（sys.frozen）的授權 secret 來源測試。

2026-10-20（商業化 B1）從 test_licensing.py 拆出——原檔加上這三支來到 304 行，
超過 tests/test_file_size_limit.py 的 300 行硬上限。斷言內容原封不動，只換檔案。

背景：PyInstaller 打包後 `Path(__file__).parent` 指向執行期的 _MEIPASS 暫存解壓
目錄，而 --add-data 刻意不把金鑰打進 exe；A3 又移除內建預設金鑰。兩邊一夾，
客戶機上的 exe 將完全找不到 secret、授權驗證一律拒啟，EXE 等於無法交付。
修法：frozen 時把「exe 同目錄」加入候選，與 .env／license.key 同一套部署規則
（structured_logger.executable_dir）。
"""
from __future__ import annotations

import sys
from pathlib import Path
from unittest import mock

import pytest

from arcgis_automation import licensing
from arcgis_automation.licensing import SecretUnavailableError, get_secret


def test_get_secret_reads_from_executable_dir_when_frozen(tmp_path, monkeypatch):
    """frozen 時從 exe 同目錄讀 secret——這是交付形態唯一可用的途徑。"""
    exe_dir = tmp_path / "dist"
    exe_dir.mkdir()
    exe_key = exe_dir / "license-secret.key"
    secret_hex = "abcd1234" * 4  # 32 bytes
    exe_key.write_text(secret_hex, encoding="utf-8")

    monkeypatch.delenv("ARCGIS_LICENSE_SECRET_PATH", raising=False)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(exe_dir / "app.exe"))

    with mock.patch(
        "arcgis_automation.licensing._read_secret_from_path",
        side_effect=lambda p: bytes.fromhex(secret_hex) if p == exe_key else None,
    ):
        secret = get_secret()
    assert secret == bytes.fromhex(secret_hex)


def test_get_secret_frozen_still_raises_when_no_key_anywhere(tmp_path, monkeypatch):
    """frozen 但模組目錄與 exe 同目錄都沒有金鑰 → 仍然拒，exe 同目錄不是萬用後門。"""
    monkeypatch.delenv("ARCGIS_LICENSE_SECRET_PATH", raising=False)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "app.exe"))
    monkeypatch.setattr(licensing, "_DEFAULT_SECRET_FILE_NAME", "absent-for-test.key")
    with pytest.raises(SecretUnavailableError):
        get_secret()


def test_frozen_secret_candidate_order(tmp_path, monkeypatch):
    """候選順序：模組目錄（_MEIPASS）優先於 exe 同目錄，環境變數最先。"""
    monkeypatch.delenv("ARCGIS_LICENSE_SECRET_PATH", raising=False)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "app.exe"))
    seen: list[Path] = []

    with mock.patch(
        "arcgis_automation.licensing._read_secret_from_path",
        side_effect=lambda p: (seen.append(p), None)[1],
    ):
        with pytest.raises(SecretUnavailableError):
            get_secret()

    assert len(seen) == 2, f"frozen 時應嘗試兩個候選路徑，實得 {seen}"
    assert seen[0] == Path(licensing.__file__).resolve().parent / licensing._DEFAULT_SECRET_FILE_NAME
    assert seen[1] == tmp_path / licensing._DEFAULT_SECRET_FILE_NAME
