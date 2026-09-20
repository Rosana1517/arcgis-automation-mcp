# -*- coding: utf-8 -*-
"""手冊所有步驟的完整工作流驗證測試。

每條手冊步驟對應的 action 都至少出現在一個預設工作流中，
並通過 DAG 驗證（無環路）。
"""
from __future__ import annotations


from arcgis_automation.workflow.models import get_all_supported_actions, get_node_type_info
from arcgis_automation.workflow.executor import validate_workflow_dag
from arcgis_automation.workflow.presets import get_builtin_workflows


def test_all_handbook_actions_have_builtin_workflow():
    """手冊中的所有 action 都應該至少出現在一個預設工作流中。"""
    expected = set(get_all_supported_actions())
    workflows = get_builtin_workflows()
    covered: set[str] = set()
    for wf in workflows:
        for node in wf.nodes:
            covered.add(node.type)
    missing = expected - covered
    assert not missing, f"以下 action 沒有出現在任何預設工作流中：{sorted(missing)}"


def test_all_builtin_workflows_are_valid_dags():
    """每條預設工作流都是合法的 DAG（無環路）。"""
    workflows = get_builtin_workflows()
    for wf in workflows:
        cycles = validate_workflow_dag(wf)
        assert not cycles, f"工作流 '{wf.name}' 有環路：{cycles}"


def test_builtin_workflows_have_output_nodes():
    """每條工作流的終點節點應該是輸出型或版面設定型節點。"""
    # 輸出型：有檔案產出的節點
    output_types = {"export_layout", "export_to_excel", "kml_export"}
    # 版面設定型：不產出檔案，但作為平行分支終點也是合理的（例：圖例/指北針/比例尺）
    layout_display_types = {"set_legend", "set_north_arrow", "set_scale_bar",
                            "set_symbology", "set_label"}
    valid_terminal_types = output_types | layout_display_types

    workflows = get_builtin_workflows()
    for wf in workflows:
        # 終點節點 = 沒有出邊的節點（即不是任何 edge 的 source）
        has_output_edges = {e.source for e in wf.edges}
        terminal_nodes = [n for n in wf.nodes if n.id not in has_output_edges]
        for tn in terminal_nodes:
            assert tn.type in valid_terminal_types, \
                f"工作流 '{wf.name}' 的終點節點 {tn.id} 是 {tn.type}，預期是輸出型或版面設定型節點"


def test_builtin_workflow_ids_unique():
    """每條預設工作流有唯一的 ID。"""
    workflows = get_builtin_workflows()
    ids = [w.id for w in workflows]
    assert len(ids) == len(set(ids)), f"重複的工作流 ID：{ids}"


def test_builtin_workflow_node_labels_nonempty():
    """每條預設工作流的所有節點都有非空標籤。"""
    workflows = get_builtin_workflows()
    for wf in workflows:
        for node in wf.nodes:
            assert node.label != "", f"工作流 '{wf.name}' 中節點 {node.id} 標籤為空"


def test_all_node_types_have_chinese_labels():
    """每個支援的節點類型都有中文標籤。"""
    for action in get_all_supported_actions():
        info = get_node_type_info(action)
        assert info is not None
        assert info["label"] != "", f"{action} 沒有中文標籤"


def test_workflow_ids_are_ascii():
    """工作流 ID 使用 ASCII（方便做檔案名稱）。"""
    workflows = get_builtin_workflows()
    for wf in workflows:
        assert wf.id.isascii(), f"工作流 ID '{wf.id}' 不是 ASCII"
