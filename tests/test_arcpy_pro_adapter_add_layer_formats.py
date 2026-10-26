"""spec: arcgis-automation-v1-spec.md Child Issue #4，2026-08-29 放寬 add_layer 格式。

從 test_arcpy_pro_adapter.py 拆出來——原檔案加上這三個測試後超過 300 行上限
（見 ARCH.md 第 11 節檔案上限規則），這三個測試專門測 add_layer 接受哪些檔案
格式，切出獨立檔案不影響原檔案其他測試的可讀性。

本機沒有 ArcGIS Pro 授權，這裡只能用假的 arcpy module 驗證 dispatch/流程邏輯。
"""
from __future__ import annotations

import os
from pathlib import Path
from unittest import mock

import pytest

from arcgis_automation.adapters.arcpy_pro_adapter import ArcPyProAdapter, _gdb_dir_name


def _make_fake_arcpy(layer_names: list[str], layout_names: list[str]):
    layers = [mock.Mock(name=n) for n in layer_names]
    for layer, n in zip(layers, layer_names):
        layer.name = n  # mock.Mock(name=...) 不會真的設定 .name，要手動指定
        layer.labelClasses = [mock.Mock()]

    layouts = [mock.Mock(name=n) for n in layout_names]
    for layout, n in zip(layouts, layout_names):
        layout.name = n

    active_map = mock.Mock()
    active_map.listLayers.return_value = layers

    project = mock.Mock()
    project.listMaps.return_value = [active_map]
    project.listLayouts.return_value = layouts

    fake_arcpy = mock.Mock()
    fake_arcpy.mp.ArcGISProject.return_value = project
    return fake_arcpy, project, active_map, layers, layouts


def test_add_layer_accepts_raw_shapefile(tmp_path):
    """2026-08-29：跟 arcpy_legacy_adapter.py 同步放寬——原本的 .lyr-only 限制是
    誤把「Legacy 那台開發機授權壞死」當成「原始資料集本身有問題」，Pro 這裡
    `addDataFromPath` 原生就支援任意受支援格式，理論上不需要額外限制（仍未在
    Pro 機器上真機驗證，見模組開頭已知限制）。"""
    fake_arcpy, project, active_map, *_ = _make_fake_arcpy(["roads"], ["Layout1"])
    adapter = ArcPyProAdapter(arcpy_module=fake_arcpy)
    raw_shp = tmp_path / "roads.shp"
    raw_shp.write_bytes(b"fake shapefile")

    adapter.propose_change(
        str(tmp_path / "a.aprx"),
        {"action": "add_layer", "data_path": str(raw_shp)},
        str(tmp_path / "p.png"),
    )

    active_map.addDataFromPath.assert_called_once_with(str(raw_shp))


def test_add_layer_converts_kml_to_layer_first(tmp_path):
    fake_arcpy, project, active_map, *_ = _make_fake_arcpy(["roads"], ["Layout1"])
    adapter = ArcPyProAdapter(arcpy_module=fake_arcpy)
    kml_path = tmp_path / "sample.kml"
    kml_path.write_bytes(b"<kml></kml>")

    out_dir = tmp_path / "_kml_converted"
    converted_lyr = out_dir / "sample.lyrx"

    def fake_kml_to_layer(in_kml, out_folder, name):
        os.makedirs(out_folder, exist_ok=True)
        (Path(out_folder) / (name + ".lyrx")).write_bytes(b"fake converted lrx")

    fake_arcpy.conversion.KMLToLayer.side_effect = fake_kml_to_layer

    adapter.propose_change(
        str(tmp_path / "a.aprx"),
        {"action": "add_layer", "data_path": str(kml_path)},
        str(tmp_path / "p.png"),
    )

    fake_arcpy.conversion.KMLToLayer.assert_called_once_with(str(kml_path), str(out_dir), "sample")
    active_map.addDataFromPath.assert_called_once_with(str(converted_lyr))


