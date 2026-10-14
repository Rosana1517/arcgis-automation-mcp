# Application Project Schema

`ApplicationProject` 是本產品的 project domain，不是 `.mxd` 或 `.aprx`。

```json
{
  "schema_version": "1.0",
  "project_id": "uuid",
  "name": "string",
  "created_at": "RFC3339 UTC",
  "updated_at": "RFC3339 UTC",
  "input_resources": ["DatasetRef"],
  "logical_layers": ["MapLayerView"],
  "saved_workflows": ["WorkflowRef"],
  "workflow_versions": {"workflow_id": "version"},
  "recent_runs": ["run_id"],
  "result_refs": ["OutputRef"],
  "map_state": "MapViewState",
  "ai_context_refs": ["ContextRef"],
  "runtime_preference": "runtime_id | auto",
  "project_settings": {}
}
```

## 不可變條件

- 所有跨 runtime reference 為 JSON-serializable，禁止傳遞 ArcPy object。
- `schema_version` 必須由 migration 管理；未知版本只可 read-only 開啟。
- 任何外部 `.mxd` / `.aprx` 用 `MapDocumentRef` / `ArcGISProjectRef` 表示，並保存 normalized path、display name、fingerprint 與 runtime compatibility。
