# -*- coding: utf-8 -*-
"""SPEC v2.5 §24 Execution Queue 的最小可用版本：per-project 互斥鎖。

**這是 per-project 互斥，不是優先級佇列。** §24 的完整版還有 `RuntimeLane`
（可見模式／背景模式分流）與 `QueuePriority`（排隊優先序），本模組只做
`WorkspaceLock` 那一段——「同一個專案檔同時只能有一個執行在寫它」。

為什麼粒度是**專案檔**而不是工作區資料夾：真正被爭用的是專案檔本身（ArcGIS
schema lock 與存檔）。鎖整個資料夾會把「同一資料夾兩個不同 .mxd 併發編輯」
這種正常工作一起序列化掉，等於用互斥換掉一個本來不會壞的情境。

為什麼是**作業系統檔案鎖**而不是 `threading.Lock`：GUI 與 workflow server 是
兩個獨立行程（`workflow_server.py` 自己 `app.run()`，GUI 端不啟動 server），
行程內的鎖對另一個行程完全沒有約束力。

為什麼是 `O_EXCL` 鎖檔而不是第三方套件：`pyproject.toml` 的
`dependencies = []` 是硬約束（`tests/test_optional_extras.py` 會機械比對）。

行程被殺會留下 stale 鎖檔——用 **pid 存活檢查**回收，不用 mtime TTL：一條跑
40 分鐘的 buffer 會超過任何合理的 TTL，誤判 stale 等於直接打破互斥。
"""
from __future__ import annotations

import atexit
import contextlib
import hashlib
import itertools
import json
import os
import sys
import time
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, NamedTuple

from arcgis_automation.errors import WorkspaceBusyError

# 鎖檔目錄：%LOCALAPPDATA%\ArcGISAutomation\locks（可用環境變數覆寫，測試必需）。
# 刻意不放進使用者 workspace——那會污染 GIS 資料夾，還可能落在
# ARCGIS_WORKSPACE_ROOT 邊界政策之外（composition_root 那套是 fail-closed）。
LOCK_DIR_ENV = "ARCGIS_LOCK_DIR"
# 等待秒數：預設 0.0 = 立刻報忙。使用者按了執行卻靜默卡住 40 秒，比明確說
# 「另一個執行正在用這個專案」更糟。
WAIT_ENV = "ARCGIS_WORKSPACE_LOCK_WAIT"
_DEFAULT_WAIT = 0.0
_POLL_INTERVAL = 0.05
_SETTLE = 0.5
_NO_PROJECT_KEY = "@no-project"
_GRAVEYARD = itertools.count()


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
    digest = hashlib.sha1(lock_key(project_path).encode("utf-8")).hexdigest()[:16]
    return lock_dir() / (digest + ".lock")


def _pid_alive(pid: int) -> bool:
    """探測行程是否還活著。

    ⚠️ Windows 上**絕對不能**用 `os.kill(pid, 0)`：Python 在那裡不是送 signal 0，
    而是呼叫 `TerminateProcess`——會真的把那個行程殺掉（等於「檢查鎖」這個動作
    本身就會謀殺鎖的持有者）。只能用 OpenProcess + WaitForSingleObject。
    """
    if sys.platform == "win32":
        return _pid_alive_windows(pid)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:      # 存在，只是不屬於我們
        return True
    return True


def _pid_alive_windows(pid: int) -> bool:
    import ctypes

    synchronize = 0x00100000
    wait_timeout = 0x102
    kernel32 = ctypes.windll.kernel32          # type: ignore[attr-defined]
    handle = kernel32.OpenProcess(synchronize, False, pid)
    if not handle:                             # 開不了 → 行程不存在
        return False
    try:
        return kernel32.WaitForSingleObject(handle, 0) == wait_timeout
    finally:
        kernel32.CloseHandle(handle)


def _read_holder_once(path: Path) -> dict[str, Any]:
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _read_holder(path: Path) -> dict[str, Any]:
    """讀鎖檔內容；讀不到／不是合法 JSON 物件一律回空 dict（呼叫端視為 stale）。

    `_SETTLE` 這段等待是必要的：`O_EXCL` 是「先建檔、再寫內容」，剛建好的那幾
    微秒檔案是空的。此時讀到空檔若直接判 stale，後到的人會把先到者的鎖刪掉再
    自己建一把——兩個人同時持鎖，互斥當場失效。真的損毀的檔案讀再久都是空的，
    等滿 `_SETTLE` 就照 stale 處理（否則一個壞檔會把專案永久鎖死）。
    """
    deadline = time.monotonic() + _SETTLE
    while True:
        holder = _read_holder_once(path)
        if holder or not path.exists() or time.monotonic() >= deadline:
            return holder
        time.sleep(0.01)


