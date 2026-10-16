"""spec: arcgis-automation-v1-spec.md Child Issue #5（extensions - geoprocessing）。

驗證 buffer / clip / intersection / north_arrow / scale_bar / legend 等新增 action。
承接 test_arcpy_legacy_adapter_extensions.py；多 data_frame 測試見
test_arcpy_legacy_adapter_multidf.py。
"""
from __future__ import annotations

from unittest import mock

import pytest

from arcgis_automation.adapters.arcpy_legacy_adapter import (
    ArcMapLegacyAdapter,
    LayerNotFoundError,
)


def _make_fake_arcpy(layer_names):
    layers = []
    for n in layer_names:
        layer = mock.Mock()
        layer.name = n
        layer.labelClasses = [mock.Mock()]
        layers.append(layer)

    df = mock.Mock()
    fake_mapping = mock.Mock()
    fake_mapping.MapDocument.return_value = mock.Mock()
    fake_mapping.ListDataFrames.return_value = [df]
    fake_mapping.ListLayers.return_value = layers

    fake_arcpy = mock.Mock()
    fake_arcpy.mapping = fake_mapping
    return fake_arcpy, fake_mapping, df, layers


def test_buffer_action_calls_analysis_buffer_and_adds_output_layer(tmp_path):
    """buffer action 應呼叫 arcpy.analysis.Buffer 並將結果加進 data_frame。"""
    fake_arcpy, fake_mapping, *_ = _make_fake_arcpy(["schools"])
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)
    fake_mapping.ListLayers.return_value = [mock.Mock(name="schools", dataSource=r"C:\data\schools.shp")]

    result = adapter.propose_change(
        str(tmp_path / "a.mxd"),
        {"action": "buffer", "input_layer": "schools", "output_path": str(tmp_path / "buffer.shp"), "distance": "500 Meters"},
        str(tmp_path / "p.png"),
    )

    fake_arcpy.analysis.Buffer.assert_called_once()
    call_args = fake_arcpy.analysis.Buffer.call_args
    assert call_args[0][1] == str(tmp_path / "buffer.shp")
    assert call_args[0][2] == "500 Meters"
    fake_mapping.Layer.assert_called_once_with(str(tmp_path / "buffer.shp"))
    fake_mapping.AddLayer.assert_called_once()
    assert result["success"] is True


def test_buffer_passes_optional_dissolve_arguments_without_duplicate_output_path(tmp_path):
    """帶 fields/dissolve 時不可把 out_feature_class 同時當位置和關鍵字參數傳入。"""
    fake_arcpy, fake_mapping, *_ = _make_fake_arcpy(["roads"])
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)
    fake_mapping.ListLayers.return_value = [mock.Mock(dataSource=r"C:\data\roads.shp")]

    adapter.propose_change(
        str(tmp_path / "a.mxd"),
        {
            "action": "buffer",
            "input_layer": "roads",
            "output_path": str(tmp_path / "buf.shp"),
            "distance": "10 Meters",
            "fields": "ZONE",
            "dissolve": "LIST",
        },
        str(tmp_path / "p.png"),
    )

    args, kwargs = fake_arcpy.analysis.Buffer.call_args
    assert args == (r"C:\data\roads.shp", str(tmp_path / "buf.shp"), "10 Meters")
    assert kwargs == {"dissolve_field": "ZONE", "dissolve_type": "LIST"}


def test_clip_action_calls_analysis_clip_and_adds_output_layer(tmp_path):
    """clip action 應呼叫 arcpy.analysis.Clip 並將結果加進 data_frame。"""
    fake_arcpy, fake_mapping, *_ = _make_fake_arcpy(["population", "boundary"])
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)
    pop_layer = mock.Mock(name="population", dataSource=r"C:\data\population.shp")
    bound_layer = mock.Mock(name="boundary", dataSource=r"C:\data\boundary.shp")
    fake_mapping.ListLayers.side_effect = lambda mxd, name, df=None: [pop_layer] if name == "population" else ([bound_layer] if name == "boundary" else [])

    result = adapter.propose_change(
        str(tmp_path / "a.mxd"),
        {"action": "clip", "input_features": "population", "clip_features": "boundary", "output_path": str(tmp_path / "clipped.shp")},
        str(tmp_path / "p.png"),
    )

    fake_arcpy.analysis.Clip.assert_called_once()
    clip_call = fake_arcpy.analysis.Clip.call_args
    assert clip_call[0][2] == str(tmp_path / "clipped.shp")
    fake_mapping.Layer.assert_called_once_with(str(tmp_path / "clipped.shp"))
    assert result["success"] is True