def test_add_layer_with_unsupported_extension_rejected(tmp_path):
    fake_arcpy, project, active_map, *_ = _make_fake_arcpy(["roads"], ["Layout1"])
    adapter = ArcPyProAdapter(arcpy_module=fake_arcpy)
    unsupported = tmp_path / "coords.csv"
    unsupported.write_bytes(b"x,y\n1,2\n")

    with pytest.raises(ValueError):
        adapter.propose_change(
            str(tmp_path / "a.aprx"),
            {"action": "add_layer", "data_path": str(unsupported)},
            str(tmp_path / "p.png"),
        )

    active_map.addDataFromPath.assert_not_called()


def test_add_layer_accepts_gdb_mdb_but_rejects_accdb(tmp_path):
    """.gdb/.mdb 原樣傳給 addDataFromPath；.accdb 明確拒絕。

    2026-10-20 與 legacy 端同步：ArcMap 10.4.1 真機實證 CreatePersonalGDB 傳
    .accdb 會靜默產出 .mdb，ArcGIS 全系列都沒有 .accdb 這個格式，不得再列進
    支援清單。Pro 端本機無安裝，此處只保證契約一致，未做真機驗證。
    """
    for ext in (".gdb", ".mdb"):
        fake_arcpy, project, active_map, *_ = _make_fake_arcpy(["roads"], ["Layout1"])
        adapter = ArcPyProAdapter(arcpy_module=fake_arcpy)
        gdb_path = tmp_path / f"roads{ext}"
        gdb_path.mkdir()

        adapter.propose_change(
            str(tmp_path / "a.aprx"),
            {"action": "add_layer", "data_path": str(gdb_path)},
            str(tmp_path / "p.png"),
        )

        active_map.addDataFromPath.assert_called_once_with(str(gdb_path))
        active_map.reset_mock()

    fake_arcpy, project, active_map, *_ = _make_fake_arcpy(["roads"], ["Layout1"])
    adapter = ArcPyProAdapter(arcpy_module=fake_arcpy)
    accdb_path = tmp_path / "roads.accdb"
    accdb_path.mkdir()
    with pytest.raises(ValueError, match=r"\.accdb"):
        adapter.propose_change(
            str(tmp_path / "a.aprx"),
            {"action": "add_layer", "data_path": str(accdb_path)},
            str(tmp_path / "p.png"),
        )
    active_map.addDataFromPath.assert_not_called()


def test_gdb_dir_name_matches_root_and_fc_paths():
    """_gdb_dir_name 要同時辨識「資料庫根目錄」和「庫內 feature class」兩種格式。」"""
    cases = [
        (r"C:\data\foo.gdb",        ".gdb"),
        (r"C:\data\foo.gdb\roads",  ".gdb"),
        (r"C:\data\foo.gdb\nested\roads",  ".gdb"),
        (r"C:\data\foo.mdb",        ".mdb"),
        (r"C:\data\foo.mdb\buildings", ".mdb"),
        (r"C:\data\foo.accdb",      ".accdb"),
        (r"C:\data\foo.accdb\towns",   ".accdb"),
        # 斜線方向混用也要正確
        ("C:/data/foo.gdb/roads",   ".gdb"),
        # 非 GDB 路徑一律回傳空字串
        (r"C:\data\foo.shp",        ""),
        (r"C:\data\foo.lyr",        ""),
        (r"C:\data\foo.txt",        ""),
    ]
    for path, expected in cases:
        assert _gdb_dir_name(path) == expected, f"失敗於 {path!r}：期待 {expected!r}"


def test_add_layer_accepts_gdb_fc_path(tmp_path):
    """2026-08-29：folder-style FC 路徑（C:\\data\\foo.gdb\\roads）也要直接原樣傳給 addDataFromPath——跟 Legacy Adapter 同步。"""
    fake_arcpy, project, active_map, *_ = _make_fake_arcpy(["roads"], ["Layout1"])
    adapter = ArcPyProAdapter(arcpy_module=fake_arcpy)

    fc_path = str(tmp_path / "roads.gdb" / "roads")
    (tmp_path / "roads.gdb" / "roads").mkdir(parents=True)

    adapter.propose_change(
        str(tmp_path / "a.aprx"),
        {"action": "add_layer", "data_path": fc_path},
        str(tmp_path / "p.png"),
    )

    active_map.addDataFromPath.assert_called_once_with(fc_path)


