# Application Command Schema

所有 command 經 Application Orchestrator，回覆同步 `Ack`，執行進度以 Application Events 回傳。

| Command | 必填欄位 | 安全規則 |
|---|---|---|
| `OpenProjectCommand` | `command_id, project_ref` | 僅允許 workspace 內已驗證路徑 |
| `SaveProjectCommand` | `command_id, project` | version conflict 必須拒絕 |
| `ExecuteToolCommand` | `command_id, project_id, tool_id, tool_version, arguments, runtime_preference` | schema、policy、capability 與 preflight 全數通過才可排隊 |
| `ExecuteWorkflowCommand` | `command_id, workflow_ref` | 必須先 compile 成 ExecutionPlan |
| `CancelRunCommand` | `command_id, run_id` | 可重送、必須產生 cancel event |
| `RetryRunCommand` / `ResumeRunCommand` | `command_id, run_id` | 驗證 checkpoint integrity |
| `ApproveAIPlanCommand` / `RejectAIPlanCommand` | `command_id, plan_id, approved_by` | approval 綁定 immutable plan digest |
| `ChangeRuntimeCommand` | `command_id, runtime_id` | runtime 必須存在且 profile ready |

共同 envelope：`command_id, schema_version, issued_at, actor, project_id, payload`。Ack：`accepted, rejection_code, validation_errors, correlation_id`。
