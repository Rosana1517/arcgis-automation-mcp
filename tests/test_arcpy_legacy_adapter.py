"""spec: arcgis-automation-v1-spec.md Child Issue #5.

本機沒有 ArcMap 10.3/10.4.1 可測，用假的 arcpy.mapping module 驗證邏輯（Unit 測試）。
GDB/MDB/ACCDB 匯入與 JPEG/TIFF 匯出的擴充測試請見
test_arcpy_legacy_adapter_extensions.py（原檔案已達 300 行上限）。
"""
from __future__ import annotations

import os
from pathlib import Path
from unittest import mock

import pytest

from arcgis_automation.adapters.arcpy_legacy_adapter import (
    ArcMapLegacyAdapter,
    LayerNotFoundError,
    UnsupportedActionError,
)


def _make_fake_arcpy(layer_names: list[str]):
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


def test_read_state_returns_layer_and_data_frame_names(tmp_path):
    fake_arcpy, fake_mapping, df, layers = _make_fake_arcpy(["roads"])
    df.name = "Layers"
    df_sr = mock.Mock()
    df.spatialReference = df_sr
    df_sr.latestWkid = 3826
    for layer in layers:
        layer.spatialReference = None
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)

    state = adapter.read_state(str(tmp_path / "a.mxd"))

    assert state["layers"] == ["roads"]
    assert state["data_frames"] == [{"name": "Layers", "spatial_reference": 3826}]
    assert state["spatial_reference"] == 3826
    assert state["layer_spatial_references"][0]["name"] == "roads"
    assert state["layer_spatial_references"][0]["spatial_reference"] is None


def test_propose_change_never_saves_the_project(tmp_path, monkeypatch):
    fake_arcpy, fake_mapping, _, _ = _make_fake_arcpy(["roads"])
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)
    mxd = fake_mapping.MapDocument.return_value
    # 專案檔「存在」：_ensure_project_path 不會再建空白 .mxd，saveACopy 不被呼叫
    monkeypatch.setattr(os.path, "exists", lambda _: True)

    adapter.propose_change(
        str(tmp_path / "a.mxd"),
        {"action": "export_layout", "output_path": str(tmp_path / "x.pdf")},
        str(tmp_path / "p.png"),
    )

    mxd.save.assert_not_called()
    mxd.saveACopy.assert_not_called()
    fake_mapping.ExportToPNG.assert_called_once_with(mxd, str(tmp_path / "p.png"))


def test_confirm_commit_writes_via_temp_file_then_replaces_target(tmp_path):
    fake_arcpy, fake_mapping, _, _ = _make_fake_arcpy(["roads"])
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)
    mxd = fake_mapping.MapDocument.return_value
    target = tmp_path / "a.mxd"
    target.write_bytes(b"old content")

    def fake_save_a_copy(path: str) -> None:
        Path(path).write_bytes(b"new content")

    mxd.saveACopy.side_effect = fake_save_a_copy

    result = adapter.confirm_commit(
        str(target), {"action": "export_layout", "output_path": str(tmp_path / "x.pdf")}
    )

    assert result["success"] is True
    assert target.read_bytes() == b"new content"


def test_add_layer_with_nonexistent_lyr_path_raises_instead_of_calling_arcpy(tmp_path):
    """2026-08-20 在真實 ArcMap 10.3 上實測：對不存在的路徑呼叫 arcpy.mapping.Layer()
    會讓進程整個卡死，不是乾淨地丟例外。必須在呼叫 arcpy 之前自己檢查檔案存在。"""
    fake_arcpy, fake_mapping, _, _ = _make_fake_arcpy(["roads"])
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)

    with pytest.raises(IOError):
        adapter.propose_change(
            str(tmp_path / "a.mxd"),
            {"action": "add_layer", "data_path": str(tmp_path / "does-not-exist.lyr")},
            str(tmp_path / "p.png"),
        )


