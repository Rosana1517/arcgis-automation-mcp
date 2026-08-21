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

from pathlib import Path
from typing import Callable

from arcgis_automation import engine_router
from arcgis_automation.adapters.arcpy_legacy_bridge_adapter import ArcMapLegacyBridgeAdapter
from arcgis_automation.adapters.arcpy_pro_adapter import ArcPyProAdapter
from arcgis_automation.adapters.protocol import GISAdapter
from arcgis_automation.engine_router import DetectedEnvironment
from arcgis_automation.jobs_store import ADAPTER_ARCPY_LEGACY, ADAPTER_ARCPY_PRO, JobsStore
from arcgis_automation.mcp_tools import MCPTools

DEFAULT_PREVIEW_DIR = Path.home() / ".arcgis-automation" / "previews"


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
        adapters[ADAPTER_ARCPY_LEGACY] = ArcMapLegacyBridgeAdapter(python27_exe=env.python_exe)

    return MCPTools(
        store=store if store is not None else JobsStore(),
        adapters=adapters,
        preview_dir=preview_dir if preview_dir is not None else DEFAULT_PREVIEW_DIR,
    )