def test_intersection_action_calls_analysis_intersect_and_adds_output_layer(tmp_path):
    """intersection action 應呼叫 arcpy.analysis.Intersect 並將結果加進 data_frame。"""
    fake_arcpy, fake_mapping, *_ = _make_fake_arcpy(["flood_zone", "buildings"])
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)
    fz_layer = mock.Mock(name="flood_zone", dataSource=r"C:\data\flood_zone.shp")
    b_layer = mock.Mock(name="buildings", dataSource=r"C:\data\buildings.shp")
    fake_mapping.ListLayers.side_effect = lambda mxd, name, df=None: [fz_layer] if name == "flood_zone" else ([b_layer] if name == "buildings" else [])

    result = adapter.propose_change(
        str(tmp_path / "a.mxd"),
        {"action": "intersection", "input_features": "flood_zone", "join_features": "buildings", "output_path": str(tmp_path / "inter.shp")},
        str(tmp_path / "p.png"),
    )

    fake_arcpy.analysis.Intersect.assert_called_once()
    intersect_call = fake_arcpy.analysis.Intersect.call_args
    assert intersect_call[0][1] == str(tmp_path / "inter.shp")
    assert result["success"] is True


def test_buffer_missing_input_layer_raises_layer_not_found(tmp_path):
    """buffer 找不到 input_layer 時應拋出 LayerNotFoundError。"""
    fake_arcpy, fake_mapping, *_ = _make_fake_arcpy([])
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)

    with pytest.raises(LayerNotFoundError, match="schools"):
        adapter.propose_change(
            str(tmp_path / "a.mxd"),
            {"action": "buffer", "input_layer": "schools", "output_path": str(tmp_path / "buffer.shp")},
            str(tmp_path / "p.png"),
        )


def test_unknown_action_raises_unsupported_action_error(tmp_path):
    """不存在的 action 應拋出 UnsupportedActionError。"""
    from arcgis_automation.adapters.arcpy_legacy_adapter import UnsupportedActionError

    fake_arcpy, *_ = _make_fake_arcpy(["roads"])
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)

    with pytest.raises(UnsupportedActionError, match="unknown_stretch"):
        adapter.propose_change(
            str(tmp_path / "a.mxd"),
            {"action": "unknown_stretch", "layer": "roads"},
            str(tmp_path / "p.png"),
        )


# ── 版面元素 ────────────────────────────────────────────────────────────────
#
# 2026-09-03 在本機 ArcMap 10.3 實測後重寫。舊測試斷言的是
# arcpy.mapping.AddElement 與 ListLayouts，但那兩個函式在 ArcMap 的 arcpy
# 裡【不存在】——mock.Mock() 會自動生出被存取的屬性，所以舊測試全綠，真機必炸。
# 現在的語意是「修改 .mxd 版面裡已經存在的元素」，屬性名稱也改成 ArcMap 的
# elementPositionX / elementWidth（不是 Pro 的 positionX / width）。


def _layout_element(name):
    element = mock.Mock()
    element.name = name
    return element


def test_set_legend_repositions_existing_legend(tmp_path):
    fake_arcpy, fake_mapping, *_ = _make_fake_arcpy(["roads"])
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)
    legend = _layout_element("Legend")
    fake_mapping.ListLayoutElements.return_value = [legend]

    result = adapter.propose_change(
        str(tmp_path / "a.mxd"),
        {"action": "set_legend", "params": {"x": 0.1, "y": 0.5, "title": "圖例"}},
        str(tmp_path / "p.png"),
    )

    assert fake_mapping.ListLayoutElements.call_args[0][1] == "LEGEND_ELEMENT"
    assert legend.elementPositionX == 0.1
    assert legend.elementPositionY == 0.5
    assert legend.title == "圖例"
    assert result["success"] is True


