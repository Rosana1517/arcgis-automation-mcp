# -*- coding: utf-8 -*-
"""工作流表單行為的回歸測試。"""
from __future__ import annotations

from types import SimpleNamespace

import gui_workflow_form


class _FakeVar:
    def __init__(self, value: str = "") -> None:
        self._value = value
        self._traces = []

    def get(self) -> str:
        return self._value

    def set(self, value: str) -> None:
        self._value = value
        for callback in self._traces:
            callback("", "", "write")

    def trace_add(self, _mode: str, callback):
        self._traces.append(callback)
        return str(len(self._traces))


class _FakeWidget:
    def __init__(self, *_args, **kwargs) -> None:
        self.command = kwargs.get("command")
        self.destroyed = False

    def configure(self, **_kwargs) -> None:
        return None

    def pack(self, **_kwargs) -> None:
        return None

    def pack_forget(self) -> None:
        return None

    def destroy(self) -> None:
        self.destroyed = True


class _FakeEntry(_FakeWidget):
    pass


class _FakeRadioButton(_FakeWidget):
    pass


class _FakeButton(_FakeWidget):
    last = None

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        type(self).last = self


class _FakeTk:
    Frame = _FakeWidget
    Label = _FakeWidget
    OptionMenu = _FakeWidget
    Button = _FakeButton
    Entry = _FakeEntry
    Radiobutton = _FakeRadioButton

    @staticmethod
    def StringVar(*, value: str = "") -> _FakeVar:
        return _FakeVar(value)


def test_edge_remove_button_destroys_and_pops_matching_row(monkeypatch):
    """按下連接列的刪除按鈕時，必須刪除同一筆資料並銷毀其 frame。"""
    monkeypatch.setattr(gui_workflow_form, "tk", _FakeTk)
    form = SimpleNamespace(
        _edges_frame=_FakeWidget(),
        _cw_nodes=[
            {"id_var": _FakeVar("source")},
            {"id_var": _FakeVar("target")},
        ],
        _cw_edges=[],
    )

    gui_workflow_form.add_edge_row(form)

    assert len(form._cw_edges) == 1
    row = form._cw_edges[0]
    delete_button = _FakeButton.last
    assert delete_button is not None
    assert set(row) == {"frame", "src_var", "tgt_var"}

    # 直接模擬使用者點擊列上的刪除按鈕。
    delete_button.command()

    assert form._cw_edges == []
    assert row["frame"].destroyed is True


def test_edge_remove_button_deletes_the_clicked_row_when_multiple_rows_exist(monkeypatch):
    """多筆連接時，刪除第一列不能誤刪最後一列。"""
    monkeypatch.setattr(gui_workflow_form, "tk", _FakeTk)
    form = SimpleNamespace(
        _edges_frame=_FakeWidget(),
        _cw_nodes=[
            {"id_var": _FakeVar("source")},
            {"id_var": _FakeVar("target")},
        ],
        _cw_edges=[],
    )

    gui_workflow_form.add_edge_row(form)
    first_button = _FakeButton.last
    first_row = form._cw_edges[0]
    gui_workflow_form.add_edge_row(form)
    second_row = form._cw_edges[1]

    first_button.command()

    assert form._cw_edges == [second_row]
    assert first_row["frame"].destroyed is True
    assert second_row["frame"].destroyed is False


def test_node_remove_button_deletes_the_clicked_row_when_multiple_rows_exist(monkeypatch):
    """多筆節點時，刪除第一列不能誤刪最後一列。"""
    monkeypatch.setattr(gui_workflow_form, "tk", _FakeTk)
    monkeypatch.setattr(
        gui_workflow_form,
        "tkst",
        SimpleNamespace(ScrolledText=_FakeWidget),
    )
    form = SimpleNamespace(_nodes_frame=_FakeWidget(), _cw_nodes=[])

    gui_workflow_form.add_node_row(form)
    first_button = _FakeButton.last
    first_row = form._cw_nodes[0]
    gui_workflow_form.add_node_row(form)
    second_row = form._cw_nodes[1]

    first_button.command()

    assert form._cw_nodes == [second_row]
    assert first_row["frame"].destroyed is True
    assert second_row["frame"].destroyed is False


def test_node_type_change_rebuilds_dynamic_param_fields(monkeypatch):
    """外部節點類型變更時，DynamicParamForm 必須重建對應欄位。"""
    monkeypatch.setattr(gui_workflow_form, "tk", _FakeTk)
    monkeypatch.setattr(
        gui_workflow_form,
        "tkst",
        SimpleNamespace(ScrolledText=_FakeWidget),
    )
    form = SimpleNamespace(
        _nodes_frame=_FakeWidget(),
        _cw_nodes=[],
    )

    gui_workflow_form.add_node_row(form)

    row = form._cw_nodes[0]
    params_form = row["params_form"]
    row["type_var"].set("add_layer")
    assert set(params_form._field_vars) == {"layer", "data_path"}

    row["type_var"].set("buffer")
    assert set(params_form._field_vars) == {
        "input_layer",
        "distance",
        "output_path",
    }


def test_new_node_defaults_to_first_type_and_builds_its_fields(monkeypatch):
    """新增節點後要立即有預設類型與對應參數欄位。"""
    monkeypatch.setattr(gui_workflow_form, "tk", _FakeTk)
    monkeypatch.setattr(
        gui_workflow_form,
        "tkst",
        SimpleNamespace(ScrolledText=_FakeWidget),
    )
    form = SimpleNamespace(_nodes_frame=_FakeWidget(), _cw_nodes=[])

    gui_workflow_form.add_node_row(form)

    row = form._cw_nodes[0]
    assert row["type_var"].get() == "add_layer"
    assert set(row["params_form"]._field_vars) == {"layer", "data_path"}
