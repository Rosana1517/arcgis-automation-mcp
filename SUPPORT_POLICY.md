# 支援政策（草案）

- 支援請求先提供 Diagnostic Bundle；bundle 需移除 `SECRET`、保留最低必要 metadata。
- 僅在 `SUPPORTED` 或 `TESTED` matrix 組合承諾重現；`BEST_EFFORT` 與 `NOT_TESTED` 需明確告知限制。
- 不接受未經批准的 raw ArcPy 或修改後 worker runtime 作為可支援配置。
- 每個 incident 必須保存 diagnostic ID、app/runtime/tool/workflow version、config hash 與 event sequence summary。