def test_calibrate_raster_calls_define_projection_management(tmp_path):
    """calibrate_raster 使用 DefineProjection 為有 world file 的底圖補上投影定義。"""
    fake_arcpy, project, active_map, layers, _ = _make_fake_arcpy(["aerial_photo.jpg"], ["Layout1"])
    layers[0].dataSource = r"C:\data\aerial_photo.jpg"
    adapter = ArcPyProAdapter(arcpy_module=fake_arcpy)

    result = adapter.propose_change(
        str(tmp_path / "a.aprx"),
        {"action": "calibrate_raster", "layer": "aerial_photo.jpg", "spatial_reference": 3826},
        str(tmp_path / "p.png"),
    )

    fake_arcpy.management.DefineProjection.assert_called_once_with(
        r"C:\data\aerial_photo.jpg", 3826
    )
    assert result["success"] is True
    assert result["unsupported_options"] == []
    assert "3826" in result["diff_summary"]


def test_calibrate_raster_missing_spatial_reference_raises(tmp_path):
    """calibrate_raster 未指定 spatial_reference 時應拋出 RasterCalibrateError。"""
    from arcgis_automation.adapters.arcpy_pro_adapter import RasterCalibrateError

    fake_arcpy, project, active_map, layers, _ = _make_fake_arcpy(["aerial_photo.jpg"], ["Layout1"])
    adapter = ArcPyProAdapter(arcpy_module=fake_arcpy)

    with pytest.raises(RasterCalibrateError, match="spatial_reference"):
        adapter.propose_change(
            str(tmp_path / "a.aprx"),
            {"action": "calibrate_raster", "layer": "aerial_photo.jpg"},
            str(tmp_path / "p.png"),
        )

    fake_arcpy.management.DefineProjection.assert_not_called()


def test_set_symbology_with_unsupported_param_raises(tmp_path):
    """2026-08-30 code review 抓到：原本接受任意 key 透過 setattr 靜默設定，
    未知參數不會報錯但也不會生效；現在跟 Legacy Adapter 一樣做白名單校验，
    不支援的參數要明確回報錯誤。"""
    fake_arcpy, *_ = _make_fake_arcpy(["roads"], ["Layout1"])
    adapter = ArcPyProAdapter(arcpy_module=fake_arcpy)

    with pytest.raises(ValueError, match="不支援的參數"):
        adapter.propose_change(
            str(tmp_path / "a.aprx"),
            {"action": "set_symbology", "layer": "roads", "params": {"unknown_param": "value"}},
            str(tmp_path / "p.png"),
        )


def test_set_label_with_empty_label_classes_raises(tmp_path):
    """2026-08-30 code review 抓到：原本 layer.labelClasses[0] 在 labelClasses
    為空 list 時會丟 IndexError；現在應該明確回報錯誤而不是崩潰。"""
    fake_arcpy, *_ = _make_fake_arcpy(["roads"], ["Layout1"])
    adapter = ArcPyProAdapter(arcpy_module=fake_arcpy)
    active_map = fake_arcpy.mp.ArcGISProject.return_value.listMaps.return_value[0]
    active_map.listLayers.return_value[0].labelClasses = []

    with pytest.raises(ValueError, match="labelClasses"):
        adapter.propose_change(
            str(tmp_path / "a.aprx"),
            {"action": "set_label", "layer": "roads", "params": {"expression": "[NAME]"}},
            str(tmp_path / "p.png"),
        )


def test_ensure_project_path_creates_missing_aprx(tmp_path, monkeypatch):
    """專案檔不存在時 read_state / propose_change / confirm_commit 前自動建空白 .aprx。"""
    fake_arcpy, *_ = _make_fake_arcpy(["roads"], ["Layout1"])
    orig_exists = os.path.exists
    monkeypatch.setattr("os.path.exists", lambda p: not p.endswith(".aprx"))
    try:
        adapter = ArcPyProAdapter(arcpy_module=fake_arcpy)
        new_aprx = str(tmp_path / "new.aprx")
        adapter.read_state(new_aprx)
        calls = [c[0][0] for c in fake_arcpy.mp.ArcGISProject.call_args_list]
        assert "NEW" in calls
        fake_arcpy.mp.ArcGISProject.return_value.saveACopy.assert_called_once()
    finally:
        monkeypatch.setattr("os.path.exists", orig_exists)
