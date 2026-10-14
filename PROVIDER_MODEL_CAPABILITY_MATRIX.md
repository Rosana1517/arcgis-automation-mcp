# Provider / Model Capability Matrix

| Provider | Model | Tool calling | Structured output | Streaming | Local only | Evidence | Status |
|---|---|---|---|---|---|---|---|
| OpenAI-compatible（既有 client） | `agnes`（既有文件） | PARTIAL | PARTIAL | UNKNOWN | 否 | unit/config only | NOT_TESTED |
| OpenAI Agents SDK | 未整合 | UNKNOWN | UNKNOWN | UNKNOWN | 否 | 無 | NOT_TESTED |
| Ollama OpenAI-compatible | 未整合 | UNKNOWN | UNKNOWN | UNKNOWN | 是（候選） | 無 | NOT_TESTED |

在 Phase 2 前，每個 profile 必須記錄 provider、model digest/version、capabilities、verified_at、eval dataset version。Local Only 必須以 zero-outbound test 證明。
