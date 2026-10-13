import pytest

from arcgis_automation.map_contracts import (
    DIRECT_GEOJSON_MAX_BYTES,
    DisplayRepresentation,
    SpatialReferenceRef,
    select_representation_strategy,
)


def test_map_representation_keeps_analysis_and_display_crs_separate():
    analysis = SpatialReferenceRef(wkid=3826, name="TWD97 / TM2")
    display = SpatialReferenceRef(wkid=4326, name="WGS 84")
    result = DisplayRepresentation("geojson", "memory://result", 1, 100, analysis, display)
    assert result.to_dict()["analysis_spatial_reference"]["wkid"] == 3826
    assert result.to_dict()["display_spatial_reference"]["wkid"] == 4326


def test_map_strategy_enforces_payload_budget():
    assert select_representation_strategy(100, 1024) == "direct_geojson"
    assert select_representation_strategy(20_000, 1024) == "simplify_or_sample"
    assert select_representation_strategy(200_000, DIRECT_GEOJSON_MAX_BYTES + 1) == "tile_or_summary"
    with pytest.raises(ValueError):
        select_representation_strategy(-1, 0)
