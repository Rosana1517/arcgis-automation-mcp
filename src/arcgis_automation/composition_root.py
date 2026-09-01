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
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Callable

from arcgis_automation import engine_router
from arcgis_automation.adapters.arcpy_legacy_bridge_adapter import ArcMapLegacyBridgeAdapter
from arcgis_automation.adapters.arcpy_pro_adapter import ArcPyProAdapter
from arcgis_automation.adapters.protocol import GISAdapter
from arcgis_automation.engine_router import DetectedEnvironment
from arcgis_automation.jobs_store import ADAPTER_ARCPY_LEGACY, ADAPTER_ARCPY_PRO, JobsStore
from arcgis_automation.llm_clients.agent_registry import LLMAgent, build_llm_client
from arcgis_automation.mcp_tools import MCPTools
from arcgis_automation.requirement_intake import RequirementIntake

DEFAULT_PREVIEW_DIR = Path.home() / ".arcgis-automation" / "previews"


def _configured_default_preview_dir() -> Path:
    """Allow packaged runs to keep previews beside their isolated test data."""
    configured = os.environ.get("ARCGIS_PREVIEW_DIR", "").strip()
    return Path(configured) if configured else DEFAULT_PREVIEW_DIR


class LLMConfigMissingError(Exception):
    """啟動 RequirementIntake 需要的 LLM 環境變數沒設定。"""


class BridgeTimeoutConfigError(Exception):
    """ARCGIS_BRIDGE_TIMEOUT_SECONDS 設了值，但不是合法的正整數秒數。"""


def _resolve_bridge_timeout_seconds() -> int | None:
    """讀取可選的逾時環境變數，回傳解析後的秒數；沒設就回傳 None。

    回傳 None（而不是類別的預設值 60）讓呼叫端可以選擇完全不傳
    timeout_seconds 這個 kwarg，交給 ArcMapLegacyBridgeAdapter 自己的
    預設值生效——避免這裡的 60 跟類別裡的 60 兩處常數各自維護、將來改
    其中一處忘了改另一處。
    """
    raw_value = os.environ.get("ARCGIS_BRIDGE_TIMEOUT_SECONDS", "").strip()
    if not raw_value:
        return None

    try:
        parsed = int(raw_value)
    except ValueError:
        parsed = None

    if parsed is None or parsed <= 0:
        raise BridgeTimeoutConfigError(
            f"環境變數 ARCGIS_BRIDGE_TIMEOUT_SECONDS 的值不合法：{raw_value!r}"
            "（必須是正整數秒數，例如 180）。"
        )
    return parsed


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
