# Run Store Schema

第一版採 SQLite，但以 repository interface 隔離。

| Table | Key fields | 用途 |
|---|---|---|
| `schema_migrations` | `version, applied_at, checksum` | 可驗證 migration |
| `runs` | `run_id, project_id, status, plan_digest, runtime_id, created_at, updated_at` | durable run state |
| `run_events` | `event_id, run_id, sequence, schema_version, event_type, payload_json` | ordered replay log |
| `run_steps` | `run_id, step_id, status, input_fingerprint, output_refs` | checkpoint/resume |
| `approvals` | `approval_id, run_id, plan_digest, actor, approved_at` | 人工批准稽核 |
| `artifacts` | `artifact_id, run_id, kind, path_ref, checksum` | output/diagnostic refs |

- 寫入序列化；啟用 WAL 前須在目標 Windows/portable workspace 實測鎖定行為。
- command 接受、run state transition、event append 在同一 transaction。
- 啟動時做 integrity check、備份與 corruption recovery；失敗時 read-only recovery，不假裝 resume 成功。

## 實作狀態

`run_store.py` 已具 migration v1、WAL、write transaction、event ordering/replay 與 checkpoint API。reopen/replay unit test 已通過；corruption recovery、concurrent read policy 與跨程序 lock 真機驗證仍為 NOT_TESTED。
