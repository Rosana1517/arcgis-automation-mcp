# -*- coding: utf-8 -*-
"""依 (引擎, tool_id) 惰性組裝受控執行編排器（buffer / kml_export 共用同一 run_store）。

orchestrator.tool_id 決定 registry 驗證的工具與 worker 的執行分支，所以每個
工具必須用各自的編排器；但 detect_environment 是冷探測（ArcMap 上十餘秒），
故 buffer 於啟動時建好，其餘工具首次使用才建——啟動不多付一次成本。

P1-1 起多了引擎維度：同一個 tool 在 arcpy_legacy 與 qgis 上是兩份編排器
（不同 profile／不同 worker），鍵因此是 (engine, tool)。預設 engine="arcmap"
讓既有呼叫端行為完全不變。
"""
from __future__ import annotations

DEFAULT_ENGINE = "arcmap"


class ToolRouter:
    def __init__(self, run_store_path, primary, qgis_builder=None) -> None:
        self._run_store_path = run_store_path
        # primary=None：這台機器沒有 ArcGIS 引擎，arcmap 的請求一律走惰性建立
        # 路徑（composition_root 會拋 AdapterNotFoundError，plan 端回明確錯誤）。
        self._orchestrators = {} if primary is None else {(DEFAULT_ENGINE, "buffer"): primary}
        self._qgis_builder = qgis_builder

    def get(self, tool: str, engine: str = DEFAULT_ENGINE):
        """取 (engine, tool) 的編排器；未知組合惰性建立（registry 會 fail-closed 拒絕）。"""
        key = (engine, tool)
        orch = self._orchestrators.get(key)
        if orch is None:
            if engine == "qgis":
                orch = self._build_qgis(tool)
            else:
                from arcgis_automation import composition_root
                orch = composition_root.build_buffer_orchestrator(
                    run_store_path=self._run_store_path, tool=tool)
            self._orchestrators[key] = orch
        return orch

    def _build_qgis(self, tool: str):
        builder = self._qgis_builder
        if builder is None:
            from arcgis_automation.qgis_orchestration import (
                build_qgis_buffer_orchestrator,
            )
            builder = build_qgis_buffer_orchestrator
        return builder(run_store_path=self._run_store_path, tool=tool)

    def orchestrators(self) -> dict:
        """已建立的 (engine, tool) → 編排器（取消／診斷需要跨引擎查找）。"""
        return dict(self._orchestrators)
