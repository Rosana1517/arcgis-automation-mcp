"""spec: arcgis-automation-v1-spec.md Child Issue #5（multi-dataframe tests）。

驗證多 data_frame 支援（指定 df / 未指定時用第一個 / 找不到時拋錯）。
承接 test_arcpy_legacy_adapter_geoprocessing.py。
"""
from __future__ import annotations

from unittest import mock

import pytest

from arcgis_automation.adapters.arcpy_legacy_adapter import (
    ArcMapLegacyAdapter,
    LayerNotFoundError,
)


def _make_fake_arcpy_multi_df(layer_names, df_names):
    """建立含多個 data frame 的假 arcpy，每個 df 對應一組圖層。"""
    all_layers = []
    dfs = []
    for name in df_names:
        layers = []
        for n in layer_names:
            layer = mock.Mock()
            layer.name = "%s:%s" % (name, n)
            layer.labelClasses = [mock.Mock()]
            layer.dataSource = "ds_" + name + "_" + n
            layers.append(layer)
        all_layers.extend(layers)
        df = mock.Mock()
        df.name = name
        df.spatialReference = mock.Mock()
        df.spatialReference.latestWkid = None
        dfs.append(df)
        df._layers = layers

    fake_mapping = mock.Mock()
    fake_mapping.MapDocument.return_value = mock.Mock()
    fake_mapping.ListDataFrames.return_value = dfs

    def list_layers_side_effect(mxd, layer_name="", dataframe=None):
        if dataframe is None or layer_name == "":
            return all_layers
        matched = [candidate for candidate in dfs if candidate is dataframe]
        if not matched:
            return []
        df = matched[0]
        if layer_name:
            return [layer for layer in df._layers if layer.name == layer_name]
        return df._layers

    fake_mapping.ListLayers.side_effect = list_layers_side_effect
    fake_arcpy = mock.Mock()
    fake_arcpy.mapping = fake_mapping
    return fake_arcpy, fake_mapping, dfs, all_layers


def test_read_state_returns_all_dataframes(tmp_path):
    """read_state 應回傳所有 data frame 清單（含名稱與投影），不再只取第一個。"""
    fake_arcpy, fake_mapping, *_ = _make_fake_arcpy_multi_df(["roads"], ["DataFrame1", "DataFrame2"])
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)
    result = adapter.read_state(str(tmp_path / "a.mxd"))

    assert len(result["data_frames"]) == 2
    names = [df["name"] for df in result["data_frames"]]
    assert "DataFrame1" in names
    assert "DataFrame2" in names


def test_multiple_dataframes_select_correct_df_in_propose_change(tmp_path):
    """指定 data_frame 欄位時，buffer/clip 等 action 應對應到正確的 data frame。"""
    fake_arcpy, fake_mapping, dfs, _ = _make_fake_arcpy_multi_df(["roads"], ["Top", "Bottom"])
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)

    result = adapter.propose_change(
        str(tmp_path / "a.mxd"),
        {"action": "buffer", "data_frame": "Bottom", "input_layer": "Bottom:roads", "output_path": str(tmp_path / "buf.shp")},
        str(tmp_path / "p.png"),
    )

    last_call = fake_mapping.ListLayers.call_args_list[-1]
    df_arg = last_call[0][0] if len(last_call[0]) > 0 else last_call.kwargs.get("dataframe")
    assert df_arg is not None
    assert df_arg.name == "Bottom"
    assert result["success"] is True


def test_multiple_dataframes_missing_df_raises(tmp_path):
    """指定不存在的 data_frame 時應拋出 LayerNotFoundError。"""
    fake_arcpy, *_ = _make_fake_arcpy_multi_df(["roads"], ["Top", "Bottom"])
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)

    with pytest.raises(LayerNotFoundError, match="NonExistent"):
        adapter.propose_change(
            str(tmp_path / "a.mxd"),
            {"action": "add_layer", "data_frame": "NonExistent", "data_path": str(tmp_path / "roads.shp")},
            str(tmp_path / "p.png"),
        )


def test_add_layer_without_data_frame_uses_first_df(tmp_path, monkeypatch):
    """未指定 data_frame 時 add_layer 應加到第一個 data frame。"""
    fake_arcpy, fake_mapping, dfs, _ = _make_fake_arcpy_multi_df(["roads"], ["Top", "Bottom"])
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)
    def _exists(path):
        return path in (str(tmp_path / "roads.shp"), str(tmp_path / "a.mxd"), "C:\\")
    monkeypatch.setattr("arcgis_automation.adapters.arcpy_legacy_adapter.os.path.exists", _exists)
    monkeypatch.setattr("arcgis_automation.adapters.arcpy_legacy_data_sources.os.path.exists", _exists)
    monkeypatch.setattr("arcgis_automation.adapters.arcpy_adapter_utils.os.path.exists", _exists)

    adapter.propose_change(
        str(tmp_path / "a.mxd"),
        {"action": "add_layer", "data_path": str(tmp_path / "roads.shp")},
        str(tmp_path / "p.png"),
    )

    fake_mapping.AddLayer.assert_called_once()
    df_arg = fake_mapping.AddLayer.call_args[0][0] if fake_mapping.AddLayer.call_args[0] else fake_mapping.AddLayer.call_args.kwargs.get("dataframe")
    assert df_arg is not None
    assert df_arg.name == "Top"
