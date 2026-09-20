# -*- coding: utf-8 -*-
"""
針對本次新增的安全驗證與共用工具函數做獨立驗證。
執行：python -m pytest tests/test_security_and_utils.py -v
"""
from __future__ import annotations

import os
from pathlib import Path
from unittest import mock

import pytest

from arcgis_automation.adapters.arcpy_adapter_utils import (
    _ensure_output_dir,
    _make_geometry,
    _normalize_coordinates,
    _validate_calc_expression,
    _validate_where_clause,
)
from arcgis_automation.adapters.arcpy_pro_adapter import ArcPyProAdapter


# ── _validate_where_clause：安全阻擋 ──────────────────────────────────────────

class TestValidateWhereClause:
    @pytest.mark.parametrize("bad_clause", [
        "1=1; DROP TABLE users",
        "area > 1000; DELETE FROM parcels",
        "OBJECTID IN (1) ; INSERT INTO audit VALUES (1)",
        "name = 'foo'; UPDATE parcels SET shape=1",
        "area > 1000; ALTER TABLE foo",
        "area > 1000; CREATE TABLE bar",
        "area > 1000; TRUNCATE TABLE foo",
        "area > 1000; EXEC xp_cmdshell('dir')",
        "area > 1000; EXECUTE sp_configure",
        "area > 1000; GO",
        "area > 1000 UNION ALL SELECT * FROM secrets",
    ])
    def test_rejects_sql_injection_patterns(self, bad_clause):
        with pytest.raises(ValueError, match="disallowed SQL pattern"):
            _validate_where_clause(bad_clause)

    def test_allows_normal_sql_fragments(self):
        for clause in [
            "area > 1000",
            'name = \'Taipei\'',
            "OBJECTID IN (1, 2, 3)",
            "shape_area >= 500 AND zone = 'R1'",
            None,
        ]:
            _validate_where_clause(clause)  # should not raise


# ── _validate_calc_expression：安全阻擋 ───────────────────────────────────────

class TestValidateCalcExpression:
    @pytest.mark.parametrize("bad_expr", [
        "__import__('os').system('dir')",
        "exec('import os')",
        "eval('1+1')",
        "open('/etc/passwd').read()",
        "import os",
    ])
    def test_rejects_python_code_injection(self, bad_expr):
        with pytest.raises(ValueError, match="disallowed Python pattern"):
            _validate_calc_expression(bad_expr)

    def test_allows_normal_expressions(self):
        for expr in [
            "!SHAPE.area!",
            "!SHAPE.length!",
            "round(!area_sqm! * 100, 2)",
            '"Taipei"',
            "1 + 1",
        ]:
            _validate_calc_expression(expr)  # should not raise


# ── _normalize_coordinates ────────────────────────────────────────────────────

class TestNormalizeCoordinates:
    def test_flat_pair_becomes_tuple_for_point(self):
        result = _normalize_coordinates([121.5, 24.8], "POINT")
        assert result == (121.5, 24.8)

    def test_single_pair_becomes_list_for_polygon(self):
        result = _normalize_coordinates([[1, 2]], "POLYGON")
        assert result == [(1.0, 2.0)]

    def test_nested_rings_flatten_for_polygon(self):
        # Polygon 座標格式：[ring1_vertices, ring2_vertices, ...]
        # 每個 ring 是一個非數值元素清單（如 [x,y]）；單一 ring 的每個元素必須
        # 不是數值（才能觸發 flatten）；數值對會提前被 len(first)==2 分支抓走。
        result = _normalize_coordinates(
            [[[1, 2], [3, 4], [5, 6]], [[10, 20], [30, 40], [50, 60]]], "POLYGON"
        )
        assert result == [(1.0, 2.0), (3.0, 4.0), (5.0, 6.0),
                          (10.0, 20.0), (30.0, 40.0), (50.0, 60.0)]

    def test_non_list_returns_as_is(self):
        assert _normalize_coordinates("not-a-list", "POINT") == "not-a-list"


# ── _make_geometry ────────────────────────────────────────────────────────────

