"""組裝根：依這台機器的環境偵測結果，組出一份現成可用的 MCPTools。

補上 project_state.md 已知問題 #5——v1 spec 從一開始沒規劃這塊，Legacy Bridge
（arcpy_legacy_bridge_adapter.py）做好且真機驗證過之後，一直沒有任何地方真的把它
接進 MCPTools 的 adapter 登記表，這支檔案補上這個缺口。

⚠️ 已知限制：ArcPyProAdapter 這條路徑假設呼叫這支程式的 Python 進程本身就 import
得到 arcpy.mp——但 ArcGIS Pro 的 arcpy 是它自己的內嵌 Python 3 環境
（arcgispro-py3），跟本專案主體用的 Python 3.9 不一定是同一個直譯器，理論上可能
碰到跟 Legacy Adapter 當初一樣的跨行程問題。這台開發機沒有裝 ArcGIS Pro，沒辦法
實測驗證，先照 v1 spec 原本的假設走（Pro 走 in-process），等有 Pro 機器時要重新
檢查這個假設成不成立。

本檔有兩條平行入口線（D-015 / KF-012）：
- build_mcp_tools／build_requirement_intake：舊棧（MCPTools + adapters）。
- build_buffer_orchestrator：v2.5 契約層的 Buffer 垂直切片入口
  （ToolRegistry → ToolExecutionService → ExecutionRuntime → RunStore），
  產品端從這裡走「受控執行」鏈；舊棧入口暫時保留給舊 GUI。
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Callable

from arcgis_automation import engine_router
from arcgis_automation.adapters.arcpy_legacy_bridge_adapter import ArcMapLegacyBridgeAdapter
from arcgis_automation.adapters.arcpy_pro_adapter import ArcPyProAdapter
from arcgis_automation.adapters.protocol import GISAdapter
from arcgis_automation.buffer_orchestrator import BufferOrchestrator
from arcgis_automation.contracts import CapabilityProfile
from arcgis_automation.engine_router import (
    BridgeTimeoutConfigError,  # noqa: F401 — re-exported for tests
    DetectedEnvironment,
    _resolve_bridge_timeout_seconds,
)
from arcgis_automation.execution_runtime import ExecutionRuntime
from arcgis_automation.execution_service import ToolExecutionService
from arcgis_automation.execution_supervisor import ExecutionSupervisor
from arcgis_automation.jobs_store import ADAPTER_ARCPY_LEGACY, ADAPTER_ARCPY_PRO, JobsStore
from arcgis_automation.llm_clients.agent_registry import LLMAgent, build_llm_client
from arcgis_automation.mcp_tools import MCPTools
from arcgis_automation.requirement_intake import RequirementIntake
from arcgis_automation.run_store import RunStoreRepository
from arcgis_automation.tool_registry import ToolRegistry
from arcgis_automation.worker_process import ArcGISWorkerProcess

DEFAULT_PREVIEW_DIR = Path.home() / ".arcgis-automation" / "previews"
DEFAULT_RUN_STORE_PATH = Path.home() / ".arcgis-automation" / "runs.db"

# engine_router 說 adapter id（arcpy_legacy／arcpy_pro），contracts 層說產品
# backend（arcmap／arcgis_pro）——ToolDefinition.supported_backends 是產品名
# （見 tool_registry.default_tool_definitions 與 test_tool_registry_contracts
# 的 ready_arcmap）。組裝邊界負責翻譯；未知 adapter 原樣帶入，讓 supported_
# backends 檢查 fail-closed 拒絕。
_PRODUCT_BACKEND_BY_ADAPTER = {
    ADAPTER_ARCPY_PRO: "arcgis_pro",
    ADAPTER_ARCPY_LEGACY: "arcmap",
}


def _configured_default_preview_dir() -> Path:
    """Allow packaged runs to keep previews beside their isolated test data."""
    configured = os.environ.get("ARCGIS_PREVIEW_DIR", "").strip()
    return Path(configured) if configured else DEFAULT_PREVIEW_DIR


def _configured_run_store_path(run_store_path: Path | None) -> Path:
    """run store 路徑：注入值 > ARCGIS_RUN_STORE > 使用者目錄預設值。"""
    if run_store_path is not None:
        return run_store_path
    configured = os.environ.get("ARCGIS_RUN_STORE", "").strip()
    return Path(configured) if configured else DEFAULT_RUN_STORE_PATH


def build_buffer_orchestrator(
    detect_environment: Callable[[], DetectedEnvironment] = engine_router.detect_environment,
    run_store_path: Path | None = None,
    tool: str = "buffer",
) -> BufferOrchestrator:
    """組裝根：v2.5 契約層 Buffer 垂直切片入口（D-015 / KF-012）。

    與 build_mcp_tools（舊棧 MCPTools）平行：這邊組出的是受控執行鏈——
    ToolRegistry（合約驗證）→ ToolExecutionService（核准閘＋durable
    RunAccepted）→ ExecutionRuntime（把 ArcGISWorkerProcess 的事件灌進
    RunStore）。偵測到的直譯器就是 worker 子行程的 Python（ArcMap 機器上
    是 ArcGIS 自帶的那個），逾時解析沿用 engine_router 的橋接逾時設定。

    CapabilityProfile 由偵測結果映射：detect_environment 要嘛拋
    AdapterNotFoundError（沒有可用 GIS），要嘛回一個真實 backend——
    所以 status="ready"、arcpy_available 由 backend 是否為已知 GIS
    adapter 決定（DetectedEnvironment 沒有獨立的授權/arcpy 欄位）。
    backend 走 adapter id → 產品名翻譯（見 _PRODUCT_BACKEND_BY_ADAPTER）。
    """
    env = detect_environment()
    profile = CapabilityProfile(
        backend=_PRODUCT_BACKEND_BY_ADAPTER.get(env.adapter_used, env.adapter_used),
        status="ready",
        python_executable=env.python_exe,
        arcpy_available=env.adapter_used in (ADAPTER_ARCPY_PRO, ADAPTER_ARCPY_LEGACY),
    )
    store_path = _configured_run_store_path(run_store_path)
    store_path.parent.mkdir(parents=True, exist_ok=True)
    run_store = RunStoreRepository(store_path)
    worker_script = Path(__file__).parent / "arcmap_buffer_worker.py"
    timeout_seconds = _resolve_bridge_timeout_seconds() or 60
    worker = ArcGISWorkerProcess(str(env.python_exe), worker_script, timeout_seconds=timeout_seconds)
    registry = ToolRegistry()
    runtime = ExecutionRuntime(worker, ExecutionSupervisor(run_store))
    service = ToolExecutionService(registry, run_store, profile)
    return BufferOrchestrator(registry, profile, service, runtime, run_store, tool_id=tool)


class LLMConfigMissingError(Exception):
    """啟動 RequirementIntake 需要的 LLM 環境變數沒設定。"""


def build_mcp_tools(
    store: JobsStore | None = None,
    preview_dir: Path | None = None,
    detect_environment: Callable[[], DetectedEnvironment] = engine_router.detect_environment,
) -> MCPTools:
    """組裝根：偵測這台機器該用哪個 Adapter，組出對應的 MCPTools。

    Pro 機器走 in-process 的 ArcPyProAdapter；ArcMap 機器走跨行程橋接的
    ArcMapLegacyBridgeAdapter（用偵測到的那個 python.exe），呼叫端不需要知道
    要選哪一個——這正是 Engine Router 從一開始存在的理由。
    """
    env = detect_environment()
    adapters: dict[str, GISAdapter] = {}

    if env.adapter_used == ADAPTER_ARCPY_PRO:
        adapters[ADAPTER_ARCPY_PRO] = ArcPyProAdapter()
    elif env.adapter_used == ADAPTER_ARCPY_LEGACY:
        timeout_seconds = _resolve_bridge_timeout_seconds()
        if timeout_seconds is None:
            adapters[ADAPTER_ARCPY_LEGACY] = ArcMapLegacyBridgeAdapter(python27_exe=env.python_exe)
        else:
            adapters[ADAPTER_ARCPY_LEGACY] = ArcMapLegacyBridgeAdapter(
                python27_exe=env.python_exe, timeout_seconds=timeout_seconds
            )

    return MCPTools(
        store=store if store is not None else JobsStore(),
        adapters=adapters,
        preview_dir=preview_dir if preview_dir is not None else _configured_default_preview_dir(),
    )


def build_requirement_intake(
    store: JobsStore | None = None,
    preview_dir: Path | None = None,
    detect_environment: Callable[[], DetectedEnvironment] = engine_router.detect_environment,
) -> RequirementIntake:
    """補上已知問題 #1：把 requirement_intake.py 接進組裝根。

    LLM 廠商選定為使用者自帶的 OpenAI-compatible 端點（見 llm_clients/
    openai_compatible_client.py 的說明），設定從環境變數讀（LLM_BASE_URL /
    LLM_API_KEY / LLM_MODEL），缺一個就直接失敗——金鑰不該有預設值，
    悄悄用假設定跑起來比明確報錯更危險。

    LLM_AGENT 環境變數決定使用哪種人格：
      openai_compatible（預設）→ 一般需求分析助手
      gis_analyst              → msitarzewski/agency-agents GIS Analyst 專家人格
                                 （CRS 一致性、ColorBrewer 配色、步驟依賴檢查等）
    支援後續持續新增第三方 agent，只需在 agent_registry.py 補一筆即可。
    """
    store = store if store is not None else JobsStore()
    mcp_tools = build_mcp_tools(store=store, preview_dir=preview_dir, detect_environment=detect_environment)

    env = {
        "LLM_BASE_URL": os.environ.get("LLM_BASE_URL"),
        "LLM_API_KEY": os.environ.get("LLM_API_KEY"),
        "LLM_MODEL": os.environ.get("LLM_MODEL"),
    }
    missing = [name for name, value in env.items() if not value]
    if missing:
        raise LLMConfigMissingError(f"缺少環境變數：{', '.join(missing)}（見 .env.example）。")

    llm = build_llm_client(
        agent=LLMAgent(os.environ.get("LLM_AGENT", "").strip().lower())
        if os.environ.get("LLM_AGENT", "").strip()
        else None,
        base_url=env["LLM_BASE_URL"],
        api_key=env["LLM_API_KEY"],
        model=env["LLM_MODEL"],
    )
    return RequirementIntake(
        store,
        llm,
        mcp_tools,
        detect_adapter=lambda: detect_environment().adapter_used,
    )
