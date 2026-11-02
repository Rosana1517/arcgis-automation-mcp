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
from typing import Any, Callable

from arcgis_automation import engine_router
from arcgis_automation.adapters.arcpy_legacy_bridge_adapter import ArcMapLegacyBridgeAdapter
from arcgis_automation.adapters.arcpy_pro_adapter import ArcPyProAdapter
from arcgis_automation.adapters.protocol import GISAdapter
from arcgis_automation.adapters.qgis_adapter import QgisAdapter
from arcgis_automation.buffer_orchestrator import BufferOrchestrator
from arcgis_automation.contracts import CapabilityProfile
from arcgis_automation.engine_router import (
    AdapterNotFoundError,
    BridgeTimeoutConfigError,  # noqa: F401 — re-exported for tests
    DetectedEnvironment,
    _resolve_bridge_timeout_seconds,
)
from arcgis_automation.engine_selection import detect_qgis as _detect_qgis
from arcgis_automation.engine_selection import select_engine
from arcgis_automation.execution_runtime import ExecutionRuntime
from arcgis_automation.execution_service import ToolExecutionService
from arcgis_automation.execution_supervisor import ExecutionSupervisor
from arcgis_automation.jobs_store import (
    ADAPTER_ARCPY_LEGACY,
    ADAPTER_ARCPY_PRO,
    ADAPTER_QGIS,
    JobsStore,
)
from arcgis_automation.llm_clients.agent_registry import (
    LOCAL_ONLY_AGENTS,
    build_llm_client,
    resolve_llm_agent,
)
from arcgis_automation.mcp_tools import MCPTools
from arcgis_automation.requirement_intake import RequirementIntake
from arcgis_automation.run_store import RunStoreRepository
from arcgis_automation.tool_registry import ToolRegistry
from arcgis_automation.worker_process import ArcGISWorkerProcess
from arcgis_automation.workspace_paths import is_path_within, resolve_workspace_root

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


class PreviewDirOutsideWorkspaceError(Exception):
    """ARCGIS_PREVIEW_DIR 設在 ARCGIS_WORKSPACE_ROOT 之外。

    預覽重導向會把輸出改寫到預覽目錄（mcp_tools.py），接著 workspace_paths 的
    邊界政策會對它做檢查。預覽目錄若落在政策根之外，產品等於產生一個「自己
    的政策一定會拒絕」的路徑——所有會產出檔案的動作都在預覽階段失敗。與其
    讓它晚到預覽階段才以難懂的 WorkspaceBoundaryError 收場，不如在組裝階段就
    明確報錯（缺陷 B 方案 2 護欄）。
    """


def _configured_default_preview_dir() -> Path:
    """預覽輸出目錄解析（缺陷 B 修復：方案 1 主修 + 方案 2 護欄）。

    方案 1（主修）：未設 ARCGIS_PREVIEW_DIR 時，預設值由 ARCGIS_WORKSPACE_ROOT
    衍生成 <ROOT>/.previews，天生落在已授權邊界內（D-018）——這樣預覽重導向
    寫出的路徑就不會被 workspace_paths 的邊界政策拒絕掉產品自己產生的路徑
    （原本的 DEFAULT_PREVIEW_DIR 在使用者家目錄、必在工作區外）。政策根未
    設定時（實際操作會由 fail-closed 邊界政策擋下）退回家目錄預設值，維持舊
    行為、不在此處改變 fail-closed 語義。

    方案 2（護欄）：使用者自行設定 ARCGIS_PREVIEW_DIR 卻落在政策根之外時，
    在組裝階段就拋 PreviewDirOutsideWorkspaceError，而不是讓它晚到預覽階段
    才失敗。政策根未設定時無根可比，略過此檢查（交由邊界政策的 root_unset
    處置），避免在這裡改寫 fail-closed 行為。
    """
    root = resolve_workspace_root()
    configured = os.environ.get("ARCGIS_PREVIEW_DIR", "").strip()
    if configured:
        if root is not None and not is_path_within(root, configured):
            raise PreviewDirOutsideWorkspaceError(
                u"ARCGIS_PREVIEW_DIR（%s）不在 ARCGIS_WORKSPACE_ROOT（%s）之內；"
                u"預覽輸出會被工作區邊界政策拒絕。請將它設為工作區內的目錄"
                u"（例如 <ROOT>\\.previews），或移除此變數改用預設值。"
                % (configured, root)
            )
        return Path(configured)
    if root is not None:
        return Path(root) / ".previews"
    return DEFAULT_PREVIEW_DIR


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


