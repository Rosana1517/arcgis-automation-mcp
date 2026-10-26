"""Pro adapter confirm_commit 的保存語意單測（從 test_arcpy_pro_adapter.py 拆出）。

拆分原因：主檔案加上 relativePaths 測試後超過 300 行上限（ARCH.md 第 11 節）。
本機沒有 ArcGIS Pro 授權，以下皆為 mock 級驗證；真正對著 arcpy.mp 的整合
測試需要授權機器（見 spec Testing Plan）。
"""
from __future__ import annotations

from pathlib import Path
from unittest import mock

from arcgis_automation.adapters.arcpy_pro_adapter import ArcPyProAdapter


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


def test_confirm_commit_disables_relative_paths_before_save(tmp_path):
    """2026-10-23：saveACopy 到暫存目錄會按暫存檔位置重算相對路徑，移回原位後
    專案內數據來源路徑被污染（Legacy/MCP 兩路已真機實證此機制，見
    deliverables/gstack/cadastral-10km-demo-2026-10-23.md §4.2）。保存前關閉
    相對路徑儲存。⚠️ 本機無 Pro 授權，僅 mock 覆蓋、尚未真機驗證。"""
    fake_arcpy, project, *_ = _make_fake_arcpy(["roads"], ["Layout1"])
    adapter = ArcPyProAdapter(arcpy_module=fake_arcpy)
    target = tmp_path / "a.aprx"
    target.write_bytes(b"old content")
    project.saveACopy.side_effect = lambda path: Path(path).write_bytes(b"new content")

    result = adapter.confirm_commit(
        str(target),
        {"action": "export_layout", "layout": "Layout1", "output_path": "C:\\out\\x.pdf"},
    )

    assert result["success"] is True
    assert project.relativePaths is False
