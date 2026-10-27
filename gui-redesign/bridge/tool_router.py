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

    def engine_holding_pending(self, digest: str) -> str | None:
        """哪個已建立的引擎還持有這個 preview digest（None＝都沒有，B-5）。

        pending 是「每個編排器實例自己的記憶體字典」，所以跨引擎的預覽在
        execute 端只會表現成「digest 不匹配」。要給出真因，就得問其他引擎。
        """
        for (engine, _tool), orch in self._orchestrators.items():
            if orch.has_pending(digest):
                return engine
        return None

    def submit(self, engine: str, tool: str, arguments: dict,
               approved_by: str, preview_digest: str) -> dict:
        """轉發 orch.submit，並把「引擎與預覽不一致」診斷成可讀訊息（B-5）。

        plan 與 execute 指定不同引擎時，pending 落在另一個引擎的編排器裡，
        submit 只會說「digest 不匹配」——使用者被導去查 digest，真因是引擎。
        這裡先問「哪個引擎持有這個 digest」，命中就換成明確訊息；其餘情況
        原樣拋出，**仍然拒絕**（fail-closed 不變，只是訊息更準）。
        """
        from arcgis_automation.execution_service import ExecutionValidationError

        try:
            return self.get(tool, engine).submit(arguments, approved_by, preview_digest)
        except ExecutionValidationError as exc:
            holder = self.engine_holding_pending(preview_digest)
            if holder and holder != engine:
                raise ExecutionValidationError(
                    "引擎與預覽不一致：preview 在 %s 產生，execute 指定 %s；"
                    "請帶回 /api/plan 回傳的 engine" % (holder, engine)) from exc
            raise
