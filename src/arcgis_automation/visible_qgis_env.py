# -*- coding: utf-8 -*-
"""可見模式的**環境準備**：找到 QGIS 桌面主程式、取得完整 OSGeo4W 環境。

為什麼要單獨一支：這部分全是「跟 Windows／cmd／codepage 打交道」的髒活，
和「送指令給 QGIS」的生命週期管理是兩件事，混在一起會讓兩邊都難讀。

**為什麼一定要先跑 `o4w_env.bat`**（2026-10-31 在 QGIS 3.44.15 實測）：
直接跑 `qgis-ltr-bin.exe` 缺 OSGeo4W 環境 → Python 支援不載入，QGIS 彈
「Couldn't load SIP module / No module named 'qgis'」，**GUI 看起來完全正常
但 `--code` 靜默無效**——是最典型的假綠燈。跑完會拿到 246 個環境變數
（含 `PYTHONHOME`、`QGIS_PREFIX_PATH`、`QT_PLUGIN_PATH`、`PROJ_DATA`）。
"""
from __future__ import annotations

import os
import subprocess
import tempfile

_GUI_RELPATHS = ("bin\\qgis-ltr-bin.exe", "bin\\qgis-bin.exe", "bin\\qgis.exe")

_ENV_CACHE: dict[str, dict[str, str]] = {}


class VisibleQgisError(RuntimeError):
    """可見模式無法啟動或指令執行失敗。"""


def find_gui_exe(qgis_root: str, isfile=os.path.isfile) -> str:
    """在安裝根目錄下定位 QGIS 桌面主程式。"""
    for rel in _GUI_RELPATHS:
        candidate = os.path.join(qgis_root, rel)
        if isfile(candidate):
            return candidate
    raise VisibleQgisError("在 %s 下找不到 QGIS 桌面主程式（%s）"
                           % (qgis_root, " / ".join(_GUI_RELPATHS)))


def _decode_console(raw: bytes) -> str:
    """解 `set` 的輸出。**這是「要拿去執行的資料」，不是顯示文字**。

    因此（與 `qgis_geoprocessing._decode_output` 的寬鬆策略刻意不同）：
    解不出來就拋錯，**不提供任何「總會成功」的保底碼頁**。cp437／latin-1
    對任意位元組都能解，看起來永遠不會失敗，實際是把 `C:\\Program Files`
    解成 `C:\\Program Filés` 這種「合法但錯」的字串，再拿去啟動 QGIS——
    錯誤會在幾百行外以「找不到程式」的形式出現。
    """
    if isinstance(raw, str):
        return raw
    if not raw:
        return ""
    for encoding in ("utf-8", "mbcs", "cp950"):
        try:
            return raw.decode(encoding)
        except (UnicodeDecodeError, LookupError):
            continue
    raise VisibleQgisError(
        "無法解碼 o4w_env.bat 的輸出（%d bytes）；"
        "環境變數會因此損壞，拒絕以猜測值啟動 QGIS" % len(raw))


def _long_path(path: str) -> str:
    """把 8.3 短檔名展開成長檔名。

    `o4w_env.bat` 設的 PATH 是 **短檔名**形式
    （`C:\\PROGRA~1\\QGIS34~1.15\\bin`），直接跟長檔名比對永遠不相等——
    這個檢查若寫錯就會把正常安裝判成「o4w_env 沒有正確執行」。
    """
    try:
        import ctypes
        buf = ctypes.create_unicode_buffer(32768)
        length = ctypes.windll.kernel32.GetLongPathNameW(path, buf, 32768)
        if 0 < length < 32768:
            return buf.value
    except Exception:  # noqa: BLE001 — 非 Windows 或 API 失敗就退回原字串
        pass
    return path


def _normalize(path: str) -> str:
    return os.path.normcase(os.path.normpath(_long_path(path)))


def _validate_env(env: dict[str, str], qgis_root: str) -> None:
    """語意驗證：解碼「成功」不等於內容正確，關鍵變數要指到真實存在的路徑。"""
    pythonhome = env.get("PYTHONHOME") or ""
    if not pythonhome:
        raise VisibleQgisError("o4w_env.bat 沒有設定 PYTHONHOME，"
                               "QGIS 的 Python 支援會載入失敗")
    if not os.path.isdir(pythonhome):
        raise VisibleQgisError(
            "PYTHONHOME 指向不存在的目錄：%r——環境變數解碼可能出錯，"
            "拒絕以這個環境啟動 QGIS" % pythonhome)
    bin_dir = _normalize(os.path.join(qgis_root, "bin"))
    parts = [p for p in (env.get("PATH") or "").split(os.pathsep) if p]
    if not any(_normalize(p) == bin_dir for p in parts):
        raise VisibleQgisError(
            "PATH 裡沒有 QGIS 的 bin 目錄（%s）——o4w_env.bat 沒有正確執行"
            % bin_dir)


def _env_cache_key(qgis_root: str) -> str:
    """快取 key 含主程式 mtime：QGIS 升級後環境變數會變，不能沿用舊的。"""
    try:
        stat = os.stat(find_gui_exe(qgis_root))
        return "%s|%d|%d" % (qgis_root, stat.st_mtime_ns, stat.st_size)
    except (OSError, VisibleQgisError):
        return qgis_root


def osgeo_env(qgis_root: str) -> dict[str, str]:
    """執行 `o4w_env.bat` 取得完整 OSGeo4W 環境（含 PYTHONHOME）。

    三個實測踩過的坑：
    - 不能寫成 `cmd /c 'call "..." && set'`：引號會被 cmd 解析掉，抓回 0 個
      變數，QGIS 用空環境啟動直接 `0xC0000005` 崩潰。
    - 暫存 .bat 要放 `%TEMP%`（ASCII 路徑）：專案路徑含中文，cp950 console
      下 cmd.exe 會誤解析。
    - .bat 內容**只用 ASCII**：路徑經環境變數 `O4W_ENV` 間接傳入，bat 本身
      一行 ASCII 到底。這樣不必猜「該用 mbcs 還是 ascii 寫檔」——猜錯就是
      `UnicodeEncodeError`（QGIS 裝在中文路徑時）或靜默 0 變數。
    """
    key = _env_cache_key(qgis_root)
    cached = _ENV_CACHE.get(key)
    if cached is not None:
        return dict(cached)

    env_bat = os.path.join(qgis_root, "bin", "o4w_env.bat")
    if not os.path.isfile(env_bat):
        raise VisibleQgisError("找不到 o4w_env.bat：%s" % env_bat)

    handle, bat_path = tempfile.mkstemp(suffix=".bat", dir=tempfile.gettempdir())
    os.close(handle)
    try:
        with open(bat_path, "w", encoding="ascii", newline="\r\n") as stream:
            stream.write("@echo off\n")
            stream.write('call "%O4W_ENV%"\n')
            stream.write("set\n")
        proc = subprocess.run(["cmd", "/c", bat_path],
                              capture_output=True, check=False,
                              env=dict(os.environ, O4W_ENV=env_bat))
    finally:
        try:
            os.remove(bat_path)
        except OSError:
            pass

    env: dict[str, str] = {}
    for line in _decode_console(proc.stdout or b"").splitlines():
        if "=" in line:
            name, value = line.split("=", 1)
            if name:
                env[name] = value
    _validate_env(env, qgis_root)
    _ENV_CACHE[key] = dict(env)
    return env
