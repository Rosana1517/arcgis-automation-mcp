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

# ── runner.py：包裝腳本本身 ────────────────────────────────────────────────────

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


# ── runner.py：run_in_arcmap（mock subprocess）────────────────────────────────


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
    with mock.patch(
        "arcmap_mcp_server.runner.subprocess.run",
        return_value=subprocess.CompletedProcess(args=["fake"], returncode=0, stdout="", stderr=""),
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
    with mock.patch(
        "arcmap_mcp_server.runner.subprocess.run",
        return_value=subprocess.CompletedProcess(
            args=["fake"], returncode=1, stdout="", stderr="boom"),
    ), mock.patch("arcmap_mcp_server.runner.shutil.rmtree"), mock.patch(
        "arcmap_mcp_server.runner.tempfile.gettempdir", return_value=str(tmp_path)
    ):
        result = run_in_arcmap("bad code", python_exe="C:\\fake\\python.exe")
    assert result.status == "error"
    assert result.error["type"] == "ValueError"


def test_run_in_arcmap_passes_workspace_to_env(tmp_path):
    with mock.patch(
        "arcmap_mcp_server.runner.subprocess.run"
    ) as mock_run, mock.patch(
        "arcmap_mcp_server.runner.shutil.rmtree"
    ), mock.patch(
        "arcmap_mcp_server.runner.tempfile.gettempdir", return_value=str(tmp_path)
    ):
        mock_run.return_value = subprocess.CompletedProcess(
            args=["fake"], returncode=0, stdout="", stderr=""
        )
        run_in_arcmap("code", python_exe="C:\\py.exe", workspace=r"C:\proj")
    call_args = mock_run.call_args
    kwargs = call_args.kwargs if hasattr(call_args, "kwargs") else call_args[1]
    env = kwargs.get("env")
    assert env is not None
    assert env.get("ARCGIS_MCP_WORKSPACE") == r"C:\proj"


def test_run_in_arcmap_drops_trae_uv_env_vars(tmp_path):
    with mock.patch(
        "arcmap_mcp_server.runner.subprocess.run"
    ) as mock_run, mock.patch(
        "arcmap_mcp_server.runner.shutil.rmtree"
    ), mock.patch(
        "arcmap_mcp_server.runner.tempfile.gettempdir", return_value=str(tmp_path)
    ), mock.patch.dict(
        "os.environ",
        {"TRAE_SANDBOX": "1", "UV_PROJECT": "x", "PYTHONPATH": "/x"},
    ):
        mock_run.return_value = subprocess.CompletedProcess(
            args=["fake"], returncode=0, stdout="", stderr=""
        )
        run_in_arcmap("code", python_exe="C:\\py.exe")
    env = mock_run.call_args.kwargs.get("env") or mock_run.call_args[1].get("env")
    assert "TRAE_SANDBOX" not in env
    assert "UV_PROJECT" not in env
    assert "PYTHONPATH" not in env
    assert env.get("PYTHONUTF8") == "1"


def test_run_in_arcmap_cleans_up_temp_dir(tmp_path):
    with mock.patch(
        "arcmap_mcp_server.runner.subprocess.run",
        return_value=subprocess.CompletedProcess(args=[], returncode=0, stdout="", stderr=""),
    ) as mock_run, mock.patch(
        "arcmap_mcp_server.runner.shutil.rmtree"
    ) as mock_rmtree, mock.patch(
        "arcmap_mcp_server.runner.tempfile.gettempdir", return_value=str(tmp_path)
    ):
        mock_run.return_value = subprocess.CompletedProcess(
            args=["fake"], returncode=0, stdout="", stderr=""
        )
        run_in_arcmap("code", python_exe="C:\\py.exe")
    assert mock_rmtree.call_count == 1


def test_run_in_arcmap_timeout_is_forwarded(tmp_path):
    with mock.patch(
        "arcmap_mcp_server.runner.subprocess.run"
    ) as mock_run, mock.patch(
        "arcmap_mcp_server.runner.shutil.rmtree"
    ), mock.patch(
        "arcmap_mcp_server.runner.tempfile.gettempdir", return_value=str(tmp_path)
    ):
        mock_run.return_value = subprocess.CompletedProcess(
            args=["fake"], returncode=0, stdout="", stderr=""
        )
        run_in_arcmap("code", python_exe="C:\\py.exe", timeout_seconds=99)
    assert mock_run.call_args.kwargs["timeout"] == 99


def test_run_in_arcmap_missing_result_file_falls_back_to_subprocess_output(tmp_path):
    with mock.patch(
        "arcmap_mcp_server.runner.subprocess.run",
        return_value=subprocess.CompletedProcess(
            args=["fake"], returncode=2, stdout="out", stderr="err"
        ),
    ), mock.patch(
        "arcmap_mcp_server.runner.shutil.rmtree"
    ), mock.patch(
        "arcmap_mcp_server.runner.tempfile.gettempdir", return_value=str(tmp_path)
    ):
        result = run_in_arcmap("code", python_exe="C:\\py.exe")
    assert result.status == "error"
    assert result.stderr == "err"


# ── hint ──────────────────────────────────────────────────────────────────────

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