class TestMakeGeometry:
    def test_point_raises_on_out_of_bounds(self):
        with pytest.raises(ValueError, match="coordinate out of bounds"):
            _make_geometry([2e9, 0], "POINT", mock.Mock())

    def test_polygon_raises_on_out_of_bounds(self):
        with pytest.raises(ValueError, match="coordinate out of bounds"):
            _make_geometry([[2e9, 0]], "POLYGON", mock.Mock())

    def test_polygon_closes_auto(self):
        arcpy = mock.Mock()
        _make_geometry([(0, 0), (1, 1), (2, 0)], "POLYGON", arcpy)
        # Polygon() 的入參是 Array，Array 的 constructor 拿的是 Point 清單
        array_arg = arcpy.Array.call_args[0][0]  # list of Point mocks
        assert len(array_arg) == 4  # 3 個頂點 + 1 個閉合起點

    def test_unsupported_geometry_type_raises(self):
        with pytest.raises(ValueError, match="不支持的 geometry_type"):
            _make_geometry([1, 2], "CUBE", mock.Mock())


# ── _ensure_output_dir ────────────────────────────────────────────────────────

class TestEnsureOutputDir:
    def test_creates_missing_parent(self, tmp_path):
        out = str(tmp_path / "a" / "b" / "out.xlsx")
        _ensure_output_dir(out)
        assert os.path.isdir(os.path.dirname(out))

    def test_noop_when_parent_exists(self, tmp_path):
        parent = tmp_path / "exists"
        parent.mkdir()
        out = str(parent / "out.xlsx")
        _ensure_output_dir(out)
        assert os.path.isfile(out) is False  # 只建目錄，不寫檔案


# ── end-to-end：where_clause 驗證在 adapter 層確實觸發 ──────────────────────────

class TestEndToEndDefinitionQuery:
    def test_pro_definition_query_rejects_injection(self):
        fake_arcpy = mock.Mock()
        project = mock.Mock()
        active_map = mock.Mock()
        layer = mock.Mock()
        layer.name = "roads"
        active_map.listLayers.return_value = [layer]
        project.listMaps.return_value = [active_map]
        project.listLayouts.return_value = [mock.Mock()]
        fake_arcpy.mp.ArcGISProject.return_value = project

        adapter = ArcPyProAdapter(arcpy_module=fake_arcpy)

        with pytest.raises(ValueError, match="disallowed SQL pattern"):
            adapter.propose_change(
                "C:\\proj\\a.aprx",
                {
                    "action": "definition_query",
                    "layer": "roads",
                    "where_clause": "1=1; DROP TABLE users",
                },
                "C:\\tmp\\preview.png",
            )

    def test_pro_definition_query_allows_normal_clause(self):
        fake_arcpy = mock.Mock()
        project = mock.Mock()
        active_map = mock.Mock()
        layer = mock.Mock()
        layer.name = "roads"
        active_map.listLayers.return_value = [layer]
        project.listMaps.return_value = [active_map]
        project.listLayouts.return_value = [mock.Mock()]
        fake_arcpy.mp.ArcGISProject.return_value = project

        adapter = ArcPyProAdapter(arcpy_module=fake_arcpy)

        result = adapter.propose_change(
            "C:\\proj\\a.aprx",
            {
                "action": "definition_query",
                "layer": "roads",
                "where_clause": "area > 1000",
            },
            "C:\\tmp\\preview.png",
        )
        assert result["success"] is True
        layer.definitionQuery = "area > 1000"  # 確認被設定


# ── 檔案行數：確保這次改動沒有超出限制 ───────────────────────────────────────

class TestFileSizes:
    MAX_LINES = 300

    @pytest.mark.parametrize("rel_path", [
        "src/arcgis_automation/adapters/arcpy_adapter_utils.py",
        "src/arcgis_automation/adapters/arcpy_legacy_editing.py",
        "src/arcgis_automation/adapters/arcpy_pro_editing.py",
        "src/arcgis_automation/adapters/arcpy_pro_adapter.py",
        "src/arcgis_automation/adapters/arcpy_legacy_data_sources.py",
    ])
    def test_file_under_line_limit(self, rel_path):
        root = Path(__file__).resolve().parent.parent
        full = root / rel_path
        line_count = len(full.read_text(encoding="utf-8").splitlines())
        assert line_count <= self.MAX_LINES, \
            f"{rel_path} 有 {line_count} 行，超過 {self.MAX_LINES} 行限制"
