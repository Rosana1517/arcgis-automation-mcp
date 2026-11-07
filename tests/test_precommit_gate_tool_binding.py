"""D-038：pre-commit gate 的三個工具必須綁到跑 gate 的同一個直譯器。

背景（2026-11-07）：gate 原本用裸命令名 `["pytest", ...]` 呼叫子行程，子行程
會重新查 PATH；本機 PATH 上 `.../Python312/Scripts/pytest.EXE`（9.0.3）排在
Py3.9 user Scripts（8.4.2）前面，於是 Py3.9 的 gate 叫到 Py3.12 的 pytest，
`reset_gp_engine.py` 因缺 psutil 在收集期 `sys.exit(2)` → INTERNALERROR。
改成 `sys.executable -m <module>` 後，PATH 順序再也換不掉驗證基準。

**覆蓋邊界**：本檔攔截 `subprocess.run`，只驗證 gate 組出的 argv 與 fail-closed
行為，**不真的執行** ruff／mypy／pytest，不連網、不跑 pip-compile；不證明
`-m` 版本與 `requirements-ci.lock` 一致（由 CI 安裝後生成）。hook 是否為
版本控管內的單一來源由 D-039 的 `tests/test_precommit_hook_is_managed.py` 另守。
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest

REPO = Path(__file__).resolve().parent.parent
GATE_PATH = REPO / "scripts" / "precommit_gate.py"
EXPECTED_MODULES = ("ruff", "mypy", "pytest")


def _load_gate():
    """依路徑載入 gate（scripts/ 不是 package，且不在 sys.path 上）。"""
    spec = importlib.util.spec_from_file_location("precommit_gate_under_test", GATE_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _capture_argv(gate) -> tuple[int, list[list[str]]]:
    """跑 main() 但攔掉所有子行程，回傳 exit code 與三條 argv。"""
    calls: list[list[str]] = []

    def fake_run(argv, **_kwargs):
        calls.append(list(argv))
        return SimpleNamespace(returncode=0)

    with mock.patch.object(gate.subprocess, "run", side_effect=fake_run):
        rc = gate.main()
    return rc, calls


def _assert_all_bound(calls: list[list[str]]) -> None:
    """偵測器：三條 argv 都必須是 [sys.executable, "-m", <module>, ...]。"""
    assert len(calls) == 3, "gate 應呼叫三個工具，實際 %d 條：%r" % (len(calls), calls)
    for argv, module in zip(calls, EXPECTED_MODULES):
        assert argv[0] == sys.executable, (
            "%s 不是綁到 gate 直譯器：%r（sys.executable=%r）"
            % (module, argv[0], sys.executable)
        )
        assert argv[1:3] == ["-m", module], (
            "%s 不是以 -m 呼叫：%r" % (module, argv[:3])
        )


def test_three_tools_are_bound_to_the_gate_interpreter():
    gate = _load_gate()
    rc, calls = _capture_argv(gate)
    assert rc == 0, "攔截後 gate 應全綠，實際 exit %d" % rc
    _assert_all_bound(calls)
    # 反向再釘一次：沒有任何一條 argv 以裸命令名開頭。
    assert all(argv[0] not in EXPECTED_MODULES for argv in calls)


def test_exclusions_are_not_silently_dropped():
    """綁定方式改了，但排除邏輯一個字都不能少（R2：不靜默少跑）。"""
    gate = _load_gate()
    _, calls = _capture_argv(gate)
    pytest_args = calls[2]
    # argv 裡有兩個 "-m"：Python 的 "-m pytest" 與 pytest 自己的 marker 表達式。
    # 從模組名之後開始找，才不會把 "pytest" 當成排除表達式。
    marker_flag = pytest_args.index("-m", pytest_args.index("pytest") + 1)
    expression = pytest_args[marker_flag + 1]
    for marker in gate.EXCLUDED_MARKERS:
        assert "not " + marker in expression, (
            "排除 marker %s 不在 -m 表達式：%r" % (marker, expression)
        )
    flaky = gate.load_flaky()
    if flaky:
        k_expression = pytest_args[pytest_args.index("-k") + 1]
        for token in flaky:
            assert "not " + token in k_expression, (
                "flaky %s 不在 -k 表達式：%r" % (token, k_expression)
            )


def test_preflight_fails_closed_when_a_tool_module_is_missing():
    """直譯器缺工具時就該明確擋下，不能讓子行程炸成 INTERNALERROR。"""
    gate = _load_gate()
    with mock.patch.object(gate, "TOOL_MODULES", ("definitely_missing_tool_xyz",)):
        with mock.patch.object(
            gate.subprocess, "run", return_value=SimpleNamespace(returncode=0)
        ) as run_mock:
            rc = gate.main()
    assert rc == 2, "缺模組應 fail-closed 回 2，實際 %d" % rc
    assert not run_mock.called, "缺模組時不該還去呼叫工具"


def test_detector_bites_when_binding_is_removed():
    """負向自證：故意把綁定改回裸命令，_assert_all_bound 必須轉紅。"""
    gate = _load_gate()
    with mock.patch.object(
        gate, "tool_argv", side_effect=lambda module, *args: [module, *args]
    ):
        _, calls = _capture_argv(gate)
    assert calls[0][0] == "ruff", "負向注入沒生效，這條自證不可信：%r" % calls[0]
    with pytest.raises(AssertionError, match="不是綁到 gate 直譯器"):
        _assert_all_bound(calls)
    # 空集合也必須紅，避免護欄改天變成恆綠。
    with pytest.raises(AssertionError, match="應呼叫三個工具"):
        _assert_all_bound([])
