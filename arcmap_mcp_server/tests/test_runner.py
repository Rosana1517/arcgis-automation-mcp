"""arcmap_mcp_server runner.py 的單元測試（不含真實 ArcMap Python）。"""
from __future__ import annotations

import json
import subprocess
from unittest import mock

import pytest
from arcmap_mcp_server.runner import (
    ArcGISExecutionResult,
    _build_hint,
    _build_runner_script,
    run_in_arcmap,
)

def test_runner_script_does_not_import_pathlib():
    """pathlib.Path 在 Python 2.7 不存在；嵌入腳本不得使用。"""
    runner = _build_runner_script()
    assert "from pathlib import" not in runner
    assert "import pathlib" not in runner
    assert "Path(" not in runner


def test_runner_script_uses_os_path():
    runner = _build_runner_script()
    assert "os.path.join" in runner or "os.path" in runner
    assert "os.makedirs" in runner


def test_runner_script_reads_payload_from_argv():
    runner = _build_runner_script()
    assert "sys.argv[1]" in runner
    assert "sys.argv[2]" in runner


def test_runner_script_writes_result_json():
    runner = _build_runner_script()
    assert "json.dumps" in runner
    assert "json.loads" in runner


def test_runner_script_exports_set_result_to_namespace():
    runner = _build_runner_script()
    assert "namespace['set_result']" in runner or "namespace[\"set_result\"]" in runner


def test_runner_script_handles_exception():
    runner = _build_runner_script()
    assert "except Exception" in runner
    assert "traceback.format_exc" in runner


def test_runner_script_avoids_python3_only_open_and_makedirs():
    """runner 腳本跑在 ArcMap 自帶 Python 2.7，不得用 Py3 專屬特性。2026-09-07 真機
    抓到兩個必炸 bug（每次 run_in_arcmap 都『未產生結果檔』）：open(...,encoding=)
    是 Py3 專屬（改 io.open 讀、binary+encode 寫）、os.makedirs(...,exist_ok=) 是 Py3.2+。"""
    runner = _build_runner_script()
    assert "exist_ok" not in runner
    assert "io.open(payload_path" in runner
    assert "open(result_path, 'wb')" in runner
    assert ".encode('utf-8')" in runner


def test_runner_injects_unicode_literals_and_script_is_ascii():
    """runner 注入 unicode_literals 讓嵌入腳本的 \\uXXXX（中文路徑）解讀為 unicode；
    且 runner 腳本本身須純 ASCII（寫檔無 encoding 宣告，含非 ASCII 會 SyntaxError）。
    2026-09-07 真機抓到中文路徑（根目錄 ArcGIS自動化操控）→ Invalid MXD filename。"""
    runner = _build_runner_script()
    assert "from __future__ import unicode_literals" in runner
    runner.encode("ascii")
    # 用 str(exc) 而非 u"%s" % exc：避免 Py2.7 在中文錯誤訊息上 UnicodeEncodeError 蓋掉真正錯誤。
    # 2026-09-17 修正為 str(exc)+逐編碼嘗試方案（runner.py L106）。
    assert "str(exc)" in runner
    assert 'u"%s" % exc' not in runner


def test_safe_repr_emits_ascii_only_for_non_ascii_paths():
    """_safe_repr 對含中文路徑要產出純 ASCII（\\uXXXX 轉義），不得把中文位元組直接
    寫進腳本，否則經 Py3→payload→Py2 compile 邊界編碼會壞掉。"""
    from arcmap_mcp_server.script_helpers import _safe_repr

    out = _safe_repr("C:\\data\\自動化\\a.mxd")
    out.encode("ascii")
    assert "\\u" in out


@pytest.fixture
def _patch_subprocess(tmp_path):
    result_file = tmp_path / "result.json"

    def make_fake(stdout="", stderr="", returncode=0):
        return subprocess.CompletedProcess(
            args=["fake_py"],
            returncode=returncode,
            stdout=stdout,
            stderr=stderr,
        )

    return make_fake, result_file


