# -*- coding: utf-8 -*-
"""工作流編輯器 edge 選取與刪除的最小回歸測試。"""
from __future__ import annotations

from pathlib import Path


EDITOR_PATH = Path(__file__).resolve().parent.parent / "workflow_editor.html"


def test_edge_path_has_id_click_handler_and_defined_edge_id():
    source = EDITOR_PATH.read_text(encoding="utf-8")

    assert 'function buildEdgePath(x1, y1, x2, y2, color, dashed, edgeId = "")' in source
    assert 'onclick="selectEdge(\'${edgeId}\', event)"' in source
    assert 'buildEdgePath(sx, sy, tx, ty, selected ? "#fff" : "#0f3460", false, edge.id)' in source


def test_selecting_an_edge_clears_node_selection_and_delete_clears_edge_selection():
    source = EDITOR_PATH.read_text(encoding="utf-8")

    assert "selectedEdgeId = edgeId;" in source
    assert "selectedNodeId = null;" in source
    assert "if (selectedEdgeId === edgeId) selectedEdgeId = null;" in source
