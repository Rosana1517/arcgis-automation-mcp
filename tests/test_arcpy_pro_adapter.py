"""spec: arcgis-automation-v1-spec.md Child Issue #4.

本機沒有 ArcGIS Pro 授權，這裡只能用假的 arcpy module 驗證 dispatch/流程邏輯（Unit 測試）。
真正對著 arcpy.mp 的 Integration 測試需要授權機器（見 spec Testing Plan）。
"""
from __future__ import annotations

from pathlib import Path
from unittest import mock

import pytest

from arcgis_automation.adapters.arcpy_pro_adapter import (
    ArcPyProAdapter,
    LayerNotFoundError,
    LayoutNotFoundError,
    UnsupportedActionError,
)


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


def test_read_state_returns_layer_and_layout_names(tmp_path):
    fake_arcpy, *_ = _make_fake_arcpy(["roads", "parcels"], ["Layout1"])
    map_sr = mock.Mock()
    map_sr.latestWkid = 3826
    active_map = fake_arcpy.mp.ArcGISProject.return_value.listMaps.return_value[0]
    active_map.spatialReference = map_sr
    for layer in fake_arcpy.mp.ArcGISProject.return_value.listMaps.return_value[0].listLayers.return_value:
        layer.spatialReference = None
    adapter = ArcPyProAdapter(arcpy_module=fake_arcpy)

    state = adapter.read_state(str(tmp_path / "a.aprx"))

    assert state["layers"] == ["roads", "parcels"]
    assert state["layouts"] == ["Layout1"]
    assert state["spatial_reference"] == 3826
    assert state["layer_spatial_references"][0]["name"] == "roads"
    assert state["layer_spatial_references"][0]["spatial_reference"] is None


def test_propose_change_never_saves_the_project(tmp_path, monkeypatch):
    fake_arcpy, project, *_ = _make_fake_arcpy(["roads"], ["Layout1"])
    adapter = ArcPyProAdapter(arcpy_module=fake_arcpy)
    # 專案檔「存在」：_ensure_project_path 不會再建空白 .aprx，saveACopy 不被呼叫
    monkeypatch.setattr("os.path.exists", lambda _: True)

    adapter.propose_change(
        str(tmp_path / "a.aprx"),
        {"action": "export_layout", "layout": "Layout1", "output_path": "C:\\out\\x.pdf"},
        str(tmp_path / "preview_x.png"),
    )

    project.save.assert_not_called()
    project.saveACopy.assert_not_called()
    project.listLayouts.return_value[0].exportToPNG.assert_called_once_with(
        str(tmp_path / "preview_x.png")
    )


def test_confirm_commit_writes_via_temp_file_then_atomic_replace(tmp_path):
    fake_arcpy, project, *_ = _make_fake_arcpy(["roads"], ["Layout1"])
    adapter = ArcPyProAdapter(arcpy_module=fake_arcpy)
    target = tmp_path / "a.aprx"
    target.write_bytes(b"old content")

    def fake_save_a_copy(path: str) -> None:
        Path(path).write_bytes(b"new content")

    project.saveACopy.side_effect = fake_save_a_copy

    result = adapter.confirm_commit(
        str(target), {"action": "export_layout", "layout": "Layout1", "output_path": "C:\\out\\x.pdf"}
    )

    assert result["success"] is True
    assert target.read_bytes() == b"new content"


def test_unsupported_action_raises(tmp_path):
    fake_arcpy, *_ = _make_fake_arcpy(["roads"], ["Layout1"])
    adapter = ArcPyProAdapter(arcpy_module=fake_arcpy)

    with pytest.raises(UnsupportedActionError):
        adapter.propose_change(
            str(tmp_path / "a.aprx"), {"action": "delete_everything"}, "C:\\tmp\\p.png"
        )


def test_add_layer_calls_add_data_from_path(tmp_path):
    fake_arcpy, project, active_map, *_ = _make_fake_arcpy(["roads"], ["Layout1"])
    adapter = ArcPyProAdapter(arcpy_module=fake_arcpy)
    data_path = tmp_path / "parcels.lyr"
    data_path.write_bytes(b"fake lyr file")

    adapter.propose_change(
        str(tmp_path / "a.aprx"),
        {"action": "add_layer", "data_path": str(data_path)},
        str(tmp_path / "p.png"),
    )

    active_map.addDataFromPath.assert_called_once_with(str(data_path))


