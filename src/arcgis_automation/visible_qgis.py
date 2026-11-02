# -*- coding: utf-8 -*-
"""QGIS 可見模式：在 QGIS 自己的視窗裡執行地理處理，讓使用者看得到。

**與背景模式的分工**：背景模式走 `qgis_process` CLI（無視窗、可批次），可見
模式在 QGIS 進程內跑 `processing`（看得到圖層一層層出現）。可見模式**完全不
呼叫 `qgis_process`**——一次執行只有一個引擎版本，不會有「GUI 與 CLI 是不同
build」的成果錯配；參數也共用 `QgisAdapter._run` 這唯一執行點。

`--code` 的三個實測陷阱（不注入 `__file__`、`sys.argv == ['']`、執行時主視窗
還沒展開）以及「為什麼演算法一定要背景跑」「為什麼 `context`/`feedback` 必須
存活到回呼」——那些都屬於 driver 那一側，寫在 `visible_qgis_driver.py` 的說明裡。

## 專案：可以開使用者的 `.qgs`；寫回要明確要求，而且先備份

實測（2026-11-01）`--code` 在專案**載入之後**才執行（t=0 時 `fileName()` 已有
值），沒有「圖層被即將載入的專案蓋掉」的競態；載入失敗寧可報錯，也不給一個
看起來正常的空白視窗。預設不寫回：QGIS 存檔會用當前版本重寫整份專案，之後
用舊版可能打不開。`save_project=True` 才寫，且一定先備份讓它可回復。

**關窗前必須 `setDirty(False)`**：專案一 dirty（加過圖層就算），`closeEvent`
會彈「是否儲存？」modal，進程不結束 → host 等 timeout 後 `taskkill /F`
（實測 `close()` 多花 11 秒）。

其他：不能經 `qgis-ltr.bat` 啟動（結尾 `start "QGIS" /B ... %*` 立即返回、拿不到
PID）；`qgis-ltr-bin.exe` 無 console，**stdout 大面積收不到**，協定一律走檔案。
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import time
from typing import Any, Callable

from arcgis_automation.visible_qgis_env import (
    VisibleQgisError,
    find_gui_exe,
    osgeo_env,
)
from arcgis_automation.visible_qgis_project import ready_timeout_hint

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

# 握手 timeout：冷啟動實測 52.5 秒（11/02 真機，含防毒掃描），暖啟動 13–16 秒。
# 原本 60 秒只有 12% 餘裕——實測已抖到 51.2 秒，一次系統更新就會翻車。
READY_TIMEOUT_SECONDS = 120.0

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

    def __init__(self, qgis_root: str, ready_timeout: float = READY_TIMEOUT_SECONDS,
                 project_path: str = "", save_project: bool = False):
        self.qgis_root = qgis_root
        self.ready_timeout = ready_timeout
        # 空字串＝空白專案（預設）。指定了就開該專案；save_project 才寫回原檔。
        self.project_path = project_path
        self.save_project = bool(save_project)
        self.session_dir = tempfile.mkdtemp(prefix="qgis_visible_")
        self._proc: subprocess.Popen | None = None
        self._seq = 0

    @property
    def pid(self) -> int | None:
        """driver 子行程 pid（審計用：session_dir 會被清掉，pid 不會）。"""
        return self._proc.pid if self._proc is not None else None

    # ── 生命週期 ────────────────────────────────────────────────────────────
    def start(self) -> None:
        exe = find_gui_exe(self.qgis_root)
        env = osgeo_env(self.qgis_root)
        env["QGIS_VISIBLE_SESSION"] = self.session_dir
        env["QGIS_VISIBLE_POLL_MS"] = "400"
        env["QGIS_VISIBLE_ACTIONS"] = DRIVER_ACTIONS_PATH
        env["QGIS_VISIBLE_PROJECT"] = self.project_path
        env["QGIS_VISIBLE_SAVE"] = "1" if self.save_project else ""
        # 標題帶入可辨識字串：使用者一眼知道這是我們開的視窗，
        # 自動化腳本也能用標題找到它（不必只靠 PID）。
        env["QGIS_VISIBLE_LABEL"] = "QGIS 可見模式 — %s" % os.path.basename(
            self.session_dir)[-8:]
        argv = [exe, "--nologo"]
        if self.project_path:
            argv += ["--project", self.project_path]
        self._proc = subprocess.Popen(argv + ["--code", DRIVER_PATH],
                                      cwd=os.path.dirname(exe), env=env)
        self._wait_ready()

    def _wait_ready(self) -> None:
        ready = os.path.join(self.session_dir, "ready.json")
        deadline = time.monotonic() + self.ready_timeout
        while time.monotonic() < deadline:
            info = self._read_json(ready)
            if isinstance(info, dict):
                return self._require_project_loaded(info)
            if self._proc is not None and self._proc.poll() is not None:
                raise VisibleQgisError(
                    "QGIS 啟動後立即結束（returncode=%s）；"
                    "常見原因是環境變數不完整" % self._proc.returncode)
            time.sleep(0.25)
        raise VisibleQgisError(
            "%.0f 秒內沒收到 driver 握手；可能是 QGIS 版本不支援 --code，"
            "或 Python 支援未載入（檢查是否經 o4w_env 環境啟動）%s"
            % (self.ready_timeout, ready_timeout_hint(self.project_path)))

    def _require_project_loaded(self, info: dict) -> None:
        """指定了專案卻沒載入 → 寧可失敗也不要「看起來成功」：否則使用者拿到的
        是一個空白 QGIS 視窗，所有圖層都加在空白專案上，而他以為在看自己的地圖。"""
        if not self.project_path or info.get("project_loaded"):
            return
        raise VisibleQgisError(
            "QGIS 開得起來，但載入不了專案：%s（可能是檔案損毀、由別的 QGIS "
            "版本寫出，或專案內的資料來源已失效）" % self.project_path)

    def close(self, timeout: float = 10.0) -> dict[str, Any]:
        """關閉 QGIS，回傳 shutdown 結果（含專案狀態與存檔結果）。

        Qt 不理 terminate()，所以先請 driver 關窗，逾時才用 taskkill /F /T。
        回傳值讓呼叫端能回報「存了沒有／有沒有變更被丟棄」——這兩件事都不能靜默。
        """
        if self._proc is None:
            return {"closed_by": "not_started"}
        try:
            return self._shutdown_process(self._proc, timeout)
        finally:
            self._cleanup_session_dir()

    def _shutdown_process(self, proc: subprocess.Popen, timeout: float) -> dict[str, Any]:
        result: dict[str, Any] = {}
        try:
            # 8 秒而非 3 秒：要求存回時 driver 要先備份再寫檔，大專案會超過 3 秒。
            # 逾時就收不到存檔結果，呼叫端會誤報成「沒有存回」。
            result = self.call("shutdown", timeout=8.0)
        except Exception:  # noqa: BLE001 — 關閉階段的失敗不該掩蓋原始錯誤
            pass
        if self._wait_dead(proc, timeout):
            self._proc = None
            return {**result, "closed_by": "graceful", "project": result.get("project")}
        rc = subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                            capture_output=True, check=False).returncode
        if self._wait_dead(proc, 5.0):
            self._proc = None
            return {**result, "closed_by": "taskkill", "taskkill_rc": rc,
                    "project": result.get("project")}
        # 沒確認死亡就不清 handle：否則呼叫端會以為已經收乾淨，實際留下
        # 一個孤兒 QGIS 佔著授權與檔案鎖。
        raise VisibleQgisError("QGIS 進程 %s 無法結束（taskkill returncode=%s）；請手動結束"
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
        shutil.rmtree(self.session_dir, ignore_errors=True)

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
            proc = self._proc  # 另一執行緒可能已 close() 把它設成 None
            if proc is None or proc.poll() is not None:
                raise VisibleQgisError("QGIS 在指令執行中結束（%s）"
                                       % getattr(proc, "returncode", "session 已關閉"))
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
