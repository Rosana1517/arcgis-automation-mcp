"""spec: arcgis-automation-v1-spec.md Child Issue #5.

本機沒有 ArcMap 10.3/10.4.1 可測，用假的 arcpy.mapping module 驗證邏輯（Unit 測試）。
"""
from __future__ import annotations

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


def test_read_state_returns_layer_and_data_frame_names():
    fake_arcpy, fake_mapping, df, _ = _make_fake_arcpy(["roads"])
    df.name = "Layers"
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)

    state = adapter.read_state("C:\\proj\\a.mxd")

    assert state["layers"] == ["roads"]
    assert state["data_frames"] == ["Layers"]


def test_propose_change_never_saves_the_project(tmp_path):
    fake_arcpy, fake_mapping, _, _ = _make_fake_arcpy(["roads"])
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)
    mxd = fake_mapping.MapDocument.return_value

    adapter.propose_change(
        "C:\\proj\\a.mxd",
        {"action": "export_layout", "output_path": "C:\\out\\x.pdf"},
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
        str(target), {"action": "export_layout", "output_path": "C:\\out\\x.pdf"}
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
            "C:\\proj\\a.mxd",
            {"action": "add_layer", "data_path": str(tmp_path / "does-not-exist.lyr")},
            str(tmp_path / "p.png"),
        )


def test_add_layer_with_raw_dataset_path_rejected(tmp_path):
    """2026-08-20 根查確認：對原始資料集（如 .shp）觸發自動符號化會讓進程無限期卡死
    （150 秒實測仍無回應），排除了資料本身／window station／殘留鎖定程序等可能，鎖定
    在這台機器的 ArcGIS Desktop 安裝的預設符號渲染元件本身壞掉。已驗證 .lyr 檔案（符號
    化已內建）能穩定跑通，所以 v1 只接受 .lyr，原始資料集要在呼叫 arcpy 之前就擋下來。"""
    fake_arcpy, fake_mapping, _, _ = _make_fake_arcpy(["roads"])
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)
    raw_shp = tmp_path / "roads.shp"
    raw_shp.write_bytes(b"fake shapefile")

    with pytest.raises(IOError):
        adapter.propose_change(
            "C:\\proj\\a.mxd",
            {"action": "add_layer", "data_path": str(raw_shp)},
            str(tmp_path / "p.png"),
        )

    fake_mapping.Layer.assert_not_called()

    fake_mapping.Layer.assert_not_called()


def test_unsupported_action_raises():
    fake_arcpy, *_ = _make_fake_arcpy(["roads"])
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)

    with pytest.raises(UnsupportedActionError):
        adapter.propose_change(
            "C:\\proj\\a.mxd", {"action": "delete_everything"}, "C:\\tmp\\p.png"
        )


def test_set_symbology_with_unsupported_param_fails_whole_call_and_does_not_touch_mxd(tmp_path):
    """spec AC #3：不支援的子選項要整包失敗，回傳清單，且完全不修改 .mxd（不是部分套用）。"""
    fake_arcpy, fake_mapping, _, layers = _make_fake_arcpy(["roads"])
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)

    result = adapter.propose_change(
        "C:\\proj\\a.mxd",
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
        "C:\\proj\\a.mxd",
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
            "C:\\proj\\a.mxd",
            {"action": "set_label", "layer": "parcels", "params": {}},
            str(tmp_path / "p.png"),
        )


def test_export_layout_calls_export_to_pdf(tmp_path):
    fake_arcpy, fake_mapping, _, _ = _make_fake_arcpy(["roads"])
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)
    mxd = fake_mapping.MapDocument.return_value

    adapter.propose_change(
        "C:\\proj\\a.mxd",
        {"action": "export_layout", "output_path": "C:\\out\\d.pdf"},
        str(tmp_path / "p.png"),
    )

    fake_mapping.ExportToPDF.assert_called_once_with(mxd, "C:\\out\\d.pdf")


def test_export_layout_with_png_output_path_calls_export_to_png_not_pdf(tmp_path):
    """2026-08-22 真機測試抓到：原本不管副檔名一律呼叫 ExportToPDF，要求 .png 的步驟
    會靜默不產生任何檔案（ArcMap 對副檔名不符的路徑不丟例外），但 confirm_commit
    照樣回報成功——這裡釘住修正後的行為：依副檔名分流。"""
    fake_arcpy, fake_mapping, _, _ = _make_fake_arcpy(["roads"])
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)
    mxd = fake_mapping.MapDocument.return_value

    adapter.propose_change(
        "C:\\proj\\a.mxd",
        {"action": "export_layout", "output_path": "C:\\out\\d.png"},
        str(tmp_path / "p.png"),
    )

    fake_mapping.ExportToPNG.assert_any_call(mxd, "C:\\out\\d.png")
    fake_mapping.ExportToPDF.assert_not_called()


def test_export_layout_with_unsupported_extension_raises(tmp_path):
    fake_arcpy, fake_mapping, _, _ = _make_fake_arcpy(["roads"])
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)

    with pytest.raises(ValueError):
        adapter.propose_change(
            "C:\\proj\\a.mxd",
            {"action": "export_layout", "output_path": "C:\\out\\d.jpg"},
            str(tmp_path / "p.png"),
        )

    fake_mapping.ExportToPDF.assert_not_called()
