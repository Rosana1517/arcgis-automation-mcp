# -*- coding: utf-8 -*-
"""工作流節點資料模型。

每種節點對應一個 GIS 操作（action），節點可單獨執行也可串成工作流。
格式與 n8n 的節點觀念一致：id / type / params / position。
節點分類與型別資訊在 node_types.py 中定義。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from arcgis_automation.workflow.node_types import (
    NODE_CATEGORIES,
    NODE_TYPE_INFO,
    get_all_supported_actions,
    get_node_type_info,
)


@dataclass
class NodePosition:
    x: float = 0.0
    y: float = 0.0


@dataclass
class WorkflowNode:
    """單一工作流節點。"""
    id: str
    type: str
    label: str = ""
    params: dict[str, Any] = field(default_factory=dict)
    position: NodePosition = field(default_factory=NodePosition)
    enabled: bool = True
    description: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "type": self.type,
            "label": self.label,
            "params": self.params,
            "position": {"x": self.position.x, "y": self.position.y},
            "enabled": self.enabled,
            "description": self.description,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "WorkflowNode":
        pos_data = data.get("position", {})
        return cls(
            id=data["id"],
            type=data["type"],
            label=data.get("label", ""),
            params=data.get("params", {}),
            position=NodePosition(
                x=float(pos_data.get("x", 0)),
                y=float(pos_data.get("y", 0)),
            ),
            enabled=data.get("enabled", True),
            description=data.get("description", ""),
        )


@dataclass
class WorkflowEdge:
    """節點之間的連接線（n8n 風格）。"""
    id: str
    source: str
    target: str
    label: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "source": self.source, "target": self.target, "label": self.label}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "WorkflowEdge":
        return cls(
            id=data["id"],
            source=data["source"],
            target=data["target"],
            label=data.get("label", ""),
        )


@dataclass
class Workflow:
    """完整工作流定義。"""
    id: str
    name: str
    description: str = ""
    nodes: list[WorkflowNode] = field(default_factory=list)
    edges: list[WorkflowEdge] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    version: int = 1
    created_at: str = ""
    updated_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "nodes": [n.to_dict() for n in self.nodes],
            "edges": [e.to_dict() for e in self.edges],
            "metadata": self.metadata,
            "version": self.version,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Workflow":
        return cls(
            id=data["id"],
            name=data["name"],
            description=data.get("description", ""),
            nodes=[WorkflowNode.from_dict(n) for n in data.get("nodes", [])],
            edges=[WorkflowEdge.from_dict(e) for e in data.get("edges", [])],
            metadata=data.get("metadata", {}),
            version=data.get("version", 1),
            created_at=data.get("created_at", ""),
            updated_at=data.get("updated_at", ""),
        )

    def get_node_by_id(self, node_id: str) -> WorkflowNode | None:
        for node in self.nodes:
            if node.id == node_id:
                return node
        return None

    def get_output_node_ids(self, node_id: str) -> list[str]:
        """回傳從指定節點出發可達的節點（直接出邊）。"""
        return [e.target for e in self.edges if e.source == node_id]

    def get_input_node_ids(self, node_id: str) -> list[str]:
        """回傳指向指定節點的節點（直接入邊）。"""
        return [e.source for e in self.edges if e.target == node_id]


__all__ = [
    "NodePosition",
    "WorkflowNode",
    "WorkflowEdge",
    "Workflow",
    "NODE_CATEGORIES",
    "NODE_TYPE_INFO",
    "get_node_type_info",
    "get_all_supported_actions",
]
