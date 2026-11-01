# -*- coding: utf-8 -*-
"""QGIS 可見模式：在 QGIS 自己的視窗裡執行地理處理，讓使用者看得到。

**與背景模式的分工**（2026-10-31 定案）：

| 路徑 | 執行核心 | 用途 |
|---|---|---|
| 背景模式（現況不動） | `qgis_process` CLI | 無視窗、可批次、可無人值守 |
| 可見模式（本模組） | QGIS 進程內 `processing` | 使用者要看到圖層一層層出現 |

可見模式**完全不呼叫 `qgis_process`**：一次執行只有一個引擎版本，不存在
「GUI 與 CLI 是不同 build」的成果錯配。參數與背景模式共用同一份
（`QgisAdapter._run` 是唯一執行點），所以兩條路的輸出必然一致。

## `--code` 的三個實測陷阱（3.44.15 驗證；4.2.3 不支援，是 build-specific）

1. **不注入 `__file__`** → 路徑一律靠環境變數傳。
2. **`sys.argv == ['']`** → 不能從參數取東西。
3. **執行時主視窗還沒展開**（canvas 只有 100x30）→ 實質工作要用
   `QTimer.singleShot` 延遲到事件循環跑起來。

## 為什麼演算法一定要背景跑（實測，非推論）

主執行緒 `time.sleep(12)` 時，`IsHungAppWindow` 立刻轉 `True`、
`SendMessageTimeoutW(WM_NULL, SMTO_ABORTIFHUNG)` 連續 14 次逾時。
**主執行緒阻塞超過 5 秒，Windows 就標「沒有回應」**——正是要避免的觀感。

採用 `QgsProcessingAlgRunnerTask`（不是手搓 `QgsTask.fromFunction`）：它是
官方「演算法當任務跑」API，`executed(bool, dict)` 在**主執行緒**發射，正好
對上「背景算、主執行緒載入」。陷阱：`processing.run(alg, params, task=task)`
的 `task` 會被 `**kwargs` 併進參數表（「unknown parameter: task」），它根本
沒有 `task` 參數。

## 為什麼 `context` / `feedback` 要存進 `_state["busy"]`

它們是 C++ 物件的 Python 包裝。只放區域變數 → 函式返回引用計數歸零 →
C++ 物件銷毀 → 背景執行緒讀已釋放記憶體 → **`0xC0000005`**（實測踩過）。

## 為什麼關窗前要 `setDirty(False)`

專案一 dirty（加過圖層就算），`closeEvent` 會彈「是否儲存？」modal，進程
不結束 → host 等 timeout 後 `taskkill /F`（實測 `close()` 多花 11 秒）。
我們刻意開無名專案（不傳 `--project`），本就不打算存；代價是使用者的編輯
不會被保存，UI 必須說明。

其他：不能經 `qgis-ltr.bat` 啟動（結尾 `start "QGIS" /B ... %*` 立即返回、
拿不到 PID）；`qgis-ltr-bin.exe` 是 GUI 子系統、無 console，**stdout 大面積
收不到**，所以協定一律走檔案。
"""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
import time
from typing import Any, Callable

from arcgis_automation.visible_qgis_env import (
    VisibleQgisError,
    find_gui_exe,
    osgeo_env,
)

__all__ = [
    "DRIVER_PATH",
    "READY_TIMEOUT_SECONDS",
    "QgisVisibleSession",
    "VisibleQgisCancelled",
    "VisibleQgisError",
    "find_gui_exe",
    "osgeo_env",
]

DRIVER_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           "visible_qgis_driver.py")
# 動作層：driver 用 exec 注入，所以要明確傳路徑（exe 內是 _MEIPASS）。
DRIVER_ACTIONS_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                   "visible_qgis_driver_actions.py")

# 握手 timeout：冷啟動到 driver 就緒實測 14–21 秒，取約三倍餘裕。
# 低於此值會把正常（但慢）的機器判成「不支援 --code」。
READY_TIMEOUT_SECONDS = 60.0

# 心跳容忍值：driver 每 400ms 更新一次 heartbeat.json。主執行緒若被 modal
# 擋住，心跳就會停——用它把「失聰」從 180 秒縮到 15 秒。
HEARTBEAT_STALE_SECONDS = 15.0


