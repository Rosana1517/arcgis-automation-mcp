# -*- coding: utf-8 -*-
"""SPEC v2.5 §24 Execution Queue 的 RuntimeLane + QueuePriority + Cancellation。

**預設＝per-runtime serialized lane**：同一個 GIS 引擎（arcpy_legacy／qgis）
一次只跑一個作業。SPEC §24 明寫「只有經實機證據才允許並行」——所以並行要靠
環境變數 `ARCGIS_RUNTIME_ALLOW_PARALLEL` 明確打開（背書責任落在開關的人身上），
預設序列化。

與 `workspace_lock`（WorkspaceLock）的分工：
- WorkspaceLock：同一**專案檔**不准並存 → 立刻報忙（兩個寫同一 .mxd＝使用者錯誤）。
- RuntimeLane：同一**引擎**不同專案 → 排隊序列化（合法工作，不該報錯，等它排到）。

QueuePriority 的作用域要誠實說清楚：
- **行程內**：高優先序（使用者盯著的可見模式 > 前景 > 一般 > 背景）先排到車道。
  workflow server 在單一行程內同時收多個請求時，這是真正會發生的爭用。
- **跨行程**：底層是 O_EXCL 鎖檔，沒有仲裁者，誰先輪詢到誰先得——優先序只寫進
  鎖檔供診斷，不保證跨行程順序。要跨行程嚴格優先序需要常駐 broker（§32），
  不在本模組範圍，故在此如實標記而非假裝做到。

Cancellation：排隊等待期間可用 `CancelToken` 取消；取消發生在進入引擎之前，
保證無任何 GIS 副作用。
"""
from __future__ import annotations

import itertools
import os
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager, nullcontext
from datetime import datetime, timezone
from enum import IntEnum
from pathlib import Path
from typing import Any, ContextManager

from arcgis_automation import file_mutex
from arcgis_automation.errors import RuntimeLaneCancelled, RuntimeLaneTimeout
from arcgis_automation.workspace_lock import lock_dir

LANE_WAIT_ENV = "ARCGIS_RUNTIME_LANE_WAIT"
PARALLEL_ENV = "ARCGIS_RUNTIME_ALLOW_PARALLEL"
# 排隊等待：GP 作業可能數分鐘，預設等 10 分鐘而不是立刻逾時——序列化的前提
# 就是「等前一個跑完」，太短的逾時會把正常排隊誤判成失敗。
_DEFAULT_WAIT = 600.0
_POLL_INTERVAL = 0.05
_UNKNOWN = "unknown"

_TRUE = frozenset({"1", "true", "yes", "on"})


class QueuePriority(IntEnum):
    """數字越大越急。可見模式最急（使用者正盯著視窗等圖層出現）。"""

    BACKGROUND = 0
    NORMAL = 10
    FOREGROUND = 20
    VISIBLE = 30


class CancelToken:
    """排隊取消旗標；跨執行緒安全（包一層 threading.Event）。"""

    def __init__(self) -> None:
        self._event = threading.Event()

    def cancel(self) -> None:
        self._event.set()

    @property
    def cancelled(self) -> bool:
        return self._event.is_set()


class _Gate:
    """單一 runtime 的行程內優先序閘門。"""

    def __init__(self) -> None:
        self.cond = threading.Condition()
        self.waiters: list[tuple[int, int]] = []   # (-priority, seq)，排序後最前＝最急
        self.turn_taken = False                     # 本行程是否已有人持車道的「輪次」


_GATES: dict[str, _Gate] = {}
_GATES_LOCK = threading.Lock()
_SEQ = itertools.count()


def _gate(runtime_id: str) -> _Gate:
    with _GATES_LOCK:
        return _GATES.setdefault(runtime_id, _Gate())


def _normalize(runtime_id: str) -> str:
    return (runtime_id or "").strip() or _UNKNOWN


def lane_path(runtime_id: str) -> Path:
    """該 runtime 的車道鎖檔路徑（診斷用）。前綴 `runtime:` 確保永遠不會和
    workspace_lock 的專案鍵雜湊相撞。"""
    key = "runtime:" + os.path.normcase(_normalize(runtime_id))
    return lock_dir() / file_mutex.digest_name(key, ".lane")


def parallel_allowed() -> bool:
    """只有實機證據背書後才該設這個環境變數（SPEC §24）。"""
    return os.environ.get(PARALLEL_ENV, "").strip().lower() in _TRUE


def _resolve_wait(timeout: float | None) -> float:
    if timeout is not None:
        return max(0.0, float(timeout))
    raw = os.environ.get(LANE_WAIT_ENV, "").strip()
    try:
        return max(0.0, float(raw)) if raw else _DEFAULT_WAIT
    except ValueError:
        return _DEFAULT_WAIT


