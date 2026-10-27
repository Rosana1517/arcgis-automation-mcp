# -*- coding: utf-8 -*-
"""桌面 GUI 啟動器：一鍵開啟「原生視窗」版真機聯動測控台。

使用方式（最終用戶）：
  雙擊 `gui-redesign\\bridge\\start_console.bat`——
  彈出原生視窗（Edge WebView2 渲染，無瀏覽器、無需輸入 localhost），
  標題列即測控台；關閉視窗 = 停止橋接。

設計要點：
- 橋接子行程用「當前解釋器」啟動（run_bridge.py，只依賴標準庫）；
- 埠 8765 已被佔用（已有橋接在跑）→ 直接復用，不重複啟動；
- 等待 /api/environment 就緒最多 90s（真機 ArcPy 冷探測），超時如實報錯；
- pywebview 不可用時降級：開系統預設瀏覽器 + 前台保活（bat 視窗留錯誤資訊）；
- 本檔 ≤300 行（test_file_size_limit.py 掃描全專案 .py）。
"""
from __future__ import annotations

import subprocess
import sys
import time
import urllib.request
from pathlib import Path

BRIDGE_DIR = Path(__file__).resolve().parent
REPO_ROOT = BRIDGE_DIR.parent.parent
RUN_BRIDGE = BRIDGE_DIR / "run_bridge.py"

PORT = 8765
BASE = "http://127.0.0.1:%d" % PORT
CONSOLE_URL = BASE + "/?bridge=1"
WINDOW_TITLE = "ArcGIS 自動化 · 真機聯動測控台"
WINDOW_SIZE = (1560, 980)
MIN_SIZE = (1080, 680)
READY_TIMEOUT_S = 90


def _bridge_alive() -> bool:
    try:
        with urllib.request.urlopen(BASE + "/api/environment", timeout=3) as r:
            return r.status == 200
    except Exception:
        return False


def _start_bridge() -> subprocess.Popen:
    proc = subprocess.Popen(
        [sys.executable, str(RUN_BRIDGE)],
        cwd=str(REPO_ROOT),
        creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
    print("[console] 橋接子行程已啟動 (pid=%s)" % proc.pid)
    return proc


def _wait_ready() -> bool:
    t0 = time.time()
    while time.time() - t0 < READY_TIMEOUT_S:
        if _bridge_alive():
            print("[console] 橋接就緒（%.1fs）" % (time.time() - t0))
            return True
        time.sleep(1.0)
    return False


def _open_native_window() -> int:
    """pywebview + Edge WebView2 原生視窗；回傳離開碼。"""
    import webview  # 延遲 import：降級路徑不依賴它

    window = webview.create_window(
        WINDOW_TITLE, CONSOLE_URL,
        width=WINDOW_SIZE[0], height=WINDOW_SIZE[1], min_size=MIN_SIZE)
    webview.start()
    return 0


def _open_browser_fallback() -> int:
    """無 pywebview：開預設瀏覽器並保活（關閉本視窗即停橋接）。"""
    import webbrowser

    webbrowser.open(CONSOLE_URL)
    print("[console] 已用預設瀏覽器打開：%s" % CONSOLE_URL)
    print("[console] 關閉本視窗（或 Ctrl+C）即停止橋接。")
    try:
        while True:
            time.sleep(1.0)
    except KeyboardInterrupt:
        pass
    return 0


def main() -> int:
    owns_bridge = False
    proc: subprocess.Popen | None = None
    try:
        if _bridge_alive():
            print("[console] 偵測到橋接已在 %s 運行，直接復用。" % BASE)
        else:
            proc = _start_bridge()
            owns_bridge = True
            if not _wait_ready():
                print("[console] 錯誤：橋接 %ds 未就緒。真機 ArcMap 是否已安裝？" % READY_TIMEOUT_S)
                print("[console] 也可先單獨執行 start_bridge.bat 查看完整錯誤。")
                return 2
        try:
            return _open_native_window()
        except ImportError:
            print("[console] 未安裝 pywebview，降級為瀏覽器模式。")
            return _open_browser_fallback()
    finally:
        if owns_bridge and proc and proc.poll() is None:
            print("[console] 正在停止橋接子行程…")
            proc.terminate()
            try:
                proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                proc.kill()


if __name__ == "__main__":
    sys.exit(main())
