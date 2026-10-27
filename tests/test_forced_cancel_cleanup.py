# -*- coding: utf-8 -*-
"""B-3：強制取消後「誰負責清輸出」由 worker 的 `supports_hard_kill` 決定。

`cancel_run` 對兩種 worker 都回 `cancelled_forced`，但真相不同（見
`ExecutionRuntime.cancel_run` docstring）：

- ArcGIS（`supports_hard_kill=True`）：`process.kill()` 真的殺掉 Py2.7 子行程，
  之後沒有人會再動那份輸出 → runtime 必須**立刻清**。
- QGIS（`supports_hard_kill=False`）：`qgis_process` 是
  `qgis_geoprocessing.run_algorithm` 裡 `subprocess.run(..., timeout=300)` 建立的，
  worker 拿不到 Popen 控制碼，`kill()` 只設旗標 → 子行程最長 300 秒後才自行結束。
  此刻刪檔只會與仍在寫檔的子行程競態（Windows 上多數變成無效刪除），清理責任
  交回 worker 在子行程返回後的 `_discard_partial_output`。

本檔只驗「清理責任歸屬」與「能力宣告」；取消事件鏈本身由
`test_execution_runtime.py` 覆蓋，QGIS worker 端清理由 `test_qgis_worker.py`
的 `test_cancel_after_execution_discards_output_family` 覆蓋。
"""
from __future__ import annotations

from pathlib import Path
from uuid import uuid4

import pytest

from arcgis_automation.adapters.qgis_adapter import QgisAdapter
from arcgis_automation.execution_runtime import ExecutionRuntime
from arcgis_automation.execution_supervisor import ExecutionSupervisor
from arcgis_automation.qgis_worker import QgisWorker
from arcgis_automation.run_store import RunStoreRepository
from arcgis_automation.worker_process import ArcGISWorkerProcess

_FAMILY = (".shp", ".shx", ".dbf", ".prj", ".cpg")


class _IdleWorker:
    """本檔不跑 execute，只需要一個能塞進 ExecutionRuntime 的 transport。"""

    def request(self, run_id, payload):
        return b""

    def run(self, request):
        return iter(())


class _StubbornHandle:
    """不回應取消（wait_finished/finished 恆 False）→ 必走強制分支。"""

    def __init__(self, supports_hard_kill):
        self.supports_hard_kill = supports_hard_kill
        self.killed = False

    def send_cancel(self, run_id, sequence):
        pass

    def wait_finished(self, timeout_seconds):
        return False

    @property
    def finished(self):
        return False

    def kill(self):
        self.killed = True


def _seed_family(tmp_path) -> Path:
    stem = tmp_path / "partial"
    for suffix in _FAMILY:
        Path(str(stem) + suffix).write_bytes(b"partial")
    return Path(str(stem) + ".shp")


def _forced_cancel(tmp_path, supports_hard_kill):
    """回傳 (store, run_id, handle, 取消結果)，輸出家族已預先鋪好。"""
    store = RunStoreRepository(tmp_path / "runs.db")
    run_id = store.create_run(str(uuid4()), "plan", "arcmap")
    output_path = _seed_family(tmp_path)
    handle = _StubbornHandle(supports_hard_kill)
    runtime = ExecutionRuntime(_IdleWorker(), ExecutionSupervisor(store))
    runtime.registry.register(run_id, handle, str(output_path))
    try:
        result = runtime.cancel_run(run_id, grace_seconds=1)
    finally:
        runtime.registry.unregister(run_id)
    return store, run_id, handle, result


def test_hard_kill_worker_output_is_removed_by_runtime(tmp_path):
    """ArcGIS：kill 真的殺死子行程 → 沒有別人會清，runtime 現在清整個家族。"""
    store, run_id, handle, result = _forced_cancel(tmp_path, supports_hard_kill=True)
    assert result == "cancelled_forced"
    assert handle.killed is True
    stem = tmp_path / "partial"
    for suffix in _FAMILY:
        assert Path(str(stem) + suffix).exists() is False
    assert store.get_run(run_id)["status"] == "cancelled"


def test_soft_kill_worker_output_is_left_for_worker_to_clean(tmp_path):
    """QGIS：子行程可能還在寫檔 → runtime 不得刪，清理留給 worker。"""
    store, run_id, handle, result = _forced_cancel(tmp_path, supports_hard_kill=False)
    assert result == "cancelled_forced"  # 對外語義不變（呼叫端不得讀成「子行程已死」）
    assert handle.killed is True
    stem = tmp_path / "partial"
    for suffix in _FAMILY:
        assert Path(str(stem) + suffix).exists() is True
    assert store.get_run(run_id)["status"] == "cancelled"


def test_soft_kill_still_records_the_same_forced_chain(tmp_path):
    """不能因為不清輸出就少記事件：取消鏈與 run 終態兩種 worker 必須一致。"""
    store, run_id, _handle, _result = _forced_cancel(tmp_path, supports_hard_kill=False)
    replay = store.replay_events(run_id)
    assert [event["event_type"] for event in replay] == ["Error", "RunFinished"]
    assert replay[0]["payload"] == {"normalized_error": "RUN_CANCEL_TIMEOUT",
                                    "forced": True, "grace_seconds": 1}
    assert replay[1]["payload"] == {"status": "cancelled"}


@pytest.mark.parametrize("build, expected", [
    (lambda: ArcGISWorkerProcess("python.exe", "worker.py"), True),
    (lambda: QgisWorker(QgisAdapter()), False),
])
def test_real_workers_declare_hard_kill_capability(build, expected):
    """能力宣告是真實 worker 的契約，不是測試替身自己編的。

    這兩個值一旦顛倒，症狀是靜默的：ArcGIS 那邊留著孤兒輸出（POC 5.4），
    QGIS 這邊則是 runtime 與仍在寫檔的 qgis_process 競態。
    """
    assert build().supports_hard_kill is expected
