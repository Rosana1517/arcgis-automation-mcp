# -*- coding: utf-8 -*-
"""跨行程檔案互斥的低階原語——`workspace_lock`（§24 WorkspaceLock）與
`runtime_lane`（§24 RuntimeLane）共用的單一真相。

為什麼要抽出來：這兩個鎖的**取得策略不同**（WorkspaceLock 立刻報忙、
RuntimeLane 排隊等待），但底層的「O_EXCL 建檔 + pid 存活回收 stale + rename
防 ABA」是同一套且極度講究時序。複製一份到兩個檔案，等於把最難寫對的併發
程式碼複製兩份——改一邊忘另一邊就是事故。所以原語在此集中，取得迴圈各自
實作於上層。

⚠️ Windows 專屬陷阱見 `pid_alive`：**絕不能**用 `os.kill(pid, 0)`。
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
from pathlib import Path
from typing import Any

# `O_EXCL` 是「先建檔、再寫內容」，剛建好的那幾微秒檔案是空的。讀到空檔不能
# 直接判 stale（否則後到者會把先到者的鎖刪掉），等滿這段才照 stale 處理。
SETTLE = 0.5
_GRAVEYARD = itertools.count()
_HELD: set[str] = set()


def digest_name(key: str, suffix: str) -> str:
    """把任意鍵（專案路徑／runtime id）雜湊成固定長度檔名，避免非法字元與過長。"""
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:16] + suffix


def host_name() -> str:
    """記錄機器名：鎖檔可能被放在共用磁碟上，出事時要分得出是哪一台。"""
    return os.environ.get("COMPUTERNAME") or os.environ.get("HOSTNAME") or ""


def pid_alive(pid: int) -> bool:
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


def read_holder_once(path: Path) -> dict[str, Any]:
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def read_holder(path: Path) -> dict[str, Any]:
    """讀鎖檔內容；讀不到／不是合法 JSON 物件一律回空 dict（呼叫端視為 stale）。

    `SETTLE` 這段等待是必要的（見模組說明）。真的損毀的檔案讀再久都是空的，
    等滿 `SETTLE` 就照 stale 處理（否則一個壞檔會把資源永久鎖死）。
    """
    deadline = time.monotonic() + SETTLE
    while True:
        holder = read_holder_once(path)
        if holder or not path.exists() or time.monotonic() >= deadline:
            return holder
        time.sleep(0.01)


def is_stale(holder: dict[str, Any]) -> bool:
    """pid 已不存在 → stale。鎖檔損毀／讀不到 → 也算 stale。

    後者必要：一個壞掉的鎖檔若不算 stale，就變成永久鎖死，只能靠使用者手動
    刪檔才能再執行——那比偶發的併發寫入更難排查。
    """
    if not holder:
        return True
    pid = holder.get("pid")
    if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0:
        return True
    return not pid_alive(pid)


def try_create(path: Path, payload: dict[str, Any]) -> bool:
    """`O_EXCL` 建鎖檔；已存在／被並行行程搶先時回 False（不拋例外）。

    Windows 上兩個行程同時 `O_EXCL` 建同一把鎖時，後到者除了
    `FileExistsError` 還可能拿到 `PermissionError`（WinError 5／sharing
    violation）——那是**競爭**，不是權限設定錯誤。舊版只 catch
    `FileExistsError`，例外會一路冒泡讓子行程 crash；`_acquire_cross_process`
    與 `workspace_lock` 的 while 都只處理「回 False」，沒人接得住。因此這裡
    把 `PermissionError` 也當成「沒搶到」，交給上層的 deadline／timeout 與
    cancel_token 收尾（見 D-041 的紅綠驗證）。

    ⚠️ 語意邊界：若父目錄**真的**沒有寫入權限，`os.open` 同樣會拋
    `PermissionError`，最終會被上層報成 busy／timeout 而非權限錯誤。這是
    刻意接受的限制——與其讓子行程 crash，不如讓既有逾時機制收尾；要診斷
    請檢查鎖目錄 ACL。`FileNotFoundError` 等其他 OSError 仍照常拋出。
    """
    try:
        fd = os.open(str(path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except (FileExistsError, PermissionError):
        return False
    try:
        os.write(fd, json.dumps(payload, ensure_ascii=True).encode("utf-8"))
    finally:
        os.close(fd)
    return True


def reclaim(path: Path) -> bool:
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


def mark_held(path: Path) -> None:
    _HELD.add(str(path))


def release(path: Path) -> None:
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


__all__ = ["SETTLE", "digest_name", "host_name", "pid_alive", "read_holder",
           "read_holder_once", "is_stale", "try_create", "reclaim",
           "mark_held", "release"]
