"""Map Data Service 的 renderer-neutral 資料契約。"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


DIRECT_GEOJSON_MAX_FEATURES = 10_000
DIRECT_GEOJSON_MAX_BYTES = 10 * 1024 * 1024


@dataclass(frozen=True)
class SpatialReferenceRef:
    wkid: int | None = None
    wkt: str | None = None
    name: str = ""

    def __post_init__(self) -> None:
        if self.wkid is None and not self.wkt:
            raise ValueError("wkid or wkt is required")


@dataclass(frozen=True)
class DisplayRepresentation:
    kind: str
    uri: str
    feature_count: int
    byte_size: int
    analysis_spatial_reference: SpatialReferenceRef
    display_spatial_reference: SpatialReferenceRef
    transform: dict[str, Any] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.kind not in {"geojson", "vector_tile", "raster_tile", "sampled_features", "summary"}:
            raise ValueError("unsupported display representation")
        if self.feature_count < 0 or self.byte_size < 0:
            raise ValueError("feature_count and byte_size must be non-negative")
        if not self.uri:
            raise ValueError("uri is required")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def select_representation_strategy(feature_count: int, byte_size: int) -> str:
    """回傳 renderer 前的資料降級策略；不讀取 GIS dataset。"""
    if feature_count < 0 or byte_size < 0:
        raise ValueError("feature_count and byte_size must be non-negative")
    if feature_count <= DIRECT_GEOJSON_MAX_FEATURES and byte_size <= DIRECT_GEOJSON_MAX_BYTES:
        return "direct_geojson"
    if feature_count <= DIRECT_GEOJSON_MAX_FEATURES * 10:
        return "simplify_or_sample"
    return "tile_or_summary"


__all__ = [
    "DIRECT_GEOJSON_MAX_BYTES",
    "DIRECT_GEOJSON_MAX_FEATURES",
    "DisplayRepresentation",
    "SpatialReferenceRef",
    "select_representation_strategy",
]
