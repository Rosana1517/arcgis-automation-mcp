"""Portable GIS 的跨邊界資料契約。

此模組只處理 JSON-safe 的資料模型，不 import arcpy，也不執行任何 GIS 操作。
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


CONTRACT_SCHEMA_VERSION = "1.0"


@dataclass
class CapabilityProfile:
    schema_version: str = CONTRACT_SCHEMA_VERSION
    backend: str = "unknown"
    product: str = "unknown"
    version: str = "unknown"
    runtime_type: str = "unknown"
    python_version: str = "unknown"
    python_executable: str = ""
    arcpy_available: bool = False
    license_status: str = "unknown"
    extensions: dict[str, bool] = field(default_factory=dict)
    diagnostics: list[str] = field(default_factory=list)
    evidence_level: str = "unit"
    status: str = "unknown"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def is_ready_for(self, backend: str) -> bool:
        return self.backend == backend and self.status == "ready" and self.arcpy_available


@dataclass
class ToolDefinition:
    name: str
    description: str
    input_schema: dict[str, Any]
    output_schema: dict[str, Any] = field(default_factory=dict)
    supported_backends: list[str] = field(default_factory=list)
    version_constraints: dict[str, str] = field(default_factory=dict)
    required_extensions: list[str] = field(default_factory=list)
    preconditions: list[str] = field(default_factory=list)
    side_effect_class: str = "project_write"
    retryable: bool = False
    execution_mapping: str = ""
    error_mapping: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ToolRequest:
    tool: str
    arguments: dict[str, Any]
    request_id: str
    execution_mode: str = "preview"
    schema_version: str = CONTRACT_SCHEMA_VERSION

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ToolResult:
    request_id: str
    status: str
    success: bool
    outputs: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    error: dict[str, Any] | None = None
    diagnostics: dict[str, Any] = field(default_factory=dict)
    evidence_level: str = "unit"
    schema_version: str = CONTRACT_SCHEMA_VERSION

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def validate_tool_request(
    request: ToolRequest,
    definition: ToolDefinition,
    profile: CapabilityProfile,
) -> list[str]:
    """回傳所有可診斷問題；空清單代表契約層檢查通過。"""
    errors: list[str] = []
    if request.schema_version != CONTRACT_SCHEMA_VERSION:
        errors.append("unsupported schema_version")
    if request.tool != definition.name:
        errors.append("tool does not match definition")
    if profile.status != "ready":
        errors.append("ArcGIS capability profile is not ready")
    if definition.supported_backends and profile.backend not in definition.supported_backends:
        errors.append(f"backend is not supported: {profile.backend}")
    required = definition.input_schema.get("required", [])
    for field_name in required:
        if field_name not in request.arguments:
            errors.append(f"missing required argument: {field_name}")
    return errors


__all__ = [
    "CONTRACT_SCHEMA_VERSION",
    "CapabilityProfile",
    "ToolDefinition",
    "ToolRequest",
    "ToolResult",
    "validate_tool_request",
]