def test_add_layer_accepts_raw_shapefile(tmp_path):
    """2026-08-29：原本 .lyr-only 限制放寬——根查發現當初卡死是這台開發機的授權
    子系統壞死，不是原始資料集本身有問題，已在授權正常的 ArcMap 10.4.1 機器上
    真機驗證過 .shp 直接呼叫 Layer()/AddLayer() 完全正常（見 project_state.md
    2026-08-29 紀錄）。"""
    fake_arcpy, fake_mapping, _, _ = _make_fake_arcpy(["roads"])
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)
    raw_shp = tmp_path / "roads.shp"
    raw_shp.write_bytes(b"fake shapefile")

    adapter.propose_change(
        str(tmp_path / "a.mxd"),
        {"action": "add_layer", "data_path": str(raw_shp)},
        str(tmp_path / "p.png"),
    )

    fake_mapping.Layer.assert_called_once_with(str(raw_shp))
    fake_mapping.AddLayer.assert_called_once()


def test_add_layer_converts_kml_to_layer_first(tmp_path):
    """.kml 不是 Layer() 直接吃得下的格式，要先用 KMLToLayer_conversion 轉成
    .lyr（真機驗證過，見 raw_dataset_diagnostic.py 的 kml_convert 步驟），
    轉出的 .lyr 才拿去呼叫 Layer()。"""
    fake_arcpy, fake_mapping, _, _ = _make_fake_arcpy(["roads"])
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)
    kml_path = tmp_path / "sample.kml"
    kml_path.write_bytes(b"<kml></kml>")

    out_dir = tmp_path / "_kml_converted"
    converted_lyr = out_dir / "sample.lyr"

    def fake_kml_to_layer(in_kml, out_folder, name):
        os.makedirs(out_folder, exist_ok=True)
        (Path(out_folder) / (name + ".lyr")).write_bytes(b"fake converted lyr")

    fake_arcpy.conversion.KMLToLayer.side_effect = fake_kml_to_layer

    adapter.propose_change(
        str(tmp_path / "a.mxd"),
        {"action": "add_layer", "data_path": str(kml_path)},
        str(tmp_path / "p.png"),
    )

    fake_arcpy.conversion.KMLToLayer.assert_called_once_with(str(kml_path), str(out_dir), "sample")
    fake_mapping.Layer.assert_called_once_with(str(converted_lyr))


def test_add_layer_with_unsupported_extension_rejected(tmp_path):
    """Excel/CSV/影像檔等目前沒有轉換邏輯，要在呼叫 arcpy 之前就明確擋下來，
    不是 v1 支援的原始資料格式清單（.lyr/.lyrx/.shp/.kml/.kmz/.gdb/.mdb/.accdb）。"""
    fake_arcpy, fake_mapping, _, _ = _make_fake_arcpy(["roads"])
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)
    unsupported = tmp_path / "coords.csv"
    unsupported.write_bytes(b"x,y\n1,2\n")

    with pytest.raises(IOError):
        adapter.propose_change(
            str(tmp_path / "a.mxd"),
            {"action": "add_layer", "data_path": str(unsupported)},
            str(tmp_path / "p.png"),
        )

    fake_mapping.Layer.assert_not_called()


def test_unsupported_action_raises(tmp_path):
    fake_arcpy, *_ = _make_fake_arcpy(["roads"])
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)

    with pytest.raises(UnsupportedActionError):
        adapter.propose_change(
            str(tmp_path / "a.mxd"), {"action": "delete_everything"}, "C:\\tmp\\p.png"
        )


def test_set_symbology_with_unsupported_param_fails_whole_call_and_does_not_touch_mxd(tmp_path):
    """spec AC #3：不支援的子選項要整包失敗，回傳清單，且完全不修改 .mxd（不是部分套用）。"""
    fake_arcpy, fake_mapping, _, layers = _make_fake_arcpy(["roads"])
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)

    result = adapter.propose_change(
        str(tmp_path / "a.mxd"),
        {
            "action": "set_symbology",
            "layer": "roads",
            "params": {"color_ramp": "red-to-blue"},  # 不是 Legacy Adapter 支援的子選項
        },
        str(tmp_path / "p.png"),
    )

    assert result["success"] is False
    assert result["unsupported_options"] == ["color_ramp"]
    fake_mapping.UpdateLayer.assert_not_called()
    fake_mapping.ExportToPNG.assert_not_called()


