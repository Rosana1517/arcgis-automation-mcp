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


# 2026-09-20 code review 抓到：內建範例工作流有一整批節點的 params 欄位名稱
# 跟真正的 adapter 契約（arcpy_legacy_adapter.py / arcpy_legacy_geoprocessing.py /
# arcpy_legacy_editing.py 裡直接 change_spec[...] 索引取值的欄位）對不上——
# clip 用了 input_layer/clip_layer 而不是 input_features/clip_features、
# add_feature 用了不存在的 geometry 而不是 points、set_symbology/set_label
# 少包了一層 params 巢狀結構等，執行到這些內建範本會直接 KeyError 或（legend/
# north_arrow/scale_bar 的情況）靜默什麼都不做卻回報成功。現有測試只驗證
# action 覆蓋率跟 DAG 合法性，從沒檢查過 params 的欄位名稱是否對得上——
# 這裡直接對照原始碼核實過的必要欄位表，鎖住每個內建節點的 params 契約。
_REQUIRED_PARAMS: dict[str, set[str]] = {
    "add_layer": {"layer", "data_path"},
    "add_xy_table": {"layer", "data_path", "x_field", "y_field", "spatial_reference"},
    "buffer": {"input_layer", "output_path"},
    "clip": {"input_features", "clip_features", "output_path"},
    "intersection": {"input_features", "join_features", "output_path"},
    "polygon_to_point": {"input_layer", "output_path"},
    "kml_export": {"layer", "output_path"},
    "create_feature_class": {"output_path"},
    "start_editing": {"layer"},
    "add_feature": {"layer", "points"},
    "add_field": {"layer", "fields"},
    "calculate_field": {"layer", "field", "expression"},
    "export_to_excel": {"layer", "output_path"},
    "set_symbology": {"layer", "params"},
    "set_label": {"layer", "params"},
    "definition_query": {"layer"},
    "calibrate_raster": {"layer", "spatial_reference"},
    "export_layout": {"output_path"},
}


def test_builtin_workflow_nodes_have_required_params():
    """每個內建節點的 params 都要包含該 action 真正必要的欄位（見上方對照
    表，逐一核對過 adapter 原始碼裡直接索引 change_spec[...] 的欄位），
    缺一個代表這個內建範本一執行就會 KeyError。"""
    workflows = get_builtin_workflows()
    problems = []
    for wf in workflows:
        for node in wf.nodes:
            required = _REQUIRED_PARAMS.get(node.type)
            if required is None:
                continue
            missing = required - node.params.keys()
            if missing:
                problems.append(f"{wf.id}::{node.id}({node.type}) 缺少欄位：{sorted(missing)}")
    assert not problems, "\n".join(problems)
