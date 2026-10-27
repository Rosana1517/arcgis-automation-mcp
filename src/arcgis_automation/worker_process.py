# -*- coding: utf-8 -*-
"""以 ArcGIS-owned Python 啟動 JSONL worker 的受管雙向 transport。

KF-016：舊版 communicate() 寫完 request 即關 stdin，取消沒有通道。新版保持
stdin 開啟——主執行緒逐行 yield stdout 事件，send_cancel() 從同一條 stdin
寫入 CANCEL_REQUEST；wait_finished()/kill() 構成 SPEC §17/§30 取消階梯的
傳輸側。stdout 由 daemon reader 執行緒讀取（Py3 專用；Py2.7 worker 端另有一套
stdin watcher，見 arcmap_buffer_worker.py）。
"""
from __future__ import annotations

import subprocess
import tempfile
import threading
import time
from pathlib import Path
from queue import Empty, Queue
from typing import Iterator

from arcgis_automation.worker_protocol import (
    WorkerProtocolError, decode_message, encode_message, sanitized_worker_environment,
)


class WorkerProcessError(RuntimeError):
    pass


class ArcGISWorkerProcess:
    def __init__(self, python_exe: str, worker_script: Path | str, timeout_seconds: int = 60) -> None:
        self._python_exe = str(python_exe)
        self._worker_script = str(worker_script)
        self._timeout = timeout_seconds
        self._process: subprocess.Popen | None = None
        self._finished = threading.Event()
        self._finished_payload: dict | None = None
        self._killed = False

    @property
    def finished(self) -> bool:
        """FINISHED 事件是否已收到（取消競態防護的重查點）。"""
        return self._finished.is_set()

    @property
    def finished_status(self) -> str | None:
        """FINISHED 的 payload.status；未收到 FINISHED 時 None。

        KF-033：cancel_run 的合作分支用它區辨「因取消而 FINISHED」與「正常
        收尾勝出取消競賽」——後者不得回報 cancelled_cooperatively。
        """
        return (self._finished_payload or {}).get("status")

    def run(self, request: bytes) -> Iterator[dict]:
        """送出單筆 REQUEST，逐行驗證 stdout protocol；stderr 走暫存檔避免管線死鎖。

        保持 stdin 開啟：取消請求由 send_cancel() 寫入。收到 FINISHED 或 EOF
        即結束；程序非零退出（且非我方 kill）→ WorkerProcessError；非協定
        stdout → WorkerProcessError；launch OSError → WorkerProcessError。
        """
        stderr_file = tempfile.TemporaryFile()
        try:
            try:
                self._process = subprocess.Popen(
                    [self._python_exe, self._worker_script], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                    stderr=stderr_file, env=sanitized_worker_environment(), text=False,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            except OSError as exc:
                raise WorkerProcessError("worker launch failed") from exc
            stdin = self._process.stdin
            if stdin is None:  # PIPE 設定保證非 None；此檢查同時完成型別窄化
                raise WorkerProcessError("worker stdin pipe unavailable")
            inbox: Queue = Queue()
            reader = threading.Thread(target=self._pump_stdout, args=(inbox,))
            reader.daemon = True
            try:
                stdin.write(request)
                stdin.flush()
                reader.start()
                deadline = time.monotonic() + self._timeout
                while True:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise WorkerProcessError("worker timeout")
                    try:
                        kind, item = inbox.get(timeout=min(remaining, 0.2))
                    except Empty:
                        continue
                    if kind == "error":
                        raise WorkerProcessError("worker emitted non-protocol stdout") from item
                    if kind == "eof":
                        break
                    yield item
                    if item.get("event_type") == "FINISHED":
                        self._finished_payload = item.get("payload") or {}
                        self._finished.set()
                        break
                reader.join(1.0)
                try:
                    self._process.wait(timeout=max(self._timeout, 1))
                except subprocess.TimeoutExpired:
                    self.kill()
                    raise WorkerProcessError("worker timeout")
                if self._process.returncode not in (0, None) and not self._killed:
                    raise WorkerProcessError(
                        "worker exited with %d: %s" % (self._process.returncode, self._stderr_tail(stderr_file)))
            finally:
                self._close_stdin()
                stderr_file.close()
        finally:
            if not self._finished.is_set() and self._process is not None:
                self.kill()

    def send_cancel(self, run_id: str, sequence: int) -> None:
        """寫入 CANCEL_REQUEST 控制訊息；程序已死則 WorkerProcessError。"""
        process = self._process
        if process is None or process.poll() is not None:
            raise WorkerProcessError("worker is not running; cannot send cancel")
        stdin = process.stdin
        if stdin is None:
            raise WorkerProcessError("worker stdin is not available")
        try:
            stdin.write(encode_message("CANCEL_REQUEST", run_id, sequence, {}))
            stdin.flush()
        except (OSError, ValueError) as exc:
            raise WorkerProcessError("failed to send cancel request") from exc

    def wait_finished(self, timeout_seconds: float) -> bool:
        """FINISHED 是否已在 timeout 內出現（否 → 呼叫端走強制 kill 階梯）。"""
        return self._finished.wait(timeout_seconds)

    @property
    def supports_hard_kill(self) -> bool:
        """本 worker 的 `kill()` 真的終止子行程（B-3）。

        `ArcGISWorkerProcess` 用 `process.kill()` 殺掉整個 Py2.7 子行程，所以
        強制取消後沒有人會再清輸出 → runtime 必須立刻清（見 ExecutionRuntime）。
        """
        return True

    def kill(self) -> None:
        """強制 kill；冪等（已退出或已 kill 過都不再動作）。"""
        self._killed = True
        process = self._process
        if process is not None and process.poll() is None:
            try:
                process.kill()
            except OSError:
                pass

    def _pump_stdout(self, inbox: Queue) -> None:
        process = self._process
        if process is None or process.stdout is None:
            inbox.put(("eof", None))
            return
        try:
            while True:
                line = process.stdout.readline()
                if not line:
                    inbox.put(("eof", None))
                    return
                if not line.endswith(b"\n"):
                    # 協定規定訊息必以 \n 結尾（encode_message 恆加 \n）；無 \n 的
                    # 行依定義是殘行（worker 被 kill 時切在半行），解不開也不是
                    # 協定汙染——視同 EOF，不讓它汙染 execute 執行緒。
                    inbox.put(("eof", None))
                    return
                try:
                    inbox.put(("event", decode_message(line)))
                except WorkerProtocolError as exc:
                    inbox.put(("error", exc))
                    return
        except Exception as exc:  # 管線讀取失敗一律轉成錯誤項目
            inbox.put(("error", exc))

    def _close_stdin(self) -> None:
        process = self._process
        if process is not None and process.stdin is not None:
            try:
                process.stdin.close()
            except OSError:
                pass

    @staticmethod
    def _stderr_tail(stderr_file) -> str:
        try:
            stderr_file.seek(0)
            return stderr_file.read().decode("utf-8", "replace")[-500:]
        except (OSError, ValueError):
            return ""

    @staticmethod
    def request(run_id: str, payload: dict) -> bytes:
        return encode_message("REQUEST", run_id, 1, payload)
