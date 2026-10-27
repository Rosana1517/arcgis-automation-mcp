"""KF-026：worker 錯誤被遮蔽的回歸測試。

2026-10-15 真機實證：ArcMap worker 若拋出「訊息含中文路徑」的例外，
`traceback.format_exc()` 在 Python 2.7 回傳的是 byte str（cp950 bytes），
`json.dumps(result, ensure_ascii=False)` 對它做隱式 utf-8 解碼 → 拋
UnicodeDecodeError → 結果檔被 `open(result_path, 'wb')` 截斷成 0 bytes
→ 父行程只看到 "Expecting value: line 1 column 1 (char 0)"，真正的 worker
錯誤被完全遮蔽。本專案根目錄就是中文，等於所有 worker 錯誤都會被遮蔽。

修復：runner harness 新增 `_text()`，序列化前把 byte str 一律解成 unicode；
父行程端另把無法解析的結果檔轉成結構化錯誤（RunnerResultUnreadable）。

（從 test_runner.py 拆出維持單檔 300 行上限，ARCH.md §11。）
"""
from __future__ import annotations

import os
from unittest import mock

import pytest
from arcmap_mcp_server.runner import _build_runner_script, run_in_arcmap

ARCGIS_PY = r"C:\Python27\ArcGIS10.4\python.exe"


def test_runner_script_coerces_byte_strings_before_json_dumps():
    """harness 必須先把 byte str 轉 unicode 再 json.dumps。"""
    runner = _build_runner_script()
    assert "def _text(" in runner
    assert "result = _text(" in runner
    assert "_text(traceback.format_exc())" in runner


def test_run_in_arcmap_corrupt_result_file_returns_structured_error(tmp_path):
    """結果檔存在但內容非 JSON 時，不得讓 JSONDecodeError 穿透 tool。"""
    work_dir = tmp_path / "arcmap-mcp-corrupt"
    work_dir.mkdir(parents=True, exist_ok=True)
    (work_dir / "result.json").write_text("", encoding="utf-8")
    mock_process = mock.Mock()
    mock_process.communicate.return_value = ("", "")
    mock_process.returncode = 1
    with mock.patch(
        "arcmap_mcp_server.runner.subprocess.Popen", return_value=mock_process
    ), mock.patch("arcmap_mcp_server.runner.shutil.rmtree"), mock.patch(
        "arcmap_mcp_server.runner.tempfile.mkdtemp", return_value=str(work_dir)
    ):
        result = run_in_arcmap("code", python_exe="C:\\fake\\python.exe")
    assert result.status == "error"
    assert result.error["type"] == "RunnerResultUnreadable"


@pytest.mark.realmachine
@pytest.mark.skipif(not os.path.exists(ARCGIS_PY), reason="需要 ArcMap 10.4.1 Python")
def test_run_in_arcmap_surfaces_worker_error_with_non_ascii_message(tmp_path):
    """真機回歸：worker 錯誤訊息含中文時，仍須回報真正的 ValueError，
    而不是「未產生結果檔」或 JSONDecodeError。"""
    code = ("msg = u'找不到圖層：C:/中文/x.shp'.encode('mbcs')\n"
            "raise ValueError(msg)\n")
    result = run_in_arcmap(code, python_exe=ARCGIS_PY, timeout_seconds=90)
    assert result.status == "error"
    assert result.error is not None
    assert result.error["type"] == "ValueError"
    assert "找不到圖層" in result.error["message"]
