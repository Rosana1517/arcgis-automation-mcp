# -*- coding: utf-8 -*-
"""依 tool_id 惰性組裝受控執行編排器（buffer / kml_export 共用同一 run_store）。

orchestrator.tool_id 決定 registry 驗證的工具與 worker 的執行分支，所以每個
工具必須用各自的編排器；但 detect_environment 是冷探測（ArcMap 上十餘秒），
故 buffer 於啟動時建好，其餘工具首次使用才建——啟動不多付一次成本。
"""
from __future__ import annotations


class ToolRouter:
    def __init__(self, run_store_path, primary) -> None:
        self._run_store_path = run_store_path
        self._orchestrators = {"buffer": primary}

    def get(self, tool: str):
        """取 tool 的編排器；未知工具惰性建立（registry 會 fail-closed 拒絕）。"""
        orch = self._orchestrators.get(tool)
        if orch is None:
            from arcgis_automation import composition_root
            orch = composition_root.build_buffer_orchestrator(
                run_store_path=self._run_store_path, tool=tool)
            self._orchestrators[tool] = orch
        return orch
