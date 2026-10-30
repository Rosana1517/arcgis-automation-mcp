# -*- coding: utf-8 -*-
"""QGIS 引擎的受控執行 worker（GUI 橋接鏈，P1-1）。

為什麼不像 ArcGIS 那樣再包一層 Py2.7 子行程（如實記錄，非實作偏好）：
- QGIS 的運算核心本來就是外部行程 `qgis_process`，程序隔離已在那一層；
  再把 Python 包成第二層子行程只會多一層 cp950 管線風險（中文路徑經 .bat
  傳參數會被破壞，見 HANDOFF 陷阱 9），換不到任何額外隔離。
- 因此本類別由橋接服務（Py3）在執行執行緒中直接驅動，**事件協定與取消
  語義刻意與 ArcGISWorkerProcess 同構**：ExecutionRuntime / Supervisor /
  RunStore 完全共用，GUI 與 MCP 兩條鏈看到同一種事件流與同一份 run 記錄。

取消語義（與 arcmap_buffer_worker 的兩個檢查點對齊）：
- 執行前檢查點：取消已到 → CANCEL_ACK + CLEANUP{nothing_to_clean} + FINISHED{cancelled}；
- 執行後檢查點：qgis_process 阻塞中無法中斷（同 arcpy 的 GIL 限制），返回後
  才檢查；已取消則刪除本次輸出的整個家族再收尾（cleaned）。
- kill() 只設停止旗標：本行程無法殺掉 qgis_process 子行程（它有自己的
  300s timeout），標記後不再發任何事件，避免對已宣判終態的 run 追加事件。
"""
from __future__ import annotations

import json
import os
import threading
import time
from typing import Iterator

from arcgis_automation.distance_contract import DistanceError
from arcgis_automation.adapters.qgis_adapter import QgisAdapter, UnsupportedActionError
from arcgis_automation.adapters.qgis_geoprocessing import QgisBackendError
from arcgis_automation.worker_process import WorkerProcessError
from arcgis_automation.workspace_paths import WorkspaceBoundaryError

PROTOCOL_VERSION = "1.0"

# shapefile 輸出是一整組（主檔 + sidecar）；取消後只刪主檔會留孤兒（POC 5.4）。
_SIDECAR_EXTENSIONS = (".shx", ".dbf", ".prj", ".cpg")

# 目前 worker 只實作 buffer：GUI 的 Buffer 垂直切片是 L1 範圍，clip／intersection
# 等 action 待 P1 後續（registry 也只把 buffer 標成支援 qgis 後端）。
_SUPPORTED_TOOLS = frozenset({"buffer"})

_BOUNDARY_ERROR_CODES = {
    "input_layer": "INPUT_PATH_OUTSIDE_WORKSPACE",
    "output_path": "OUTPUT_PATH_OUTSIDE_WORKSPACE",
}

_DISTANCE_ERROR_CODES = {
    "missing_key": "VALIDATION_FAILED",
    "invalid_value": "INVALID_DISTANCE_VALUE",
    "invalid_unit": "INVALID_DISTANCE_UNIT",
}

# 取消檢查前的有界窗口（同 KF-033：旗標可能遲到，短暫輪詢再判定）
_CANCEL_ACK_WINDOW_SECONDS = 0.3
_CANCEL_ACK_POLL_SECONDS = 0.01


def _event(event_type: str, run_id: str, sequence: int, payload: dict) -> dict:
    return {"protocol_version": PROTOCOL_VERSION, "event_type": event_type,
            "run_id": run_id, "sequence": sequence, "payload": payload}


def _boundary_error_code(error: WorkspaceBoundaryError) -> str:
    if error.reason == "root_unset":
        return "WORKSPACE_ROOT_UNSET"
    return _BOUNDARY_ERROR_CODES.get(error.role, "OUTPUT_PATH_OUTSIDE_WORKSPACE")


def _discard_partial_output(output_path: str) -> list[str]:
    removed: list[str] = []
    stem = os.path.splitext(output_path)[0]
    for candidate in [output_path] + [stem + ext for ext in _SIDECAR_EXTENSIONS]:
        try:
            if os.path.exists(candidate):
                os.remove(candidate)
                removed.append(candidate)
        except OSError:
            pass
    return removed