def _is_stale(holder: dict[str, Any]) -> bool:
    """pid 已不存在 → stale。鎖檔損毀／讀不到 → 也算 stale。

    後者必要：一個壞掉的鎖檔若不算 stale，就變成永久鎖死，只能靠使用者手動
    刪檔才能再執行——那比偶發的併發寫入更難排查。
    """
    if not holder:
        return True
    pid = holder.get("pid")
    if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0:
        return True
    return not _pid_alive(pid)


def _host_name() -> str:
    """記錄機器名：鎖檔可能被放在共用磁碟上，出事時要分得出是哪一台。"""
    return os.environ.get("COMPUTERNAME") or os.environ.get("HOSTNAME") or ""


def _payload(project: str, purpose: str) -> dict[str, Any]:
    return {
        "pid": os.getpid(),
        "project": project or "",
        "purpose": purpose or "",
        "acquired_at": datetime.now(timezone.utc).isoformat(),
        "host": _host_name(),
    }


def _try_create(path: Path, payload: dict[str, Any]) -> bool:
    """`O_EXCL` 建鎖檔；已存在回 False（不拋例外，交給呼叫端判斷是否 stale）。"""
    try:
        fd = os.open(str(path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        return False
    try:
        os.write(fd, json.dumps(payload, ensure_ascii=True).encode("utf-8"))
    finally:
        os.close(fd)
    return True


_HELD: set[str] = set()


def _reclaim(path: Path) -> bool:
    """把 stale 鎖檔**原子地改名**帶走；改名成功才算搶到回收權。

    直接 `unlink` 再建立有 ABA 漏洞：A 判定 stale 之後、unlink 之前，B 可能
    已經回收並建立了自己的鎖，A 的 unlink 就把 B 剛拿到的鎖刪掉——兩者同時
    持鎖，正是這個模組要防的事故。rename 到唯一名稱是原子的，而且只有真的
    搬走檔案的那一方會成功；搬不動（別人先搬了）就回 False，讓呼叫端重試。
    """
    grave = path.with_name("%s.stale.%d.%d" % (path.name, os.getpid(), next(_GRAVEYARD)))
    try:
        os.rename(str(path), str(grave))
    except OSError:
        return False
    with contextlib.suppress(OSError):
        os.unlink(str(grave))
    return True


def _release(path: Path) -> None:
    _HELD.discard(str(path))
    with contextlib.suppress(OSError):
        os.unlink(str(path))


@atexit.register
def _release_all() -> None:
    """行程正常結束時兜底解鎖；被強殺時留下的鎖由下一次的 pid 檢查回收。"""
    for held in list(_HELD):
        with contextlib.suppress(OSError):
            os.unlink(held)
        _HELD.discard(held)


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


@contextlib.contextmanager
def workspace_lock(project_path: str, *, timeout: float | None = None,
                   purpose: str = "") -> Iterator[LockHandle]:
    """取得專案的互斥鎖；拿不到時拋 `WorkspaceBusyError`（訊息可直接顯示）。

    timeout=None 時讀 `ARCGIS_WORKSPACE_LOCK_WAIT`（預設 0.0）。0.0 表示**立刻**
    報忙、不排隊：明確的錯誤訊息比靜默卡住好。大於 0 時以短睡眠輪詢直到逾時。
    """
    path = lock_path(project_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    wait = _resolve_wait(timeout)
    deadline = time.monotonic() + wait
    holder: dict[str, Any] = {}
    while True:
        if _try_create(path, _payload(project_path, purpose)):
            break
        holder = _read_holder(path)
        if _is_stale(holder) and _reclaim(path):
            # 只回收一次：搬走 stale 檔後重試一次，仍失敗就當別人搶先，不再循環。
            if _try_create(path, _payload(project_path, purpose)):
                break
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise WorkspaceBusyError(_busy_message(project_path, holder))
        time.sleep(min(_POLL_INTERVAL, remaining))

    _HELD.add(str(path))
    stored = _read_holder_once(path)
    handle = LockHandle(key=lock_key(project_path), path=path,
                        project=stored.get("project", "") or "",
                        purpose=stored.get("purpose", "") or "",
                        acquired_at=stored.get("acquired_at", "") or "")
    try:
        yield handle
    finally:
        _release(path)