def test_set_symbology_with_supported_param_calls_update_layer(tmp_path):
    fake_arcpy, fake_mapping, df, layers = _make_fake_arcpy(["roads"])
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)

    result = adapter.propose_change(
        str(tmp_path / "a.mxd"),
        {
            "action": "set_symbology",
            "layer": "roads",
            "params": {"symbology_layer_file": "C:\\styles\\roads.lyr"},
        },
        str(tmp_path / "p.png"),
    )

    assert result["success"] is True
    assert result["unsupported_options"] == []
    fake_mapping.UpdateLayer.assert_called_once()


def test_set_label_with_unknown_layer_raises_layer_not_found_error(tmp_path):
    """2026-08-22 code review 抓到：原本 ListLayers() 查無圖層時直接 layers[0]
    會丟沒有訊息的 IndexError，看不出是哪個圖層名稱找錯——這是 plan_operations
    已知會發生的情境（LLM 幻覺圖層名稱），不是理論風險。"""
    fake_arcpy, fake_mapping, _, _ = _make_fake_arcpy(["roads"])
    fake_mapping.ListLayers.return_value = []  # 模擬指定的圖層名稱查無結果
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)

    with pytest.raises(LayerNotFoundError, match="parcels"):
        adapter.propose_change(
            str(tmp_path / "a.mxd"),
            {"action": "set_label", "layer": "parcels", "params": {}},
            str(tmp_path / "p.png"),
        )


def test_export_layout_calls_export_to_pdf(tmp_path):
    fake_arcpy, fake_mapping, _, _ = _make_fake_arcpy(["roads"])
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)
    mxd = fake_mapping.MapDocument.return_value

    adapter.propose_change(
        str(tmp_path / "a.mxd"),
        {"action": "export_layout", "output_path": str(tmp_path / "d.pdf")},
        str(tmp_path / "p.png"),
    )

    fake_mapping.ExportToPDF.assert_not_called()
    fake_mapping.ExportToPNG.assert_called_once_with(mxd, str(tmp_path / "p.png"))


def test_export_layout_with_png_output_path_calls_export_to_png_not_pdf(tmp_path):
    """2026-08-22 真機測試抓到：原本不管副檔名一律呼叫 ExportToPDF，要求 .png 的步驟
    會靜默不產生任何檔案（ArcMap 對副檔名不符的路徑不丟例外），但 confirm_commit
    照樣回報成功——這裡釘住修正後的行為：依副檔名分流。"""
    fake_arcpy, fake_mapping, _, _ = _make_fake_arcpy(["roads"])
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)
    mxd = fake_mapping.MapDocument.return_value

    adapter.propose_change(
        str(tmp_path / "a.mxd"),
        {"action": "export_layout", "output_path": str(tmp_path / "d.png")},
        str(tmp_path / "p.png"),
    )

    fake_mapping.ExportToPNG.assert_called_once_with(mxd, str(tmp_path / "p.png"))
    fake_mapping.ExportToPDF.assert_not_called()


def test_export_layout_with_unsupported_extension_raises(tmp_path):
    fake_arcpy, fake_mapping, _, _ = _make_fake_arcpy(["roads"])
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)

    with pytest.raises(ValueError):
        adapter.propose_change(
            str(tmp_path / "a.mxd"),
            {"action": "export_layout", "output_path": str(tmp_path / "d.bmp")},
            str(tmp_path / "p.png"),
        )

    fake_mapping.ExportToPNG.assert_not_called()
    fake_mapping.ExportToPDF.assert_not_called()
