"""將 approved ExecutionPlan 接到 worker transport 與 supervisor。"""
from __future__ import annotations

import os
import threading
from typing import Iterator, Protocol

from arcgis_automation.execution_service import ExecutionPlan
from arcgis_automation.execution_supervisor import ExecutionSupervisor
from arcgis_automation.worker_process import WorkerProcessError


class WorkerTransport(Protocol):
    """runtime 需要的 worker 介面（雙棲：ArcGIS Py2.7 子行程與 QGIS worker 同構）。

    `QgisWorker` 刻意與 `ArcGISWorkerProcess` 同介面（見 qgis_worker.py 的
    docstring），但兩者沒有繼承關係——把 runtime 的參數標註寫死成後者，等於
    逼 QGIS 去繼承一個含 Py2.7 啟動邏輯的具體類別。這裡改用結構型別，把
    「runtime 到底用了哪些成員」寫成明示契約：少一個成員 mypy 立刻報錯。
    """

    @property
    def finished(self) -> bool: ...

    @property
    def finished_status(self) -> str | None: ...

    @property
    def supports_hard_kill(self) -> bool:
        """`kill()` 是否**真的**終止了運算核心（B-3）。

        這決定強制取消後誰負責清輸出：
        - `True`（ArcGIS：`process.kill()` 真的殺子行程）→ runtime 立刻清，
          因為 worker 已死，不會有人再清。
        - `False`（QGIS：`qgis_process` 是 `subprocess.run` 內部建立的，worker
          拿不到控制碼，只能設旗標）→ 子行程最長 300 秒後自行結束，此刻刪檔
          只會與仍在寫檔的子行程競態；清理責任交回 worker（它在子行程返回後
          會 `_discard_partial_output`）。
        """

    def request(self, run_id: str, payload: dict) -> bytes: ...

    def run(self, request: bytes) -> Iterator[dict]: ...

    def send_cancel(self, run_id: str, sequence: int) -> None: ...

    def wait_finished(self, timeout_seconds: float) -> bool: ...

    def kill(self) -> None: ...