def _payload(runtime_id: str, priority: QueuePriority, purpose: str) -> dict[str, Any]:
    return {
        "pid": os.getpid(),
        "runtime": runtime_id,
        "priority": int(priority),
        "purpose": purpose or "",
        "acquired_at": datetime.now(timezone.utc).isoformat(),
        "host": file_mutex.host_name(),
    }


def _check_cancelled(cancel_token: CancelToken | None, runtime_id: str) -> None:
    if cancel_token is not None and cancel_token.cancelled:
        raise RuntimeLaneCancelled(
            "執行在排隊階段被取消（引擎「%s」的 runtime 車道）" % runtime_id)


def _busy_message(runtime_id: str, holder: dict[str, Any]) -> str:
    purpose = str(holder.get("purpose") or "").strip()
    source = ("來源：工作流「%s」" % purpose) if purpose else "另一個作業"
    return ("GIS 引擎「%s」正在執行%s，一次只能跑一個；排隊等待逾時。\n"
            "請等它結束後再執行，或稍後重試。" % (runtime_id, source))


def _enter_turn(gate: _Gate, ticket: tuple[int, int], deadline: float,
                cancel_token: CancelToken | None, runtime_id: str) -> None:
    """行程內：等到自己是最急的等待者、且沒有人持輪次，才取得輪次。"""
    with gate.cond:
        gate.waiters.append(ticket)
        gate.waiters.sort()
        try:
            while gate.turn_taken or gate.waiters[0] != ticket:
                _check_cancelled(cancel_token, runtime_id)
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise RuntimeLaneTimeout(
                        "等不到引擎「%s」的 runtime 車道（行程內排隊逾時）" % runtime_id)
                gate.cond.wait(min(_POLL_INTERVAL, remaining))
            gate.turn_taken = True
            gate.waiters.remove(ticket)
        except BaseException:
            if ticket in gate.waiters:
                gate.waiters.remove(ticket)
            gate.cond.notify_all()
            raise


def _leave_turn(gate: _Gate, ticket: tuple[int, int]) -> None:
    with gate.cond:
        gate.turn_taken = False
        gate.cond.notify_all()


def _acquire_cross_process(runtime_id: str, priority: QueuePriority, purpose: str,
                           deadline: float, cancel_token: CancelToken | None) -> Path:
    """跨行程序列化：O_EXCL 鎖檔＋stale 回收，等到拿到車道或逾時／被取消。"""
    path = lane_path(runtime_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    while True:
        payload = _payload(runtime_id, priority, purpose)
        if file_mutex.try_create(path, payload):
            file_mutex.mark_held(path)
            return path
        holder = file_mutex.read_holder(path)
        if file_mutex.is_stale(holder) and file_mutex.reclaim(path):
            if file_mutex.try_create(path, payload):
                file_mutex.mark_held(path)
                return path
        _check_cancelled(cancel_token, runtime_id)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise RuntimeLaneTimeout(_busy_message(runtime_id, holder))
        time.sleep(min(_POLL_INTERVAL, remaining))


@contextmanager
def runtime_lane(runtime_id: str, *, priority: QueuePriority = QueuePriority.NORMAL,
                 timeout: float | None = None, cancel_token: CancelToken | None = None,
                 purpose: str = "") -> Iterator[Path | None]:
    """取得 per-runtime 序列化車道。

    並行模式（實機證據背書、`ARCGIS_RUNTIME_ALLOW_PARALLEL` 開）直接放行、不序列化。
    否則：先排行程內優先序、再取跨行程鎖，兩階段都尊重 timeout 與 cancel_token。
    逾時拋 `RuntimeLaneTimeout`、取消拋 `RuntimeLaneCancelled`（皆在進引擎前）。
    """
    if parallel_allowed():
        yield None
        return
    runtime_id = _normalize(runtime_id)
    deadline = time.monotonic() + _resolve_wait(timeout)
    gate = _gate(runtime_id)
    ticket = (-int(priority), next(_SEQ))
    _enter_turn(gate, ticket, deadline, cancel_token, runtime_id)
    acquired: Path | None = None
    try:
        acquired = _acquire_cross_process(runtime_id, priority, purpose,
                                          deadline, cancel_token)
        yield acquired
    finally:
        if acquired is not None:
            file_mutex.release(acquired)
        _leave_turn(gate, ticket)


def maybe_runtime_lane(runtime_id: str, *, priority: QueuePriority = QueuePriority.NORMAL,
                       timeout: float | None = None,
                       cancel_token: CancelToken | None = None,
                       purpose: str = "") -> ContextManager[Any]:
    """runtime 為空時回 nullcontext（離線示範不序列化）；否則回真正的車道。"""
    if not (runtime_id or "").strip():
        return nullcontext()
    return runtime_lane(runtime_id, priority=priority, timeout=timeout,
                        cancel_token=cancel_token, purpose=purpose)


__all__ = ["CancelToken", "LANE_WAIT_ENV", "PARALLEL_ENV", "QueuePriority",
           "lane_path", "maybe_runtime_lane", "parallel_allowed", "runtime_lane"]
