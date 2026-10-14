# Application Event Schema

> 校正：2026-10-13。本版以 `execution_supervisor._application_event_type()`（`src/arcgis_automation/execution_supervisor.py:34-38`）與 `run_store.py` 的實際行為為準。舊版宣告的 `StepStarted` / `CancelRequested` / `CleanupStarted` 不存在於實作，且缺少 `Heartbeat` / `Log`——此漂移記為 KF-014。

## 兩層事件型別（不可混用）

1. **Worker wire events**（worker ↔ supervisor 傳輸層，`worker_protocol.py:11-12`）：
   `REQUEST, ACCEPTED, STARTED, PROGRESS, HEARTBEAT, LOG, WARNING, RESULT, ERROR, CANCEL_REQUEST, CANCEL_ACK, CLEANUP, FINISHED`
   全大寫、大小寫敏感；只存在於 transport，**不是 durable truth**。
2. **Application events**（Run Store 持久化層，durable truth）：
   supervisor 映射——`ACCEPTED→RunAccepted`、`STARTED→RunStarted`、`CANCEL_ACK→CancelAcknowledged`、`FINISHED→RunFinished`、`ERROR→Error`；其餘走 `worker_type.title()` fallback：`PROGRESS→Progress`、`RESULT→Result`、`WARNING→Warning`、`HEARTBEAT→Heartbeat`、`LOG→Log`、`CLEANUP→Cleanup`。
   目前實際集合：`RunAccepted, RunStarted, Progress, Heartbeat, Log, Warning, Result, Error, CancelAcknowledged, Cleanup, RunFinished`。

## 事件信封

```json
{
  "event_id": "uuid",
  "aggregate_id": "project_id or run_id",
  "run_id": "uuid | null",
  "sequence": 1,
  "schema_version": "1.0",
  "event_type": "RunStarted",
  "timestamp": "RFC3339 UTC",
  "payload": {}
}
```

## 規則

1. sequence 對同一 aggregate 嚴格遞增。
2. event_id 重複：ignore；sequence 舊：reject；sequence 缺口：從 Run Store replay。
3. GUI 只能把事件套入 ViewModel；Run Store 是 durable truth。
4. `Progress` payload 必帶 `kind`（DETERMINATE / INDETERMINATE / STEP_BASED / ITEM_BASED）與 `completed` / `total`（不適用時省略）；**禁止偽造百分比**。STEP_BASED 進度用 `Progress` 表達，不存在獨立的 `StepStarted` 事件型別。
5. `Error` payload 必帶 `normalized_error`；raw error 只進 diagnostic，不得進入 GUI 第一眼。
6. Progress 節流：worker 端不得每 feature 一筆；GUI 端 coalesce 至 5–10 筆/秒（實際值由 POC benchmark 修訂）。
7. `CANCEL_REQUEST` 是 supervisor→worker 的控制訊息，**不是 application event**；取消的 durable 記錄是 `CancelAcknowledged`。
8. 不得以 event 或 stdout 當唯一 durable state。

## 與舊版的差異（KF-014）

- 移除不存在的 `StepStarted`（STEP_BASED 由 `Progress.kind` 表達）。
- `CancelRequested` 不是持久事件；`CleanupStarted` 實際為 `Cleanup`。
- 補上 `Heartbeat`、`Log`。
- 待建：contract test 比對「文件型別集合 == 程式映射輸出集合」，防止再次漂移（目前 NOT_TESTED）。
