# -*- coding: utf-8 -*-
"""QGIS 引擎的 v2.5 契約層組裝（P1-1：GUI 接雙引擎）。

與 `composition_root.build_buffer_orchestrator`（ArcGIS 版）平行：同一組
ToolRegistry → ToolExecutionService → ExecutionRuntime → RunStore 零件，
差別只在三處，且都是「引擎事實」而非實作偏好：

1. `CapabilityProfile.backend = "qgis"`——registry 的 supported_backends 檢查
   據此放行（`tool_registry` 只有 buffer 標了 qgis）；
2. worker 是 in-process 的 `QgisWorker`（見其 docstring：qgis_process 本身
   已是外部行程，隔離在那一層）；
3. run store 與 ArcGIS 引擎共用同一份——GUI 的佇列／事件／取消都只看一個
   store，runtime_id 欄位用來區分這一筆是哪個引擎跑的。

刻意不重用 `composition_root.build_buffer_orchestrator`：那支的
`detect_environment()` 是定義時綁定的預設參數，且 worker 寫死成
`arcmap_buffer_worker.py`／ArcMap 的 Python 2.7；把 QGIS 塞進去只會讓兩邊
互相牽制。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

from arcgis_automation.buffer_orchestrator import BufferOrchestrator
from arcgis_automation.contracts import CapabilityProfile
from arcgis_automation.execution_runtime import ExecutionRuntime
from arcgis_automation.execution_service import ToolExecutionService
from arcgis_automation.execution_supervisor import ExecutionSupervisor
from arcgis_automation.jobs_store import ADAPTER_QGIS
from arcgis_automation.qgis_worker import QgisWorker
from arcgis_automation.run_store import RunStoreRepository
from arcgis_automation.tool_registry import ToolRegistry

DEFAULT_RUN_STORE_PATH = Path.home() / ".arcgis-automation" / "runs.db"


def _run_store_path(override: Path | None) -> Path:
    """注入值 > ARCGIS_RUN_STORE > 使用者目錄預設（與 composition_root 同規則）。"""
    if override is not None:
        return Path(override)
    configured = os.environ.get("ARCGIS_RUN_STORE", "").strip()
    return Path(configured) if configured else DEFAULT_RUN_STORE_PATH


def qgis_profile() -> CapabilityProfile:
    """QGIS 引擎的能力宣告：backend=qgis、無 arcpy、直譯器是本行程的 Py3。"""
    return CapabilityProfile(
        backend=ADAPTER_QGIS,
        status="ready",
        product="QGIS",
        version=os.environ.get("ARCGIS_QGIS_VERSION", "unknown"),
        runtime_type="external-process",
        python_version="%d.%d" % sys.version_info[:2],
        python_executable=sys.executable,
        arcpy_available=False,
    )


def build_qgis_buffer_orchestrator(
    run_store_path: Path | None = None, tool: str = "buffer",
) -> BufferOrchestrator:
    """組出 QGIS 的 Buffer 垂直切片編排器（preview／submit／run_plan／cancel）。"""
    store_path = _run_store_path(run_store_path)
    store_path.parent.mkdir(parents=True, exist_ok=True)
    run_store = RunStoreRepository(store_path)
    profile = qgis_profile()
    registry = ToolRegistry()
    runtime = ExecutionRuntime(QgisWorker(), ExecutionSupervisor(run_store))
    service = ToolExecutionService(registry, run_store, profile)
    return BufferOrchestrator(registry, profile, service, runtime, run_store, tool_id=tool)


__all__: list[str] = ["build_qgis_buffer_orchestrator", "qgis_profile"]