def test_add_layer_with_nonexistent_path_raises_instead_of_calling_arcpy(tmp_path):
    """2026-08-20 實測：對不存在的路徑呼叫 arcpy.mapping.Layer() 會讓進程卡死，
    所以要在呼叫 arcpy 之前就擋下來，不能指望 arcpy 自己乾淨地失敗。"""
    fake_arcpy, project, active_map, *_ = _make_fake_arcpy(["roads"], ["Layout1"])
    adapter = ArcPyProAdapter(arcpy_module=fake_arcpy)

    with pytest.raises(FileNotFoundError):
        adapter.propose_change(
            str(tmp_path / "a.aprx"),
            {"action": "add_layer", "data_path": str(tmp_path / "does-not-exist.lyr")},
            str(tmp_path / "p.png"),
        )


def test_set_symbology_with_unknown_layer_raises_layer_not_found_error(tmp_path):
    """2026-08-22 code review 抓到：原本用 next(...) 找不到圖層會丟沒有訊息的
    StopIteration，同一類問題 arcpy_legacy_adapter.py 也有，這是 Pro 這條路徑
    的對應修正。"""
    fake_arcpy, *_ = _make_fake_arcpy(["roads"], ["Layout1"])
    adapter = ArcPyProAdapter(arcpy_module=fake_arcpy)

    with pytest.raises(LayerNotFoundError, match="parcels"):
        adapter.propose_change(
            str(tmp_path / "a.aprx"),
            {"action": "set_symbology", "layer": "parcels", "params": {}},
            "C:\\tmp\\p.png",
        )


def test_export_layout_with_unknown_layout_raises_layout_not_found_error(tmp_path):
    fake_arcpy, *_ = _make_fake_arcpy(["roads"], ["Layout1"])
    adapter = ArcPyProAdapter(arcpy_module=fake_arcpy)

    with pytest.raises(LayoutNotFoundError, match="DoesNotExist"):
        adapter.propose_change(
            str(tmp_path / "a.aprx"),
            {"action": "export_layout", "layout": "DoesNotExist", "output_path": "C:\\out\\x.pdf"},
            "C:\\tmp\\p.png",
        )


def test_propose_change_return_shape_includes_success_and_unsupported_options(tmp_path):
    """2026-08-22 code review 抓到：propose_change 原本只回傳 diff_summary，
    跟 ArcMapLegacyAdapter 的回傳形狀不對稱，MCPTools 檢查 success/
    unsupported_options 時只能依賴預設值猜測——明講成一致的形狀。"""
    fake_arcpy, *_ = _make_fake_arcpy(["roads"], ["Layout1"])
    adapter = ArcPyProAdapter(arcpy_module=fake_arcpy)

    result = adapter.propose_change(
        str(tmp_path / "a.aprx"),
        {"action": "export_layout", "layout": "Layout1", "output_path": "C:\\out\\x.pdf"},
        str(tmp_path / "p.png"),
    )

    assert result["success"] is True
    assert result["unsupported_options"] == []


def test_set_symbology_updates_named_layer(tmp_path):
    fake_arcpy, project, active_map, layers, _ = _make_fake_arcpy(["roads"], ["Layout1"])
    adapter = ArcPyProAdapter(arcpy_module=fake_arcpy)

    adapter.propose_change(
        str(tmp_path / "a.aprx"),
        {"action": "set_symbology", "layer": "roads", "params": {"renderer": "graduated"}},
        str(tmp_path / "p.png"),
    )

    assert layers[0].symbology.renderer == "graduated"


def test_export_layout_finds_layout_by_name_and_exports_pdf(tmp_path):
    fake_arcpy, project, *_ = _make_fake_arcpy(["roads"], ["Overview", "Detail"])
    adapter = ArcPyProAdapter(arcpy_module=fake_arcpy)
    layouts = project.listLayouts.return_value

    adapter.propose_change(
        str(tmp_path / "a.aprx"),
        {"action": "export_layout", "layout": "Detail", "output_path": "C:\\out\\d.pdf"},
        str(tmp_path / "p.png"),
    )

    layouts[1].exportToPDF.assert_called_once_with("C:\\out\\d.pdf")
    layouts[0].exportToPDF.assert_not_called()