class ActiveRunRegistry:
    """執行中 run 的取消通道登記處（threading.Lock 保護）。

    cancel_run 需要從任意執行緒找到該 run 的 worker handle 與 output_path；
    execute 開始時 register、finally unregister，取消只對還活著的 run 有效。
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        # 型別參數不可省（獨立審查 B-4）：裸 tuple 會讓 cancel_run 取出的 handle
        # 退化成 Any，send_cancel／wait_finished／finished／finished_status／kill
        # 全部繞過 WorkerTransport 檢查——新 worker 少實作一個成員，mypy 不會紅，
        # 只有真的取消時才炸。
        self._runs: dict[str, tuple[WorkerTransport, str | None]] = {}

    def register(self, run_id: str, handle: WorkerTransport, output_path: str | None) -> None:
        with self._lock:
            self._runs[run_id] = (handle, output_path)

    def unregister(self, run_id: str) -> None:
        with self._lock:
            self._runs.pop(run_id, None)

    def get(self, run_id: str) -> tuple[WorkerTransport, str | None] | None:
        with self._lock:
            return self._runs.get(run_id)


class ExecutionRuntime:
    def __init__(self, worker: WorkerTransport, supervisor: ExecutionSupervisor) -> None:
        self._worker, self._supervisor = worker, supervisor
        self._registry = ActiveRunRegistry()
        # 已送出取消請求的 run（供事件流結束後判定補寫 cancelled 或 failed）
        self._cancel_requested: set[str] = set()

    @property
    def registry(self) -> ActiveRunRegistry:
        return self._registry

    def execute(self, plan: ExecutionPlan) -> int:
        # start_sequence=1：accept() 不再預寫 RunAccepted，worker 的 ACCEPTED 就是
        # 該 run 的第一個事件（QA S8：避免兩條同名 RunAccepted）。
        request = self._worker.request(plan.run_id, {
            "tool_id": plan.tool_id, "arguments": plan.arguments, "start_sequence": 1,
        })
        self._registry.register(plan.run_id, self._worker, plan.arguments.get("output_path"))
        try:
            count = 0
            for event in self._worker.run(request):
                self._supervisor.ingest(event_to_jsonl(event))
                count += 1
            return count
        finally:
            self._registry.unregister(plan.run_id)
            # 事件流已結束卻無終態（取消落在 GP flush 窗口、worker 半路死亡）→
            # 補寫 RunFinished，否則 run 永久停在 running（GUI 永遠「取消中」）。
            try:
                self._supervisor.ensure_terminal(
                    plan.run_id, cancelled=plan.run_id in self._cancel_requested)
            except Exception:  # 補寫是盡力而為，不得掩蓋 worker 的原始例外
                pass
            finally:
                self._cancel_requested.discard(plan.run_id)

    def cancel_run(self, run_id: str, grace_seconds: int = 30) -> str:
        """SPEC §17/§30 取消階梯：合作 → graceful cleanup → wait timeout → forced kill。

        回傳四種語義：
        - "not_active"：registry 無此 run（從未執行或已反註冊）
        - "already_finished"：send_cancel 時程序已退出——或取消遲於最後檢查點，
          run 已帶正常終態（succeeded/failed）收尾；正常收尾與取消的競態，
          無需也不該再取消
        - "cancelled_cooperatively"：grace 內收到**因取消而發出**的 FINISHED
        - "cancelled_forced"：wait 逾時 → kill → 補記 RUN_CANCEL_TIMEOUT 鏈。
          **語義分兩種（B-3）**：worker 支援硬殺（`supports_hard_kill=True`，
          ArcGIS）時是真的終止了運算核心，輸出由 runtime 立即清；不支援時
          （QGIS 的 `qgis_process`）只代表「已請求強制」，子行程最長 300 秒後
          自行結束，輸出由 worker 返回後清理。回報字串相同，真相不同——呼叫端
          不得把它讀成「子行程已死」。

        競態防護：wait_finished 逾時後、kill 之前重查 handle.finished——FINISHED
        若剛好在此窗口抵達，仍走合作分支，不誤殺已正常收尾的 run。另 KF-033：
        wait_finished 為真只保證「FINISHED 已抵達」，不保證是取消造成的——GP
        後收尾窗口內抵達的取消會看到正常 succeeded 的 FINISHED，此時必須回
        already_finished 而不是謊報 cancelled_cooperatively（見 handle
        .finished_status）。
        """
        entry = self._registry.get(run_id)
        if entry is None:
            return "not_active"
        handle, output_path = entry
        sequence = self._supervisor.next_sequence(run_id)
        try:
            handle.send_cancel(run_id, sequence)
        except WorkerProcessError:
            return "already_finished"
        self._cancel_requested.add(run_id)
        if handle.wait_finished(grace_seconds) or handle.finished:
            if handle.finished_status in ("succeeded", "failed"):
                return "already_finished"
            return "cancelled_cooperatively"
        handle.kill()
        # send_cancel 的控制 sequence 未進 store，Error 直接落在該格（相鄰兩格補記）。
        self._supervisor.record_forced_cancellation(run_id, sequence, grace_seconds)
        if handle.supports_hard_kill:
            # worker 真的被殺死 → 沒有人會再清輸出，runtime 現在清。
            _remove_quietly(output_path)
        # 不能硬殺的 worker（QGIS）：qgis_process 仍可能在寫檔（最長 300s），
        # 此刻刪只會與寫檔競態（Windows 上多數變成無效刪除）。worker 在子行程
        # 返回後會自行 _discard_partial_output，清理責任交回給它。
        return "cancelled_forced"


# 與 worker 端同一組：只刪主檔會留下孤兒 .shx/.dbf（POC 5.4 禁止）
_SIDECAR_EXTENSIONS = (".shx", ".dbf", ".prj", ".cpg")


def _remove_quietly(path: str | None) -> None:
    """盡力刪除強制取消後的部分輸出家族（主檔 + shapefile sidecar）。

    不存在或刪除失敗都靜默（recovery scan 會再掃）；取消事件本身已由
    supervisor 記錄，清理失敗不應掩蓋它。
    """
    if not path:
        return
    stem = os.path.splitext(path)[0]
    for candidate in [path] + [stem + ext for ext in _SIDECAR_EXTENSIONS]:
        try:
            if os.path.exists(candidate):
                os.remove(candidate)
        except OSError:
            pass


def event_to_jsonl(event: dict) -> bytes:
    import json
    return (json.dumps(event, ensure_ascii=False) + "\n").encode("utf-8")