def resolve_run_engine(visible: bool = False) -> tuple[DetectedEnvironment | None, str]:
    """決定這次執行要用哪個引擎，回傳 `(env, adapter_used)`。

    可見模式（QGIS Desktop 視窗）**完全不偵測 ArcGIS**。這不是省時間的微優化：
    `detect_environment()` 找不到 ArcGIS 時會拋 `AdapterNotFoundError`，而
    `run_workflow` 原本在開視窗**之前**就呼叫它——實測結果是「勾了可見模式、
    按執行」只得到「找不到任何可用的 ArcGIS Pro 或 ArcMap 安裝」，QGIS 視窗
    從頭到尾沒出現。可見模式要的是 QGIS，不該被 ArcGIS 的存在與否綁住。

    回傳 `env=None` 同時讓 `build_mcp_tools` 只登記 QGIS adapter（它本來就
    容錯：抓不到 ArcGIS 會續行）。
    """
    if visible:
        return None, ADAPTER_QGIS
    env = engine_router.detect_environment()
    return env, env.adapter_used


def build_mcp_tools(
    store: JobsStore | None = None,
    preview_dir: Path | None = None,
    # 允許回 None：可見模式不偵測 ArcGIS（見 resolve_run_engine），而這個函式
    # 本來就容錯——抓不到 ArcGIS 只是少登記一個 adapter，不是錯誤。
    detect_environment: Callable[[], DetectedEnvironment | None] = engine_router.detect_environment,
    detect_qgis: Callable[[], str | None] = _detect_qgis,
    visible_session: Any = None,
) -> MCPTools:
    """組裝根：登記這台機器上「所有可用」的引擎 Adapter（雙棲）。

    - ArcGIS：Pro 走 in-process ArcPyProAdapter、ArcMap 走跨行程
      ArcMapLegacyBridgeAdapter；偵測不到就跳過（不再讓整個組裝失敗）。
    - QGIS：偵測到安裝就登記 QgisAdapter（零授權運算核心，Phase 2 MVP）。
    每個 job 實際用哪個引擎，由 select_engine 依專案副檔名/override 決定後，以
    adapter_used 存進 job；mcp_tools._adapter_for 再據此在這份登記表查出 adapter。
    兩個引擎都偵測不到才拋 AdapterNotFoundError（fail-closed）。
    """
    adapters: dict[str, GISAdapter] = {}
    try:
        env: DetectedEnvironment | None = detect_environment()
    except AdapterNotFoundError:
        env = None  # 無 ArcGIS：若有 QGIS 仍可續行

    if env is not None and env.adapter_used == ADAPTER_ARCPY_PRO:
        adapters[ADAPTER_ARCPY_PRO] = ArcPyProAdapter()
    elif env is not None and env.adapter_used == ADAPTER_ARCPY_LEGACY:
        timeout_seconds = _resolve_bridge_timeout_seconds()
        if timeout_seconds is None:
            adapters[ADAPTER_ARCPY_LEGACY] = ArcMapLegacyBridgeAdapter(python27_exe=env.python_exe)
        else:
            adapters[ADAPTER_ARCPY_LEGACY] = ArcMapLegacyBridgeAdapter(
                python27_exe=env.python_exe, timeout_seconds=timeout_seconds
            )

    if detect_qgis() is not None:
        # visible_session 非 None ＝ 使用者要求「看得到 QGIS 視窗在跑」：
        # 同一個 QgisAdapter，只把執行核心從 qgis_process CLI 換成進程內
        # processing。參數一字不改，所以兩條路的成果必然相同。
        adapters[ADAPTER_QGIS] = QgisAdapter(visible=visible_session)

    if not adapters:
        raise AdapterNotFoundError("此機器找不到任何可用的 ArcGIS 或 QGIS 引擎。")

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
    # Local Only agent（Ollama）跑在本機：金鑰無意義、base_url 可用內建預設，
    # 只有 LLM_MODEL 仍必填。雲端 agent 則三者皆必填（金鑰缺了就該明確報錯）。
    agent = resolve_llm_agent()
    required = ["LLM_MODEL"] if agent in LOCAL_ONLY_AGENTS else list(env)
    missing = [name for name in required if not env[name]]
    if missing:
        raise LLMConfigMissingError(f"缺少環境變數：{', '.join(missing)}（見 .env.example）。")

    llm = build_llm_client(agent=agent, base_url=env["LLM_BASE_URL"] or "",
                           api_key=env["LLM_API_KEY"] or "", model=env["LLM_MODEL"])
    return RequirementIntake(
        store,
        llm,
        mcp_tools,
        # 雙棲：job 引擎依專案副檔名/override 由 select_engine 決定（.qgs→qgis、
        # .mxd→arcpy 家族由偵測細分）；無參呼叫（舊行為）退回自動偵測。
        detect_adapter=lambda project_path=None: select_engine(
            project_path, detect_environment=detect_environment),
    )
