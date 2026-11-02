# -*- coding: utf-8 -*-
"""SPEC v2.5 §24 Execution Queue 的 per-project 互斥鎖（WorkspaceLock 那一段）。

**這是 per-project 互斥，不是優先級佇列。** 同一個專案檔同時只能有一個執行在
寫它——拿不到鎖**立刻**報忙（不排隊）：使用者按了執行卻靜默卡住，比明確說
「另一個執行正在用這個專案」更糟。排隊序列化那段是 `runtime_lane`（RuntimeLane）。

為什麼粒度是**專案檔**而不是工作區資料夾：真正被爭用的是專案檔本身（ArcGIS
schema lock 與存檔）。鎖整個資料夾會把「同一資料夾兩個不同 .mxd 併發編輯」
這種正常工作一起序列化掉。

底層的 O_EXCL 鎖檔、pid 存活回收、rename 防 ABA 都在 `file_mutex`（與
`runtime_lane` 共用的單一真相）；本模組只負責「鍵＝專案檔」與「立刻報忙」。
"""
from __future__ import annotations

import os
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, NamedTuple

from arcgis_automation import file_mutex
from arcgis_automation.errors import WorkspaceBusyError

# 鎖檔目錄：%LOCALAPPDATA%\ArcGISAutomation\locks（可用環境變數覆寫，測試必需）。
# 刻意不放進使用者 workspace——那會污染 GIS 資料夾，還可能落在
# ARCGIS_WORKSPACE_ROOT 邊界政策之外（composition_root 那套是 fail-closed）。
LOCK_DIR_ENV = "ARCGIS_LOCK_DIR"
# 等待秒數：預設 0.0 = 立刻報忙。
WAIT_ENV = "ARCGIS_WORKSPACE_LOCK_WAIT"
_DEFAULT_WAIT = 0.0
_POLL_INTERVAL = 0.05
_NO_PROJECT_KEY = "@no-project"


class LockHandle(NamedTuple):
    """成功取得的鎖。`key` 是正規化後的專案鍵，`path` 是鎖檔路徑（診斷用）。"""

    key: str
    path: Path
    project: str
    purpose: str
    acquired_at: str


def lock_key(project_path: str) -> str:
    """專案檔的正規化鎖鍵。

    `normcase` 必要：Windows 路徑大小寫不敏感，`C:\\a.mxd` 與 `c:\\A.MXD` 必須
    是同一個鍵，否則大小寫不同的同一條路徑會各自拿到一把鎖，互斥形同虛設。
    """
    raw = (project_path or "").strip()
    if not raw:
        return _NO_PROJECT_KEY
    return os.path.normcase(os.path.realpath(raw))


def lock_dir() -> Path:
    """鎖檔所在目錄（`ARCGIS_LOCK_DIR` 可覆寫）。"""
    override = os.environ.get(LOCK_DIR_ENV, "").strip()
    if override:
        return Path(override)
    base = os.environ.get("LOCALAPPDATA", "").strip() or str(Path.home())
    return Path(base) / "ArcGISAutomation" / "locks"


def lock_path(project_path: str) -> Path:
    """該專案對應的鎖檔路徑；公開給診斷與測試用（「到底是誰擋住我」）。"""
    return lock_dir() / file_mutex.digest_name(lock_key(project_path), ".lock")


def _payload(project: str, purpose: str) -> dict[str, Any]:
    return {
        "pid": os.getpid(),
        "project": project or "",
        "purpose": purpose or "",
        "acquired_at": datetime.now(timezone.utc).isoformat(),
        "host": file_mutex.host_name(),
    }


def _resolve_wait(timeout: float | None) -> float:
    if timeout is not None:
        return max(0.0, float(timeout))
    raw = os.environ.get(WAIT_ENV, "").strip()
    try:
        return max(0.0, float(raw)) if raw else _DEFAULT_WAIT
    except ValueError:
        return _DEFAULT_WAIT


def _format_when(value: Any) -> str:
    try:
        stamp = datetime.fromisoformat(str(value))
    except (TypeError, ValueError):
        return "時間不明"
    if stamp.tzinfo is not None:
        stamp = stamp.astimezone()
    return stamp.strftime("%H:%M:%S")


def _busy_message(project_path: str, holder: dict[str, Any]) -> str:
    """給使用者直接看的忙線訊息（不含英文類名，GUI 原樣顯示 str(exc)）。"""
    raw = str(holder.get("project") or project_path or "")
    name = os.path.basename(raw) or "（未指定專案）"
    purpose = str(holder.get("purpose") or "").strip()
    source = ("來源：工作流「%s」" % purpose) if purpose else "未記錄來源"
    return ("另一個執行正在使用這個工作區：%s\n"
            "開始於 %s（%s）。\n"
            "請等它結束後再執行；若是上次異常結束留下的，稍後重試會自動清除。"
            % (name, _format_when(holder.get("acquired_at")), source))


@contextmanager
def workspace_lock(project_path: str, *, timeout: float | None = None,
                   purpose: str = "") -> Iterator[LockHandle]:
    """取得專案的互斥鎖；拿不到時拋 `WorkspaceBusyError`（訊息可直接顯示）。

    timeout=None 時讀 `ARCGIS_WORKSPACE_LOCK_WAIT`（預設 0.0）。0.0 表示**立刻**
    報忙、不排隊。大於 0 時以短睡眠輪詢直到逾時。
    """
    path = lock_path(project_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + _resolve_wait(timeout)
    holder: dict[str, Any] = {}
    while True:
        if file_mutex.try_create(path, _payload(project_path, purpose)):
            break
        holder = file_mutex.read_holder(path)
        if file_mutex.is_stale(holder) and file_mutex.reclaim(path):
            # 只回收一次：搬走 stale 檔後重試一次，仍失敗就當別人搶先，不再循環。
            if file_mutex.try_create(path, _payload(project_path, purpose)):
                break
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise WorkspaceBusyError(_busy_message(project_path, holder))
        time.sleep(min(_POLL_INTERVAL, remaining))

    file_mutex.mark_held(path)
    stored = file_mutex.read_holder_once(path)
    handle = LockHandle(key=lock_key(project_path), path=path,
                        project=stored.get("project", "") or "",
                        purpose=stored.get("purpose", "") or "",
                        acquired_at=stored.get("acquired_at", "") or "")
    try:
        yield handle
    finally:
        file_mutex.release(path)


__all__ = ["LOCK_DIR_ENV", "WAIT_ENV", "LockHandle", "lock_dir", "lock_key",
           "lock_path", "workspace_lock"]
