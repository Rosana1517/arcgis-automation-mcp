# -*- coding: utf-8 -*-
"""驗證 errors.py retry_transient 的行為。"""
from __future__ import annotations

import pytest

from arcgis_automation.errors import LLMPlanningError, retry_transient


def test_retry_transient_succeeds_on_first_try():
    """第一次呼叫成功應直接回傳結果。"""
    call_count = 0

    def fn():
        nonlocal call_count
        call_count += 1
        return "ok"

    assert retry_transient(fn) == "ok"
    assert call_count == 1


def test_retry_transient_retries_on_failure():
    """遇到 LLMPlanningError 應重試，最多 3 次後拋出最後一次例外。"""
    call_count = 0

    def fn():
        nonlocal call_count
        call_count += 1
        if call_count < 3:
            raise LLMPlanningError(f"attempt {call_count}")
        return "success"

    assert retry_transient(fn) == "success"
    assert call_count == 3


def test_retry_transient_raises_after_max_attempts():
    """超過最大重試次數應拋出最後一次的例外。"""
    call_count = 0

    def fn():
        nonlocal call_count
        call_count += 1
        raise LLMPlanningError(f"attempt {call_count}")

    with pytest.raises(LLMPlanningError, match="attempt 3"):
        retry_transient(fn)
    assert call_count == 3


def test_retry_transient_custom_log_fn_receives_calls():
    """自訂 _log_retry_fn 應收到每次重試的訊息。"""
    logs = []

    def fn():
        raise LLMPlanningError("transient error")

    def log_fn(msg):
        logs.append(msg)

    with pytest.raises(LLMPlanningError):
        retry_transient(fn, _log_retry_fn=log_fn)
    assert len(logs) == 2  # 2 次重試
    assert "重試 1/3" in logs[0]
    assert "重試 2/3" in logs[1]


def test_retry_transient_empty_log_fn_not_swallowed():
    """傳入空 lambda（falsy）不應 fallback 到 print。"""
    logs = []

    def fn():
        raise LLMPlanningError("transient error")

    def quiet_log(*a, **k):
        logs.append("called")

    with pytest.raises(LLMPlanningError):
        retry_transient(fn, _log_retry_fn=quiet_log)
    assert len(logs) == 2  # 空的 log_fn 仍被呼叫，而非 fallback 到 print
