"""arcmap_mcp_server.server 的單元測試（mock FastMCP，不依賴 mcp 套件）。

server.py 在頂層匯入 FastMCP，若 mcp 套件未安裝會直接 raise ImportError，
因此這裡用 mock 把 FastMCP 補進來才能 import server 模組。

2026-08-29 修正：原本的 mock 設定讓 @mcp.tool() 傳回 MagicMock 而非原始函式，
導致所有 tool 呼叫都拿到 MagicMock 而不是執行結果。修復方式是：
1. 自訂 FakeFastMCP.tool 採用 identity decorator（lambda f: f），保留原始函式。
2. server_module.mcp 改用 patched instance，與 class-level mock 分開。
3. 每個測試各自 patch 所需 helper（detect_environment / _run / _probe 等）。
"""
from __future__ import annotations

import sys
from pathlib import Path
from unittest import mock

import pytest


class FakeFastMCP:
    def __init__(self, **kwargs):  # noqa: ANN003
        self.name = kwargs.get("name", "fake")
        self.instructions = kwargs.get("instructions", "")
        self.json_response = kwargs.get("json_response", False)

    def tool(self, func=None, **kwargs):  # noqa: ANN003,ANN202
        if func is None:
            def decorator(f):
                return f
            return decorator
        return func

    def run(self):  # noqa: ANN202
        pass


def _make_server_module():
    """建立一個 mock 環境，讓 server.py 能成功 import。"""
    for mod in list(sys.modules):
        if mod.startswith("arcmap_mcp_server"):
            del sys.modules[mod]
    fake_mcp = mock.MagicMock()
    fake_fastmcp = mock.MagicMock()
    fake_fastmcp.FastMCP = FakeFastMCP
    fake_mcp.server.fastmcp = fake_fastmcp

    sys.modules["mcp"] = fake_mcp
    sys.modules["mcp.server"] = fake_mcp.server
    sys.modules["mcp.server.fastmcp"] = fake_fastmcp

    _project_root = Path(__file__).parent.parent.parent
    _src_path = str(_project_root / "src")
    if _src_path not in sys.path:
        sys.path.insert(0, _src_path)

    import arcmap_mcp_server.server as server_mod  # noqa: E402
    server_mod.mcp = FakeFastMCP(name="ArcGIS ArcMap Bridge MCP Server")
    return server_mod


@pytest.fixture(scope="module")
def server_module():
    mod = _make_server_module()
    yield mod


def _make_result(status="success", data=None, error=None, stderr="", exit_code=0):
    from arcmap_mcp_server.runner import ArcGISExecutionResult  # noqa: E402
    return ArcGISExecutionResult(
        status=status,
        exit_code=exit_code,
        python_exe=r"C:\fake\ArcGIS10.3\python.exe",
        stdout="",
        stderr=stderr,
        data=data,
        error=error,
    )


def test_ping_returns_status_ok(server_module):
    result = server_module.ping()
    assert result["status"] == "ok"
    assert "server" in result


def test_health_check_returns_data_when_subprocess_succeeds(server_module, tmp_path):
    ok_result = _make_result(data={"product_info": "ArcMap", "is_licensed": True})
    with mock.patch.object(
        server_module, "_get_or_detect_python", return_value=r"C:\\fake\\ArcMap\\python.exe"
    ), mock.patch.object(server_module, "run_in_arcmap", return_value=ok_result):
        result = server_module.health_check()
    assert result["status"] == "success"
    assert result["product_info"] == "ArcMap"


def test_health_check_returns_error_when_detect_fails(server_module):
    with mock.patch.object(
        server_module, "_get_or_detect_python", side_effect=RuntimeError("no python")
    ):
        result = server_module.health_check()
    assert result["status"] == "error"


