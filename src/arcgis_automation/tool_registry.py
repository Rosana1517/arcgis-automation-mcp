"""受控 GIS Tool Registry。

Registry 只描述與驗證工具；正式執行仍必須由上層 Application Service 管理批准。
"""
from __future__ import annotations

from typing import Any

from arcgis_automation.contracts import (
    CapabilityProfile,
    ToolDefinition,
    ToolRequest,
    validate_tool_request,
)


class ToolRegistry:
    def __init__(self, definitions: list[ToolDefinition] | None = None) -> None:
        self._definitions: dict[str, ToolDefinition] = {}
        for definition in definitions or default_tool_definitions():
            self.register(definition)

    def register(self, definition: ToolDefinition) -> None:
        if not definition.name or definition.name in self._definitions:
            raise ValueError(f"invalid or duplicate tool: {definition.name!r}")
        self._definitions[definition.name] = definition

    def list_tools(self) -> list[ToolDefinition]:
        return list(self._definitions.values())

    def get_tool(self, name: str) -> ToolDefinition | None:
        return self._definitions.get(name)

    def get_available_tools(self, profile: CapabilityProfile) -> list[ToolDefinition]:
        return [
            definition
            for definition in self._definitions.values()
            if not definition.supported_backends or profile.backend in definition.supported_backends
        ]

    def validate_tool_call(
        self, request: ToolRequest, profile: CapabilityProfile
    ) -> list[str]:
        definition = self.get_tool(request.tool)
        if definition is None:
            return [f"unknown tool: {request.tool}"]
        return validate_tool_request(request, definition, profile)


def _schema(required: list[str]) -> dict[str, Any]:
    return {"type": "object", "required": required}


def default_tool_definitions() -> list[ToolDefinition]:
    common = ["arcmap", "arcgis_pro"]
    # 雙棲（P1-1）：QGIS 只標它真的做得到的工具。buffer 是 GUI 的 Buffer 垂直
    # 切片，已由 qgis_worker 實作並真機驗證；clip／intersection 等 action 的
    # worker 分支尚未實作，故**不**在此放行（避免 registry 過了、執行期才
    # UNSUPPORTED_TOOL 的矛盾）。export_layout／kml_export 是 ArcMap 專屬。
    qgis_capable = ["arcmap", "arcgis_pro", "qgis"]
    return [
        ToolDefinition(
            name="add_layer",
            description="將既有圖層加入 ArcGIS project",
            input_schema=_schema(["layer", "data_path"]),
            supported_backends=common,
            execution_mapping="add_layer",
        ),
        ToolDefinition(
            name="buffer",
            description="建立輸入圖層的 buffer 輸出",
            input_schema=_schema(["input_layer", "output_path", "distance"]),
            supported_backends=qgis_capable,
            execution_mapping="buffer",
        ),
        ToolDefinition(
            name="clip",
            description="以裁切圖層產生輸出",
            input_schema=_schema(["input_features", "clip_features", "output_path"]),
            supported_backends=common,
            execution_mapping="clip",
        ),
        ToolDefinition(
            name="intersection",
            description="產生兩個圖層的相交輸出",
            input_schema=_schema(["input_features", "join_features", "output_path"]),
            supported_backends=common,
            execution_mapping="intersection",
        ),
        ToolDefinition(
            name="export_layout",
            description="匯出 ArcMap layout",
            input_schema=_schema(["output_path"]),
            supported_backends=["arcmap"],
            execution_mapping="export_layout",
        ),
        ToolDefinition(
            name="kml_export",
            description="將 ArcMap 專案中的圖層匯出為 KML/KMZ",
            input_schema=_schema(["project_path", "layer", "output_path"]),
            supported_backends=["arcmap"],
            execution_mapping="kml_export",
        ),
    ]


__all__ = ["ToolRegistry", "default_tool_definitions"]