def test_set_legend_never_calls_the_nonexistent_arcmap_apis(tmp_path):
    """ArcMap 的 arcpy 沒有 ListLayouts／AddElement，碰了就是真機 AttributeError。"""
    fake_arcpy, fake_mapping, *_ = _make_fake_arcpy(["roads"])
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)
    fake_mapping.ListLayoutElements.return_value = [_layout_element("Legend")]

    adapter.propose_change(
        str(tmp_path / "a.mxd"),
        {"action": "set_legend", "params": {"x": 0.1}},
        str(tmp_path / "p.png"),
    )

    fake_mapping.ListLayouts.assert_not_called()
    fake_mapping.AddElement.assert_not_called()


def test_set_legend_no_legend_returns_unsupported_options(tmp_path):
    fake_arcpy, fake_mapping, *_ = _make_fake_arcpy(["roads"])
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)
    fake_mapping.ListLayoutElements.return_value = []

    result = adapter.propose_change(
        str(tmp_path / "a.mxd"),
        {"action": "set_legend", "params": {"x": 0.1}},
        str(tmp_path / "p.png"),
    )

    assert result["success"] is False
    assert "legend_not_found_in_layout" in result["unsupported_options"]


@pytest.mark.parametrize(
    "action,element_name",
    [("set_north_arrow", "North Arrow 1"), ("set_scale_bar", "Scale Bar 1")],
)
def test_mapsurround_actions_match_by_keyword(tmp_path, action, element_name):
    """沒給 element_name 時靠名稱關鍵字挑出指北針／比例尺。"""
    fake_arcpy, fake_mapping, *_ = _make_fake_arcpy(["roads"])
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)
    target = _layout_element(element_name)
    fake_mapping.ListLayoutElements.return_value = [_layout_element("其他"), target]

    result = adapter.propose_change(
        str(tmp_path / "a.mxd"),
        {"action": action, "params": {"x": 2.5, "width": 1.5}},
        str(tmp_path / "p.png"),
    )

    assert fake_mapping.ListLayoutElements.call_args[0][1] == "MAPSURROUND_ELEMENT"
    assert target.elementPositionX == 2.5
    assert target.elementWidth == 1.5
    assert result["success"] is True


def test_mapsurround_action_honours_explicit_element_name(tmp_path):
    fake_arcpy, fake_mapping, *_ = _make_fake_arcpy(["roads"])
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)
    wanted = _layout_element("我的指北針")
    decoy = _layout_element("North Arrow 1")
    fake_mapping.ListLayoutElements.return_value = [decoy, wanted]

    adapter.propose_change(
        str(tmp_path / "a.mxd"),
        {"action": "set_north_arrow", "element_name": "我的指北針", "params": {"y": 9.0}},
        str(tmp_path / "p.png"),
    )

    assert wanted.elementPositionY == 9.0
    assert not hasattr(decoy, "_mock_children") or "elementPositionY" not in decoy.__dict__


def test_mapsurround_missing_element_reports_available_names(tmp_path):
    """找不到時要一併回報版面裡有哪些元素，使用者才知道 element_name 該填什麼。"""
    fake_arcpy, fake_mapping, *_ = _make_fake_arcpy(["roads"])
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)
    fake_mapping.ListLayoutElements.return_value = [_layout_element("Data Frame")]

    result = adapter.propose_change(
        str(tmp_path / "a.mxd"),
        {"action": "set_scale_bar", "params": {"x": 1.0}},
        str(tmp_path / "p.png"),
    )

    assert result["success"] is False
    assert "set_scale_bar_not_found_in_layout" in result["unsupported_options"]
    assert any("Data Frame" in opt for opt in result["unsupported_options"])


def test_unknown_layout_param_is_reported_not_silently_ignored(tmp_path):
    fake_arcpy, fake_mapping, *_ = _make_fake_arcpy(["roads"])
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)
    fake_mapping.ListLayoutElements.return_value = [_layout_element("Legend")]

    result = adapter.propose_change(
        str(tmp_path / "a.mxd"),
        {"action": "set_legend", "params": {"style": "Simple Arrow"}},
        str(tmp_path / "p.png"),
    )

    assert result["success"] is False
    assert "style" in result["unsupported_options"]