class QgisWorker:
    """與 ArcGISWorkerProcess 同介面的 in-process worker（見模組 docstring）。"""

    def __init__(self, adapter: QgisAdapter | None = None) -> None:
        self._adapter = adapter or QgisAdapter()
        self._cancel = threading.Event()
        self._finished = threading.Event()
        self._finished_payload: dict | None = None
        self._active = False
        self._killed = False
        self._lock = threading.Lock()

    # ── ArcGISWorkerProcess 介面 ─────────────────────────────────────────
    @property
    def finished(self) -> bool:
        return self._finished.is_set()

    @property
    def finished_status(self) -> str | None:
        return (self._finished_payload or {}).get("status")

    @staticmethod
    def request(run_id: str, payload: dict) -> bytes:
        """與 ArcGISWorkerProcess 完全同構：請求是序列化後的 JSONL bytes。

        同進程傳 dict 本來也行，但「同構」若只寫在 docstring 裡，ExecutionRuntime
        的型別契約會立刻在 mypy 上露餡（本輪確實是這樣被抓到的）。既然要共用
        runtime／supervisor，介面就照實對齊，不留口頭同構。
        """
        return (json.dumps({"run_id": run_id, "payload": payload},
                           ensure_ascii=False) + "\n").encode("utf-8")

    def run(self, request: bytes) -> Iterator[dict]:
        envelope = json.loads(request.decode("utf-8"))
        run_id = envelope.get("run_id", "")
        payload = envelope.get("payload", {})
        start = int(payload.get("start_sequence", 1))
        with self._lock:
            self._active = True
            self._cancel.clear()
            self._finished.clear()
            self._finished_payload = None
            self._killed = False
        try:
            events = self._execute_events(run_id, payload, start)
            for event in events:
                if self._killed:
                    return
                # 先設完成旗標再 yield：消費者看到 FINISHED 就 break，yield 之後的
                # 程式碼不會執行（generator 被關閉），旗標若放在 yield 後就永遠設不上，
                # cancel_run 會把「剛好正常收尾」誤判成需要強制 kill。
                if event.get("event_type") == "FINISHED":
                    self._finished_payload = event.get("payload") or {}
                    self._finished.set()
                yield event
        finally:
            with self._lock:
                self._active = False

    def send_cancel(self, run_id: str, sequence: int) -> None:
        """設取消旗標；不在執行中即視為「已結束」（cancel_run → already_finished）。"""
        with self._lock:
            active = self._active
        if not active:
            raise WorkerProcessError("worker is not running; cannot send cancel")
        self._cancel.set()

    def wait_finished(self, timeout_seconds: float) -> bool:
        return self._finished.wait(timeout_seconds)

    @property
    def supports_hard_kill(self) -> bool:
        """`kill()` 殺不掉 `qgis_process`——它是 `subprocess.run` 內部建立的（B-3）。

        `qgis_geoprocessing.run_algorithm` 用 `subprocess.run(..., timeout=300)`，
        worker 拿不到 Popen 控制碼，只能設旗標。所以強制取消後子行程仍可能寫檔
        長達 300 秒：runtime **不得**在此刻刪輸出（會與寫檔競態），清理交給
        `_execute_events` 在子行程返回後的 `_discard_partial_output`。
        """
        return False

    def kill(self) -> None:
        """標記停止（無法殺 qgis_process 子行程，見模組 docstring）。冪等。"""
        self._killed = True

    # ── 事件產生 ─────────────────────────────────────────────────────────
    def _execute_events(self, run_id: str, payload: dict, start: int) -> Iterator[dict]:
        """逐筆產出事件——**必須維持 generator**（見下方 2026-10-29 的說明）。

        原本這裡先建完整個 list 才 `return`，於是 `confirm_commit` 阻塞的十餘秒
        內一筆事件都到不了 store：GUI 全程 `STEP 0/0`、`PCT 0.0%`、status 卡在
        `accepted`，結束瞬間才全部湧出（UX 審計 2026-10-29 第 5 條）。改成
        generator 後，ACCEPTED／STARTED／PROGRESS 會在真正開跑**之前**落地。
        任何改動都不得把它改回「先收集再回傳」。
        """
        yield _event("ACCEPTED", run_id, start, {})
        tool_id = payload.get("tool_id")
        if tool_id not in _SUPPORTED_TOOLS:
            yield _event("ERROR", run_id, start + 1,
                         {"normalized_error": "UNSUPPORTED_TOOL"})
            yield _event("FINISHED", run_id, start + 2, {"status": "failed"})
            return
        arguments = payload.get("arguments") or {}
        change_spec, problem = self._change_spec(arguments)
        if problem:
            yield _event("ERROR", run_id, start + 1, {"normalized_error": problem})
            yield _event("FINISHED", run_id, start + 2, {"status": "failed"})
            return
        output_path = change_spec["output_path"]
        if os.path.exists(output_path):
            yield _event("ERROR", run_id, start + 1, {"normalized_error": "OUTPUT_EXISTS"})
            yield _event("FINISHED", run_id, start + 2, {"status": "failed"})
            return
        if self._await_cancel():
            yield _event("CANCEL_ACK", run_id, start + 1, {})
            yield _event("CLEANUP", run_id, start + 2,
                         {"status": "nothing_to_clean", "removed": [], "retained": []})
            yield _event("FINISHED", run_id, start + 3, {"status": "cancelled"})
            return
        # 這三筆必須在 confirm_commit 之前落地，否則使用者看到的仍然是
        # 「送出了但什麼都沒發生」。取消檢查點已過，此刻宣告開跑是如實的。
        yield _event("STARTED", run_id, start + 1, {})
        yield _event("PROGRESS", run_id, start + 2,
                     {"kind": "STEP_BASED", "completed": 0, "total": 1})
        try:
            project_path = str(arguments.get("project_path") or "")
            summary = self._adapter.confirm_commit(project_path, change_spec)
        except WorkspaceBoundaryError as error:
            yield _event("ERROR", run_id, start + 3,
                         {"normalized_error": _boundary_error_code(error)})
            yield _event("FINISHED", run_id, start + 4, {"status": "failed"})
            return
        except DistanceError as error:
            yield _event("ERROR", run_id, start + 3,
                         {"normalized_error": _DISTANCE_ERROR_CODES.get(
                             error.reason, "VALIDATION_FAILED")})
            yield _event("FINISHED", run_id, start + 4, {"status": "failed"})
            return
        except UnsupportedActionError as error:
            yield _event("ERROR", run_id, start + 3,
                         {"normalized_error": "UNSUPPORTED_TOOL",
                          "raw_error": str(error)})
            yield _event("FINISHED", run_id, start + 4, {"status": "failed"})
            return
        except (QgisBackendError, ValueError, OSError) as error:
            yield _event("ERROR", run_id, start + 3,
                         {"normalized_error": "QGIS_EXECUTION_ERROR",
                          "raw_error": repr(error)})
            yield _event("FINISHED", run_id, start + 4, {"status": "failed"})
            return
        if self._await_cancel():
            removed = _discard_partial_output(output_path)
            yield _event("CANCEL_ACK", run_id, start + 3, {})
            yield _event("CLEANUP", run_id, start + 4,
                         {"status": "cleaned", "removed": removed, "retained": []})
            yield _event("FINISHED", run_id, start + 5, {"status": "cancelled"})
            return
        yield _event("RESULT", run_id, start + 3,
                     {"outputs": [{"path": output_path}],
                      "summary": (summary or {}).get("diff_summary", "")})
        yield _event("FINISHED", run_id, start + 4, {"status": "succeeded"})

    @staticmethod
    def _change_spec(arguments: dict) -> tuple[dict, str | None]:
        """GUI 的 buffer 引數 → QgisAdapter 的 change_spec；缺欄位回正規化錯誤碼。"""
        required = ("input_layer", "output_path", "distance")
        if any(key not in arguments for key in required):
            return {}, "VALIDATION_FAILED"
        if not isinstance(arguments["input_layer"], str) or not isinstance(
                arguments["output_path"], str):
            return {}, "VALIDATION_FAILED"
        return {
            "action": "buffer",
            "input_layer": arguments["input_layer"],
            "output_path": arguments["output_path"],
            "distance": arguments["distance"],
        }, None

    def _await_cancel(self) -> bool:
        if not self._cancel.is_set():
            deadline = time.time() + _CANCEL_ACK_WINDOW_SECONDS
            while not self._cancel.is_set():
                if time.time() >= deadline:
                    return False
                time.sleep(_CANCEL_ACK_POLL_SECONDS)
        return True


__all__: list[str] = ["QgisWorker", "PROTOCOL_VERSION"]