def test_doctor_returns_checks_and_recommendations(server_module):
    mock_detect = mock.Mock()
    mock_run = mock.Mock()
    fake_env = mock.Mock(python_exe=r"C:\fake\python.exe", adapter_used="legacy")
    mock_detect.return_value = fake_env
    mock_run.return_value = _make_result(data={"is_licensed": True})
    with mock.patch.object(server_module, "detect_environment", mock_detect), \
         mock.patch.object(server_module, "run_in_arcmap", mock_run):
        result = server_module.doctor()
    assert result["status"] in ("ready", "warning", "unavailable")
    assert isinstance(result["checks"], list)
    assert isinstance(result["recommendations"], list)


def test_doctor_unavailable_when_detection_fails(server_module):
    with mock.patch.object(
        server_module, "detect_environment",
        side_effect=server_module.AdapterNotFoundError("not found"),
    ):
        result = server_module.doctor()
    assert result["status"] == "unavailable"
    assert any(c["status"] == "fail" for c in result["checks"])


def test_detect_arcmap_environment_lists_candidates(server_module):
    with mock.patch(
        "arcgis_automation.engine_router._discover_python_candidates",
        return_value=[r"C:\fake\py.exe"],
    ), mock.patch(
        "arcgis_automation.engine_router._probe", return_value={"version": "2.7"}
    ):
        result = server_module.detect_arcmap_environment()
    assert "candidates" in result
    assert result["count"] == 1


def test_read_state_returns_error_for_missing_file(server_module, tmp_path):
    missing = str(tmp_path / "does-not-exist.mxd")
    result = server_module.read_state(missing)
    assert result["status"] == "error"
    assert result["error"]["type"] == "FileNotFoundError"


def test_read_state_calls_arcpy_and_returns_data(server_module, tmp_path):
    mxd = tmp_path / "test.mxd"
    mxd.write_bytes(b"fake mxd content")
    ok_result = _make_result(data={"layers": ["roads"], "data_frames": ["Layers"]})
    with mock.patch.object(server_module, "run_in_arcmap", return_value=ok_result):
        result = server_module.read_state(str(mxd))
    assert result["status"] == "success"
    assert result["layers"] == ["roads"]


def test_list_layers_detailed_returns_error_for_missing_file(server_module, tmp_path):
    missing = str(tmp_path / "does-not-exist.mxd")
    result = server_module.list_layers_detailed(missing)
    assert result["status"] == "error"
    assert result["error"]["type"] == "FileNotFoundError"


def test_list_layers_detailed_passes_include_fields(server_module, tmp_path):
    mxd = tmp_path / "test.mxd"
    mxd.write_bytes(b"fake mxd")
    ok_result = _make_result(data={"layers": []})
    with mock.patch.object(server_module, "run_in_arcmap", return_value=ok_result) as mock_run:
        server_module.list_layers_detailed(str(mxd), include_fields=True)
    assert mock_run.call_count == 1


def test_propose_change_returns_error_for_missing_file(server_module, tmp_path):
    missing = str(tmp_path / "does-not-exist.mxd")
    result = server_module.propose_change(missing, {"action": "add_layer"})
    assert result["status"] == "error"
    assert result["error"]["type"] == "FileNotFoundError"


def test_propose_change_calls_runner_with_correct_code(server_module, tmp_path):
    mxd = tmp_path / "test.mxd"
    mxd.write_bytes(b"fake mxd")
    data_path = tmp_path / "data.shp"
    data_path.write_bytes(b"fake shp")
    ok_result = _make_result(data={"success": True, "diff_summary": "added layer"})
    with mock.patch.object(server_module, "run_in_arcmap", return_value=ok_result) as mock_run:
        result = server_module.propose_change(
            str(mxd), {"action": "add_layer", "data_path": str(data_path)}
        )
    assert result["status"] == "success"
    assert result["success"] is True
    captured_code = mock_run.call_args[1].get("code") or mock_run.call_args[0][0]
    assert "add_layer" in captured_code
    # json.dumps escapes \ as \\, so the generated code contains the path
    # with doubled backslashes（KF-023 後 data_path 必須在政策根內，改用
    # tmp_path 組出期望字串，不再寫死 C:\data.shp）
    expected = str(data_path).replace("\\", "\\\\")
    assert expected in captured_code


