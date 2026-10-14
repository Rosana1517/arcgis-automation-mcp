# Map Data Contract

```text
GIS Resource → Map Data Service → Display Transform → Display Representation
             → Map Visualization Adapter → Renderer
```

- `AnalysisSpatialReference` 永不為地圖顯示改寫；`DisplaySpatialReference` 與 `DisplayTransform` 是獨立 metadata。
- `DisplayRepresentation` 可為 `geojson`、`vector_tile`、`raster_tile`、`sampled_features` 或 `summary`。
- 初期 budget：直接 GeoJSON 最多 10,000 features 或 10 MB；超限則 simplify → sample → tile → warning/fallback。此數字必須經 POC benchmark 修訂。
- Renderer 只接受 `MapLayerView, FeatureSelection, Viewport, StyleSpec, ResultOverlay`，不得直接打開 `.shp`、FileGDB 或 ArcPy layer。
