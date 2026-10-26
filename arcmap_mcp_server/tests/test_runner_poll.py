"""runner.py 輪詢 result.json 機制的單元測試（從 test_runner.py 拆出維持 300 行上限）。

2026-10-26 修正：舊 runner 用 subprocess.PIPE + communicate(timeout) 等 EOF，
開含線上底圖的 mxd 時被 arcpy 常駐孫行程卡住 PIPE EOF、且直譯器關閉收尾額外卡
約 30s，把「已成功」誤報成逾時。改成輪詢 result.json、一寫好就回、殘留行程 kill
回收。這幾個測試固定住新機制的三種情境。
"""
from __future__ import annotations

import json
from unittest import mock

from arcmap_mcp_server.runner import run_in_arcmap


def test_run_in_arcmap_returns_result_without_waiting_for_process_exit(tmp_path):
    """核心修正：result.json 一寫好就回，不等行程退出。poll 永遠回 None 模擬
    『結果已好、行程還在收尾』，即使 timeout_seconds=99 也必須立刻回傳。"""
    work_dir = tmp_path / "arcmap-mcp-lingering"
    work_dir.mkdir(parents=True, exist_ok=True)
    (work_dir / "result.json").write_text(
        json.dumps({"status": "success", "data": {"ok": True}}), encoding="utf-8")
    process = mock.Mock()
    process.poll.return_value = None  # 行程始終在收尾、never exits
    with mock.patch(
        "arcmap_mcp_server.runner.subprocess.Popen", return_value=process
    ), mock.patch("arcmap_mcp_server.runner.shutil.rmtree"), mock.patch(
        "arcmap_mcp_server.runner.tempfile.mkdtemp", return_value=str(work_dir)
    ):
        result = run_in_arcmap("code", python_exe="C:\\py.exe", timeout_seconds=99)
    assert result.status == "success"
    assert result.data == {"ok": True}
    assert result.exit_code == 0
    process.kill.assert_called_once_with()  # 殘留行程被回收


def test_run_in_arcmap_times_out_when_no_result_and_process_alive(tmp_path):
    """真逾時＝到期時 result.json 仍未產生、且行程還活著 → kill 並回 TimeoutError。"""
    process = mock.Mock()
    process.poll.return_value = None  # 一直活著、工作沒完成
    with mock.patch(
        "arcmap_mcp_server.runner.subprocess.Popen", return_value=process
    ), mock.patch("arcmap_mcp_server.runner.shutil.rmtree"), mock.patch(
        "arcmap_mcp_server.runner.tempfile.gettempdir", return_value=str(tmp_path)
    ):
        result = run_in_arcmap("code", python_exe="C:\\py.exe", timeout_seconds=1)
    process.kill.assert_called_once_with()
    assert result.error["type"] == "TimeoutError"
    assert result.exit_code == -1


def test_run_in_arcmap_missing_result_file_reports_execution_error(tmp_path):
    """行程已退出但沒產生 result.json → 結構化 RunnerExecutionError（不是逾時）。"""
    process = mock.Mock()
    process.poll.return_value = 2  # 已退出
    process.returncode = 2
    with mock.patch(
        "arcmap_mcp_server.runner.subprocess.Popen", return_value=process
    ), mock.patch(
        "arcmap_mcp_server.runner.shutil.rmtree"
    ), mock.patch(
        "arcmap_mcp_server.runner.tempfile.gettempdir", return_value=str(tmp_path)
    ):
        result = run_in_arcmap("code", python_exe="C:\\py.exe")
    assert result.status == "error"
    assert result.error["type"] == "RunnerExecutionError"