def test_run_in_arcmap_returns_success_result_when_subprocess_succeeds(tmp_path):
    import os as _os
    from datetime import datetime as _dt
    pid = _os.getpid()
    ts = _dt.now().strftime("%Y%m%d%H%M%S")
    work_dir = tmp_path / f"arcmap-mcp-{pid}-{ts}"
    work_dir.mkdir(parents=True, exist_ok=True)
    result_file = work_dir / "result.json"
    result_file.write_text(
        json.dumps({"status": "success", "data": {"ok": True}}), encoding="utf-8")
    mock_process = mock.Mock()
    mock_process.communicate.return_value = ("", "")
    mock_process.returncode = 0
    with mock.patch(
        "arcmap_mcp_server.runner.subprocess.Popen",
        return_value=mock_process,
    ), mock.patch("arcmap_mcp_server.runner.shutil.rmtree"), mock.patch(
        "arcmap_mcp_server.runner.tempfile.gettempdir", return_value=str(tmp_path)
    ):
        result = run_in_arcmap(
            "set_result({'ok': True})",
            python_exe="C:\\fake\\python.exe",
            timeout_seconds=10,
        )
    assert result.status == "success"
    assert result.exit_code == 0
    assert result.data == {"ok": True}


def test_run_in_arcmap_returns_error_result_when_subprocess_fails(tmp_path):
    import os as _os
    from datetime import datetime as _dt
    pid = _os.getpid()
    ts = _dt.now().strftime("%Y%m%d%H%M%S")
    work_dir = tmp_path / f"arcmap-mcp-{pid}-{ts}"
    work_dir.mkdir(parents=True, exist_ok=True)
    result_file = work_dir / "result.json"
    result_file.write_text(
        json.dumps({"status": "error", "error": {"type": "ValueError", "message": "bad spec"}}),
        encoding="utf-8",
    )
    mock_process = mock.Mock()
    mock_process.communicate.return_value = ("", "boom")
    mock_process.returncode = 1
    with mock.patch(
        "arcmap_mcp_server.runner.subprocess.Popen",
        return_value=mock_process,
    ), mock.patch("arcmap_mcp_server.runner.shutil.rmtree"), mock.patch(
        "arcmap_mcp_server.runner.tempfile.gettempdir", return_value=str(tmp_path)
    ):
        result = run_in_arcmap("bad code", python_exe="C:\\fake\\python.exe")
    assert result.status == "error"
    assert result.error["type"] == "ValueError"


def test_run_in_arcmap_passes_workspace_to_env(tmp_path):
    with mock.patch(
        "arcmap_mcp_server.runner.subprocess.Popen"
    ) as mock_popen, mock.patch(
        "arcmap_mcp_server.runner.shutil.rmtree"
    ), mock.patch(
        "arcmap_mcp_server.runner.tempfile.gettempdir", return_value=str(tmp_path)
    ):
        mock_popen.return_value.communicate.return_value = ("", "")
        mock_popen.return_value.returncode = 0
        run_in_arcmap("code", python_exe="C:\\py.exe", workspace=r"C:\proj")
    kwargs = mock_popen.call_args.kwargs if hasattr(mock_popen.call_args, "kwargs") else mock_popen.call_args[1]
    env = kwargs.get("env")
    assert env is not None
    assert env.get("ARCGIS_MCP_WORKSPACE") == r"C:\proj"


def test_run_in_arcmap_drops_trae_uv_env_vars(tmp_path):
    with mock.patch(
        "arcmap_mcp_server.runner.subprocess.Popen"
    ) as mock_popen, mock.patch(
        "arcmap_mcp_server.runner.shutil.rmtree"
    ), mock.patch(
        "arcmap_mcp_server.runner.tempfile.gettempdir", return_value=str(tmp_path)
    ), mock.patch.dict(
        "os.environ",
        {"TRAE_SANDBOX": "1", "UV_PROJECT": "x", "PYTHONPATH": "/x"},
    ):
        mock_popen.return_value.communicate.return_value = ("", "")
        mock_popen.return_value.returncode = 0
        run_in_arcmap("code", python_exe="C:\\py.exe")
    kwargs = mock_popen.call_args.kwargs if hasattr(mock_popen.call_args, "kwargs") else mock_popen.call_args[1]
    env = kwargs.get("env")
    assert "TRAE_SANDBOX" not in env
    assert "UV_PROJECT" not in env
    assert "PYTHONPATH" not in env
    assert env.get("PYTHONUTF8") == "1"