def test_export_layout_with_png_output_path_calls_export_to_png_not_pdf(tmp_path):
    """同 Legacy Adapter 的修正：依副檔名分流，不能不管副檔名一律匯出 PDF。"""
    fake_arcpy, project, *_ = _make_fake_arcpy(["roads"], ["Layout1"])
    adapter = ArcPyProAdapter(arcpy_module=fake_arcpy)
    layouts = project.listLayouts.return_value

    adapter.propose_change(
        str(tmp_path / "a.aprx"),
        {"action": "export_layout", "layout": "Layout1", "output_path": "C:\\out\\d.png"},
        str(tmp_path / "p.png"),
    )

    layouts[0].exportToPNG.assert_any_call("C:\\out\\d.png")
    layouts[0].exportToPDF.assert_not_called()


def test_export_layout_with_unsupported_extension_raises(tmp_path):
    fake_arcpy, project, *_ = _make_fake_arcpy(["roads"], ["Layout1"])
    adapter = ArcPyProAdapter(arcpy_module=fake_arcpy)
    layouts = project.listLayouts.return_value

    with pytest.raises(ValueError):
        adapter.propose_change(
            str(tmp_path / "a.aprx"),
            {"action": "export_layout", "layout": "Layout1", "output_path": "C:\\out\\d.bmp"},
            str(tmp_path / "p.png"),
        )

    layouts[0].exportToPDF.assert_not_called()


def test_export_layout_with_jpeg_output_path_calls_export_to_jpeg(tmp_path):
    """2026-08-29：放寬 .jpg/.jpeg 支援——跟 .pdf/.png 同一套依副檔名分流邏輯。"""
    fake_arcpy, project, *_ = _make_fake_arcpy(["roads"], ["Layout1"])
    adapter = ArcPyProAdapter(arcpy_module=fake_arcpy)
    layouts = project.listLayouts.return_value

    for ext in (".jpg", ".jpeg"):
        layouts[0].reset_mock()
        adapter.propose_change(
            str(tmp_path / "a.aprx"),
            {"action": "export_layout", "layout": "Layout1", "output_path": "C:\\out\\d" + ext},
            str(tmp_path / "p.png"),
        )
        layouts[0].exportToJPEG.assert_called_once_with("C:\\out\\d" + ext)
        layouts[0].exportToPDF.assert_not_called()


def test_export_layout_with_tiff_output_path_calls_export_to_tiff(tmp_path):
    """2026-08-29：放寬 .tiff/.tif 支援——跟 .pdf/.png 同一套依副檔名分流邏輯。"""
    fake_arcpy, project, *_ = _make_fake_arcpy(["roads"], ["Layout1"])
    adapter = ArcPyProAdapter(arcpy_module=fake_arcpy)
    layouts = project.listLayouts.return_value

    for ext in (".tiff", ".tif"):
        layouts[0].reset_mock()
        adapter.propose_change(
            str(tmp_path / "a.aprx"),
            {"action": "export_layout", "layout": "Layout1", "output_path": "C:\\out\\d" + ext},
            str(tmp_path / "p.png"),
        )
        layouts[0].exportToTIFF.assert_called_once_with("C:\\out\\d" + ext)
        layouts[0].exportToPDF.assert_not_called()


def test_export_layout_without_layout_field_defaults_to_first_layout(tmp_path):
    """plan_operations 的 LLM prompt 明講 export_layout 只需要 output_path，不會給
    layout 欄位——沒指定就該用第一個 layout，不能 KeyError。"""
    fake_arcpy, project, *_ = _make_fake_arcpy(["roads"], ["Overview", "Detail"])
    adapter = ArcPyProAdapter(arcpy_module=fake_arcpy)
    layouts = project.listLayouts.return_value

    adapter.propose_change(
        str(tmp_path / "a.aprx"),
        {"action": "export_layout", "output_path": "C:\\out\\d.pdf"},
        str(tmp_path / "p.png"),
    )

    layouts[0].exportToPDF.assert_called_once_with("C:\\out\\d.pdf")
    layouts[1].exportToPDF.assert_not_called()
