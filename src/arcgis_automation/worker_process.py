"""以 ArcGIS-owned Python 啟動 JSONL worker 的受控 transport。"""
from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Iterator

from arcgis_automation.worker_protocol import WorkerProtocolError, decode_message, encode_message, sanitized_worker_environment


class WorkerProcessError(RuntimeError):
    pass


class ArcGISWorkerProcess:
    def __init__(self, python_exe: str, worker_script: Path | str, timeout_seconds: int = 60) -> None:
        self._python_exe = str(python_exe)
        self._worker_script = str(worker_script)
        self._timeout_seconds = timeout_seconds

    def run(self, request: bytes) -> Iterator[dict]:
        """送出單筆 REQUEST，逐行驗證 stdout protocol；stderr 不視為 state。"""
        try:
            process = subprocess.Popen(
                [self._python_exe, self._worker_script], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.PIPE, env=sanitized_worker_environment(), text=False,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except OSError as exc:
            raise WorkerProcessError("worker launch failed") from exc
        try:
            stdout, stderr = process.communicate(request, timeout=self._timeout_seconds)
        except subprocess.TimeoutExpired as exc:
            process.kill()
            process.communicate()
            raise WorkerProcessError("worker timeout") from exc
        if process.returncode not in (0, None):
            raise WorkerProcessError("worker exited with %d: %s" % (process.returncode, stderr.decode("utf-8", "replace")))
        for line in stdout.splitlines():
            try:
                yield decode_message(line)
            except WorkerProtocolError as exc:
                raise WorkerProcessError("worker emitted non-protocol stdout") from exc

    @staticmethod
    def request(run_id: str, payload: dict) -> bytes:
        return encode_message("REQUEST", run_id, 1, payload)