def test_run_in_arcmap_cleans_up_temp_dir(tmp_path):
    with mock.patch(
        "arcmap_mcp_server.runner.subprocess.Popen"
    ) as mock_popen, mock.patch(
        "arcmap_mcp_server.runner.shutil.rmtree"
    ) as mock_rmtree, mock.patch(
        "arcmap_mcp_server.runner.tempfile.gettempdir", return_value=str(tmp_path)
    ):
        mock_popen.return_value.communicate.return_value = ("", "")
        mock_popen.return_value.returncode = 0
        run_in_arcmap("code", python_exe="C:\\py.exe")
    assert mock_rmtree.call_count == 1


def test_run_in_arcmap_timeout_is_forwarded(tmp_path):
    with mock.patch(
        "arcmap_mcp_server.runner.subprocess.Popen"
    ) as mock_popen, mock.patch(
        "arcmap_mcp_server.runner.shutil.rmtree"
    ), mock.patch(
        "arcmap_mcp_server.runner.tempfile.gettempdir", return_value=str(tmp_path)
    ):
        mock_popen.return_value.communicate.return_value = ("", "")
        mock_popen.return_value.returncode = 0
        run_in_arcmap("code", python_exe="C:\\py.exe", timeout_seconds=99)
    mock_popen.return_value.communicate.assert_called_once_with(timeout=99)
def test_run_in_arcmap_timeout_kills_worker_and_cleans_up(tmp_path):
    with mock.patch("arcmap_mcp_server.runner.subprocess.Popen") as popen, mock.patch(
        "arcmap_mcp_server.runner.shutil.rmtree"
    ), mock.patch("arcmap_mcp_server.runner.tempfile.gettempdir", return_value=str(tmp_path)):
        process = popen.return_value
        process.communicate.side_effect = [subprocess.TimeoutExpired("x", 1), ("", "")]
        result = run_in_arcmap("code", python_exe="C:\\py.exe", timeout_seconds=1)
    process.kill.assert_called_once_with()
    assert process.communicate.call_count == 2
    assert result.error["type"] == "TimeoutError"
def test_run_in_arcmap_missing_result_file_falls_back_to_subprocess_output(tmp_path):
    with mock.patch(
        "arcmap_mcp_server.runner.subprocess.Popen"
    ) as mock_popen, mock.patch(
        "arcmap_mcp_server.runner.shutil.rmtree"
    ), mock.patch(
        "arcmap_mcp_server.runner.tempfile.gettempdir", return_value=str(tmp_path)
    ):
        mock_popen.return_value.communicate.return_value = ("out", "err")
        mock_popen.return_value.returncode = 2
        result = run_in_arcmap("code", python_exe="C:\\py.exe")
    assert result.status == "error"
    assert result.stderr == "err"


def test_hint_schema_lock_detected():
    hint = _build_hint("cannot acquire a lock", None)
    assert "鎖定" in hint


def test_hint_license_not_available():
    hint = _build_hint("license not available", None)
    assert "授權" in hint


def test_hint_module_not_found_arcpy():
    hint = _build_hint("module not found: arcpy", None)
    assert "arcpy" in hint.lower() or "module" in hint.lower()


def test_hint_returns_none_when_no_match():
    hint = _build_hint("some random message", None)
    assert hint is None


def test_hint_returns_none_when_no_error():
    hint = _build_hint("", None)
    assert hint is None


# ── ArcGISExecutionResult ─────────────────────────────────────────────────────

def test_result_to_dict_contains_timestamp():
    result = ArcGISExecutionResult(
        status="success",
        exit_code=0,
        python_exe="C:\\py.exe",
        stdout="",
        stderr="",
        data={"ok": True},
    )
    d = result.to_dict()
    assert d["status"] == "success"
    assert "timestamp_utc" in d
    assert d["data"] == {"ok": True}


def test_result_to_dict_empty_data_is_null():
    result = ArcGISExecutionResult(
        status="success",
        exit_code=0,
        python_exe="C:\\py.exe",
        stdout="",
        stderr="",
    )
    d = result.to_dict()
    assert d["data"] is None
