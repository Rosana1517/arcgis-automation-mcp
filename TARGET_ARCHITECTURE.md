# 目標架構（SPEC v2.5）

## 邊界

```text
Portable GUI → Application Orchestrator → Command Bus / Query Service
          → Policy + Validation → Workflow Compiler → Execution Plan
          → Tool Execution Service → Compatibility Resolver → Execution Supervisor
          → per-runtime Queue → ArcMap Worker | ArcGIS Pro Worker
```

- GUI、AI 與主應用 runtime **不得** import `arcpy`。
- ArcMap 與 Pro worker 只能使用各自 ArcGIS 擁有的 Python runtime；不得承接主程序的 GDAL／PROJ／GEOS／PATH。
- Tool Catalog 只描述與驗證；Tool Resolver 解析實作與 runtime；Tool Execution Service 是唯一正式執行入口。
- Durable truth 是 Project Store / Run Store；事件只用於有序、可重播的狀態傳輸；GUI ViewModel 為衍生狀態。

## 第一個垂直切片

`Open/Create Project → Detect Environment → Buffer → Preview → Human approval → Execute → Ordered events → Run Store → Result → Minimal Map → Run history`

只支援安全的 `Buffer` 與本機工作區。任何覆寫、既有輸出或未通過 preflight 都必須停止在 preview，不能進入 commit。

## 元件與既有程式的對應

| 目標元件 | 初期來源 | 狀態 |
|---|---|---|
| Runtime/Capability Service | `engine_router.py`、bridge health probe | WRAP |
| ArcMap Worker | `legacy_bridge_worker.py`、`arcpy_legacy_bridge_adapter.py` | WRAP |
| Tool Catalog | `tool_registry.py` | REFACTOR |
| Tool Execution Service | `application_service.py`、`mcp_tools.py` | REFACTOR |
| Run Store | `jobs_store.py`、`workflow/store.py` | REFACTOR |
| Command/Query/Event contracts | `contracts.py` | REPLACE contract surface |
| Project Store | 無 | BUILD |
| Map Data Service | 無 | BUILD |
| GUI shell | `real_flow_gui*.py`、`gui_*.py` | WRAP |
