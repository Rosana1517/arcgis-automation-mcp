"""spec: arcgis-automation-v1-spec.md Child Issue #4，2026-08-29 新增 add_xy_table.

Separate file to keep test_arcpy_pro_adapter.py under the 300-line cap
(ARCH.md section 11). No Pro license on this machine; validates dispatch
logic against a fake arcpy module only.
"""
from __future__ import annotations

from unittest import mock

import pytest

from arcgis_automation.adapters.arcpy_pro_adapter import (
    ArcPyProAdapter,
    SpatialReferenceRequiredError,
)


def _make_fake_arcpy():
    active_map = mock.Mock()
    active_map.listLayers.return_value = []

    project = mock.Mock()
    project.listMaps.return_value = [active_map]
    project.listLayouts.return_value = [mock.Mock(name="Layout1")]

    fake_arcpy = mock.Mock()
    fake_arcpy.mp.ArcGISProject.return_value = project
    return fake_arcpy, project, active_map


def test_add_xy_table_requires_spatial_reference(tmp_path):
    fake_arcpy, project, active_map = _make_fake_arcpy()
    adapter = ArcPyProAdapter(arcpy_module=fake_arcpy)
    csv_path = tmp_path / "coords.csv"
    csv_path.write_bytes(b"x,y\n121.5,25.05\n")

    with pytest.raises(SpatialReferenceRequiredError):
        adapter.propose_change(
            str(tmp_path / "a.aprx"),
            {
                "action": "add_xy_table",
                "layer": "pts",
                "data_path": str(csv_path),
                "x_field": "x",
                "y_field": "y",
            },
            str(tmp_path / "p.png"),
        )

    fake_arcpy.management.XYTableToPoint.assert_not_called()


def test_add_xy_table_with_csv_creates_point_layer(tmp_path):
    fake_arcpy, project, active_map = _make_fake_arcpy()
    adapter = ArcPyProAdapter(arcpy_module=fake_arcpy)
    csv_path = tmp_path / "coords.csv"
    csv_path.write_bytes(b"x,y\n121.5,25.05\n")
    out_fc = str(tmp_path / "_xy_converted" / "pts.shp")

    adapter.propose_change(
        str(tmp_path / "a.aprx"),
        {
            "action": "add_xy_table",
            "layer": "pts",
            "data_path": str(csv_path),
            "x_field": "x",
            "y_field": "y",
            "spatial_reference": 4326,
        },
        str(tmp_path / "p.png"),
    )

    fake_arcpy.SpatialReference.assert_called_once_with(4326)
    fake_arcpy.management.XYTableToPoint.assert_called_once_with(
        str(csv_path), out_fc, "x", "y", None, fake_arcpy.SpatialReference.return_value
    )
    active_map.addDataFromPath.assert_called_once_with(out_fc)


def test_add_xy_table_with_nonexistent_workbook_raises(tmp_path):
    fake_arcpy, project, active_map = _make_fake_arcpy()
    adapter = ArcPyProAdapter(arcpy_module=fake_arcpy)

    with pytest.raises(FileNotFoundError):
        adapter.propose_change(
            str(tmp_path / "a.aprx"),
            {
                "action": "add_xy_table",
                "layer": "pts",
                "data_path": str(tmp_path / "does-not-exist.xlsx") + "\\Sheet1$",
                "x_field": "x",
                "y_field": "y",
                "spatial_reference": 4326,
            },
            str(tmp_path / "p.png"),
        )

    fake_arcpy.management.XYTableToPoint.assert_not_called()


def test_add_xy_table_with_unsupported_extension_rejected(tmp_path):
    fake_arcpy, project, active_map = _make_fake_arcpy()
    adapter = ArcPyProAdapter(arcpy_module=fake_arcpy)
    bad_path = tmp_path / "coords.txt"
    bad_path.write_bytes(b"x,y\n1,2\n")

    with pytest.raises(ValueError):
        adapter.propose_change(
            str(tmp_path / "a.aprx"),
            {
                "action": "add_xy_table",
                "layer": "pts",
                "data_path": str(bad_path),
                "x_field": "x",
                "y_field": "y",
                "spatial_reference": 4326,
            },
            str(tmp_path / "p.png"),
        )

    fake_arcpy.management.XYTableToPoint.assert_not_called()