class VisibleQgisCancelled(VisibleQgisError):
    """演算法被合作取消（不是失敗）。"""


class QgisVisibleSession:
    """一次可見模式執行：啟動 QGIS、送指令、關閉。

    用法：
        with QgisVisibleSession(qgis_root) as session:
            session.add_layer(shp_path)
            session.run_algorithm("native:buffer", {...})
    """

    # 契約：close() 會用 taskkill /F /T 真的殺掉整個進程樹，
    # 呼叫端不需要自己收拾殘留行程。
    supports_hard_kill = True

    def __init__(self, qgis_root: str, ready_timeout: float = READY_TIMEOUT_SECONDS):
        self.qgis_root = qgis_root
        self.ready_timeout = ready_timeout
        self.session_dir = tempfile.mkdtemp(prefix="qgis_visible_")
        self._proc: subprocess.Popen | None = None
        self._seq = 0

    # ── 生命週期 ────────────────────────────────────────────────────────────
    def start(self) -> None:
        exe = find_gui_exe(self.qgis_root)
        env = osgeo_env(self.qgis_root)
        env["QGIS_VISIBLE_SESSION"] = self.session_dir
        env["QGIS_VISIBLE_POLL_MS"] = "400"
        env["QGIS_VISIBLE_ACTIONS"] = DRIVER_ACTIONS_PATH
        # 標題帶入可辨識字串：使用者一眼知道這是我們開的視窗，
        # 自動化腳本也能用標題找到它（不必只靠 PID）。
        env["QGIS_VISIBLE_LABEL"] = "QGIS 可見模式 — %s" % os.path.basename(
            self.session_dir)[-8:]
        self._proc = subprocess.Popen(
            [exe, "--nologo", "--code", DRIVER_PATH],
            cwd=os.path.dirname(exe), env=env)
        self._wait_ready()

    def _wait_ready(self) -> None:
        ready = os.path.join(self.session_dir, "ready.json")
        deadline = time.monotonic() + self.ready_timeout
        while time.monotonic() < deadline:
            if os.path.exists(ready):
                return
            if self._proc is not None and self._proc.poll() is not None:
                raise VisibleQgisError(
                    "QGIS 啟動後立即結束（returncode=%s）；"
                    "常見原因是環境變數不完整" % self._proc.returncode)
            time.sleep(0.25)
        raise VisibleQgisError(
            "%.0f 秒內沒收到 driver 握手；可能是 QGIS 版本不支援 --code，"
            "或 Python 支援未載入（檢查是否經 o4w_env 環境啟動）"
            % self.ready_timeout)

    def close(self, timeout: float = 10.0) -> None:
        """關閉 QGIS。Qt 不理 terminate()，所以先請 driver 關窗，
        逾時才用 taskkill /F /T 整個進程樹。"""
        if self._proc is None:
            return
        try:
            self._shutdown_process(self._proc, timeout)
        finally:
            self._cleanup_session_dir()

    def _shutdown_process(self, proc: subprocess.Popen, timeout: float) -> None:
        try:
            self.call("shutdown", timeout=3.0)
        except Exception:  # noqa: BLE001 — 關閉階段的失敗不該掩蓋原始錯誤
            pass
        if self._wait_dead(proc, timeout):
            self._proc = None
            return
        rc = subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                            capture_output=True, check=False).returncode
        if self._wait_dead(proc, 5.0):
            self._proc = None
            return
        # 沒確認死亡就不清 handle：否則呼叫端會以為已經收乾淨，實際留下
        # 一個孤兒 QGIS 佔著授權與檔案鎖。
        raise VisibleQgisError(
            "QGIS 進程 %s 無法結束（taskkill returncode=%s）；請手動結束"
            % (proc.pid, rc))

    @staticmethod
    def _wait_dead(proc: subprocess.Popen, timeout: float) -> bool:
        try:
            proc.wait(timeout=timeout)
            return True
        except subprocess.TimeoutExpired:
            return False

    def _cleanup_session_dir(self) -> None:
        """清掉協定用的暫存目錄；殘留只會累積，沒有保留價值。"""
        try:
            for name in os.listdir(self.session_dir):
                try:
                    os.remove(os.path.join(self.session_dir, name))
                except OSError:
                    pass
            os.rmdir(self.session_dir)
        except OSError:
            pass

    def __enter__(self) -> "QgisVisibleSession":
        self.start()
        return self

    def __exit__(self, *_exc) -> None:
        self.close()

    # ── 指令 ────────────────────────────────────────────────────────────────
    def call(self, action: str, timeout: float = 180.0,
             on_progress: Callable[[float], None] | None = None,
             **payload) -> dict[str, Any]:
        """送一個指令並等待結果。driver 端的例外會以 ok=False 回傳。"""
        if self._proc is None:
            raise VisibleQgisError("session 尚未啟動")
        self._seq += 1
        seq = self._seq
        cmd = {"seq": seq, "action": action}
        cmd.update(payload)
        self._atomic_write("cmd.json", cmd)

        result_path = os.path.join(self.session_dir, "result.json")
        progress_path = os.path.join(self.session_dir, "progress.json")
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self._proc.poll() is not None:
                raise VisibleQgisError("QGIS 在指令執行中結束（returncode=%s）"
                                       % self._proc.returncode)
            if on_progress is not None:
                self._emit_progress(progress_path, seq, on_progress)
            data = self._read_json(result_path)
            if isinstance(data, dict) and data.get("seq") == seq:
                result = data.get("result") or {}
                if result.get("cancelled"):
                    raise VisibleQgisCancelled("指令 %s 已取消" % action)
                if not result.get("ok"):
                    raise VisibleQgisError(
                        "指令 %s 失敗：%s" % (action, result.get("error", "未知錯誤")))
                return result
            if self._heartbeat_stale():
                raise VisibleQgisError(
                    "driver 心跳停止超過 %.0f 秒（卡在 seq %s）；"
                    "主執行緒可能被 modal 對話框擋住"
                    % (HEARTBEAT_STALE_SECONDS, seq))
            time.sleep(0.15)
        raise VisibleQgisError("指令 %s 逾時（%.0f 秒）" % (action, timeout))

    def _heartbeat_stale(self) -> bool:
        """用檔案 mtime 判新鮮度，不依賴行程與 host 的時鐘一致。"""
        try:
            age = time.time() - os.path.getmtime(
                os.path.join(self.session_dir, "heartbeat.json"))
        except OSError:
            return False  # 剛啟動還沒有心跳檔，不算失聰
        return age > HEARTBEAT_STALE_SECONDS

    @staticmethod
    def _read_json(path: str) -> Any:
        try:
            with open(path, encoding="utf-8") as stream:
                return json.load(stream)
        except (OSError, ValueError):
            return None

    @classmethod
    def _emit_progress(cls, path: str, seq: int,
                       callback: Callable[[float], None]) -> None:
        data = cls._read_json(path)
        if isinstance(data, dict) and data.get("seq") == seq:
            try:
                callback(float(data.get("percent", 0.0)))
            except Exception:  # noqa: BLE001 — 回呼壞掉不該中斷執行
                pass

    def ping(self) -> dict[str, Any]:
        return self.call("ping", timeout=30.0)

    def add_layer(self, path: str, name: str = "") -> dict[str, Any]:
        return self.call("add_layer", path=path, name=name)

    def run_algorithm(self, algorithm: str, params: dict[str, Any],
                      timeout: float = 1800.0,
                      on_progress: Callable[[float], None] | None = None
                      ) -> dict[str, Any]:
        """在 QGIS 進程內執行演算法，結果載入圖層面板並渲染到畫布。

        `params` 只接受**檔案路徑與純量**：演算法在背景執行緒跑，而 driver
        刻意不把 QgsProject 交給背景 context，所以傳 layer id / QgsMapLayer
        物件都不會解析成功。
        """
        return self.call("run_algorithm", timeout=timeout,
                         on_progress=on_progress,
                         algorithm=algorithm, params=params)

    def cancel(self) -> None:
        """請求取消進行中的演算法（不等結果，結論由原呼叫端收到）。"""
        if self._proc is None:
            return
        self._seq += 1
        self._atomic_write("cmd.json", {"seq": self._seq, "action": "cancel"})

    def _atomic_write(self, name: str, payload: dict[str, Any]) -> None:
        tmp = os.path.join(self.session_dir, name + ".tmp")
        with open(tmp, "w", encoding="utf-8") as stream:
            json.dump(payload, stream, ensure_ascii=False)
        os.replace(tmp, os.path.join(self.session_dir, name))
