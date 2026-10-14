# Worker Protocol

Transport 為 UTF-8 JSON Lines，stdout 僅允許 protocol；stderr 僅供 worker/ArcPy diagnostic log。

| Event | 最小 payload |
|---|---|
| `REQUEST` | `request_id, tool_id, arguments, runtime_snapshot` |
| `ACCEPTED` / `STARTED` | `run_id, sequence` |
| `PROGRESS` | `kind, completed?, total?, message` |
| `HEARTBEAT` | `timestamp, worker_health` |
| `LOG` / `WARNING` | `code, message, details` |
| `RESULT` | `outputs, validation` |
| `ERROR` | `raw_error, normalized_error, diagnostic_id` |
| `CANCEL_REQUEST` / `CANCEL_ACK` | `run_id` |
| `CLEANUP` / `FINISHED` | `status, partial_output_state` |

## 跨 Python 2/3

- normalize Unicode NFC；路徑先 Windows normalization，再做 workspace containment check。
- Chinese path、UNC path、long path 都需 Golden Dataset coverage；目前均為 `NOT_TESTED`。
- Worker 啟動採 clean PATH allowlist；不得繼承主程序 GIS native DLL 路徑。

## 實作狀態

- `worker_protocol.py` 已提供 UTF-8 JSONL encode/decode、事件白名單、序號驗證與 sanitized environment；unit tests 3/3 PASS。
- `worker_process.py` 已提供 ArcGIS-owned Python JSONL transport、stdout protocol enforcement 與 timeout kill；unit tests 2/2 PASS。
- `arcmap_buffer_worker.py` 是第一個 Python 2.7 compatible 白名單 worker；只允許 Buffer，拒絕既有輸出；fake ArcPy tests 2/2 PASS。
- `execution_runtime.py` 會從 worker sequence 2 開始銜接 RunAccepted sequence 1，經 Supervisor 寫入同一 Run Store；mock end-to-end test 1/1 PASS。
- 既有 `legacy_bridge_worker.py` 尚未切換至此協定；ArcMap 10.4.1 真機 protocol compatibility 為 NOT_TESTED。