def test_confirm_commit_calls_runner_and_returns_result(server_module, tmp_path):
    mxd = tmp_path / "test.mxd"
    mxd.write_bytes(b"fake mxd")
    ok_result = _make_result(data={"success": True})
    with mock.patch.object(server_module, "run_in_arcmap", return_value=ok_result) as mock_run:
        result = server_module.confirm_commit(str(mxd), {"action": "add_layer"})
    assert result["success"] is True
    captured_code = mock_run.call_args[1].get("code") or mock_run.call_args[0][0]
    assert "_mxd_path" in captured_code


def test_confirm_commit_rejects_missing_file(server_module, tmp_path):
    missing = str(tmp_path / "nope.mxd")
    result = server_module.confirm_commit(missing, {"action": "add_layer"})
    assert result["status"] == "error"


def test_server_does_not_expose_raw_arcpy_execution(server_module):
    assert not hasattr(server_module, "execute_raw_arcpy")
def test_propose_change_injects_project_path_into_script(server_module, monkeypatch, tmp_path):
    captured = {}
    def fake_builder(change_spec, preview_path):
        captured["spec"] = change_spec
        return "set_result({'ok': True})"

    monkeypatch.setattr(server_module.scripts, "build_propose_change_code", fake_builder)
    # KF-023 後 project_path 需在政策根內（conftest 的 session fixture 把
    # root 設在 pytest basetemp）——改用 tmp_path 取代寫死的 C:\test\sample.mxd
    project = str(tmp_path / "sample.mxd")
    monkeypatch.setattr(server_module.os.path, "isfile", lambda path: path == project)
    monkeypatch.setattr(server_module, "_run", lambda code, timeout_seconds: mock.Mock(
        status="success", data={"ok": True}))
    monkeypatch.setattr(server_module, "_tool_result", lambda result: {"status": result.status})
    result = server_module.propose_change(project, {"action": "export_layout"})
    assert result["status"] == "success"
    assert captured["spec"]["_mxd_path"] == project
def test_tool_result_flattens_dict_data():
    """_tool_result 應該把 data dict 攤平到 top-level。"""
    from arcmap_mcp_server.runner import ArcGISExecutionResult  # noqa: E402
    from arcmap_mcp_server.server import _tool_result  # noqa: E402
    res = ArcGISExecutionResult(
        status="success", exit_code=0, python_exe="x", stdout="", stderr="",
        data={"layers": ["a"], "count": 1},
    )
    flat = _tool_result(res)
    assert flat["layers"] == ["a"]
    assert flat["count"] == 1
    assert flat["status"] == "success"
def test_tool_result_handles_non_dict_data():
    from arcmap_mcp_server.runner import ArcGISExecutionResult  # noqa: E402
    from arcmap_mcp_server.server import _tool_result  # noqa: E402
    res = ArcGISExecutionResult(
        status="success", exit_code=0, python_exe="x", stdout="", stderr="",
        data="just a string",
    )
    flat = _tool_result(res)
    assert flat["data"] == "just a string"
    assert "status" in flat


def test_get_or_detect_python_caches_result(server_module):
    from arcmap_mcp_server.server import _get_or_detect_python  # noqa: E402
    server_module._last_python_exe = None
    mock_detect = mock.Mock()
    fake_env = mock.Mock(python_exe=r"C:\cached\python.exe")
    mock_detect.return_value = fake_env
    with mock.patch.object(server_module, "detect_environment", mock_detect):
        first = _get_or_detect_python()
        second = _get_or_detect_python()
    assert first == r"C:\cached\python.exe"
    assert second == r"C:\cached\python.exe"
    assert mock_detect.call_count == 1  # 只偵測一次
