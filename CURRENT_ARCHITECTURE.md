# 現有架構盤點

## 本輪決策

- 新架構優先；既有功能若已驗證且能力較強則保留並納入新邊界。
- 暫不加入 Ollama。
- 開發與測試階段以 `agnes` OpenAI-compatible model 為主。
- 第一優先是真實 ArcMap 10.4.1 流程。
- ArcGIS Pro 保留 Adapter 擴充能力，但未取得真機證據前不得宣稱生產支援。

## 現有元件分類

| 分類 | 元件 | 判斷 |
|---|---|---|
| KEEP | `engine_router.py` | 已有跨 Python runtime 偵測與 ArcMap 10.x 路徑經驗，先保留並補強 Capability Profile。 |
| KEEP | `arcpy_legacy_bridge_adapter.py`、`legacy_bridge_worker.py` | ArcMap 10.4.1 真機流程已有證據，作為第一優先 backend。 |
| KEEP | `mcp_tools.py` 與 action guard | 已有 `read_state → propose_change → confirm_commit` 安全邊界，整合進新 Tool/Workflow 邊界。 |
| REFACTOR | `protocol.py` | 現有介面偏向 MXD 變更，需擴充為統一 Tool Request/Result 與 capability/error contract。 |
| REFACTOR | Adapter 組裝 | `composition_root.py` 目前 Pro 仍假設 in-process；先不宣稱 Pro 真機支援，改以 runtime boundary 抽象隔離。 |
| REFACTOR | Workflow modules | 已有執行器與 agent validation，但需統一 DAG、取消、重試、輸出與審計契約。 |
| REFACTOR | `llm_clients/` | 保留 agnes client；將需求分析、規劃與受控 Tool Calling 分離，避免 LLM 直接形成任意 ArcPy。 |
| WRAP | 根目錄 GUI/CLI | 逐步改接 Application Service，不一次刪除舊路徑。 |
| UNKNOWN | Portable packaging | 需在 ArcMap 10.4.1 真機與乾淨安裝環境驗證，不先假設可攜式 EXE 已完成。 |

## 已知真機證據

- ArcMap 10.4.1 + Python 2.7：已驗證環境探測、ArcPy import、MCP health check。
- ArcMap `.mxd` export、中文資料 staging、部分工作流：已有真機證據。
- ArcGIS Pro：目前只有 unit test，不能作為本階段完成條件。

## 主要架構缺口

1. Capability Profile 尚未成為 Adapter、Tool Registry、Workflow validation 的單一契約。
2. Tool 定義散落在 Adapter、MCP、LLM prompt，尚未形成可查詢、可驗證的 Registry。
3. Workflow 的工具輸入、輸出、路徑、重試與取消契約仍不完整。
4. ArcMap 真機流程與通用 GUI/Workflow 邊界仍需整合測試固定下來。
5. 執行審計需統一記錄規範 hash、角色、證據等級、結果與 blocker。

## v2.5 完整稽核補充（2026-10-08）

| 分類 | 元件／範圍 | 稽核結果 |
|---|---|---|
| KEEP | `engine_router.py` | 子程序 probe、stdin isolation 與 runtime discovery 可重用；需改成 multi-runtime Capability Collection。 |
| WRAP | `legacy_bridge_worker.py` / `arcpy_legacy_bridge_adapter.py` | ArcMap-owned Python 邊界方向正確；需轉為 JSONL worker protocol、clean PATH 與 supervisor 管理。 |
| WRAP | `jobs_store.py` / `workflow/store.py` | SQLite 持久化可保留；目前不是 versioned Run Store/replay/migration contract。 |
| REFACTOR | `application_service.py` / `mcp_tools.py` | preview + approval 為有用安全基礎；需成為 Tool Execution Service，補 typed command/event/result。 |
| REFACTOR | `tool_registry.py` | 有工具定義；缺 tool version、風險、output/retry/timeout/persistent-worker metadata。 |
| REFACTOR | `workflow/*`、`workflow_server.py`、`workflow_editor.html` | 有 workflow DAG/API/UI；缺 compiler→ExecutionPlan、resume integrity、queue、state contracts。 |
| （已移除） | ~~`real_flow_gui*.py`、`gui_*.py`~~ | tkinter GUI 已於 D-ROADMAP-01（2026-11-04）全數移除；正式介面為網頁測控台（`gui-redesign/`）。 |
| WRAP | `real_flow_cli.py` | 可作 command-line presentation adapter；改由 Application Orchestrator 驅動。 |
| REFACTOR | `arcmap_mcp_server/*` | MCP diagnostics 與 ArcMap launch 經驗可留；公開 raw execution 與 code generation 違反 v2.5 hard rule。 |
| REPLACE | `contracts.py` | 現有 dataclass 是良好起點，但缺 Project、Command、Query、Event、Run、Map 全套 versioned contracts。 |
| UNKNOWN | `arcpy_pro_*` | 單元測試存在，無本輪 real-machine verification。 |
| UNKNOWN | packaging (`build_exe.ps1`, `validate_*`, `deployment_snapshot.py`) | 有 scripts/tests，但沒有乾淨機、EXE ArcMap workflow 或 native inventory 證據。 |
| UNKNOWN | LLM client / provider | 有 OpenAI-compatible client；未有 v2.5 Provider Capability Profile、data minimization 或 Local Only evidence。 |
| UNKNOWN | logging/audit/diagnostics | 多個 logger/diagnostics 實作；尚未統一 diagnostic reproduction manifest 與資料分類。 |

## 入口與執行路徑

- GUI：網頁測控台（`gui-redesign/`）；原 tkinter（`real_flow_gui*.py` / `gui_*.py`）已移除（D-ROADMAP-01）。
- CLI：`real_flow_cli.py`。
- Workflow UI/API：`workflow_editor.html` + `workflow_server.py`（Flask）。
- MCP：`arcmap_mcp_server/server.py`（FastMCP stdio）。
- ArcGIS：主程序透過 `engine_router.py` 偵測 runtime；ArcMap 以 subprocess bridge 執行；Pro adapter 仍有直接 `arcpy` import 的 adapter module。

## v2.5 第二輪複核補充（2026-10-13，讀碼 + 真機）

| 分類 | 元件／範圍 | 稽核結果 |
|---|---|---|
| UNKNOWN→KEEP | ArcMap 10.4.1 真機環境 | 已確認可用：Desktop 10.4.1（BuildNumber 5686）＋ ArcGIS Python 2.7.14 32-bit；`CheckProduct` ArcInfo/ArcEditor/ArcView 皆 Available；`detect_environment()` 真機回報 `adapter_used=arcpy_legacy`。 |
| UNKNOWN | ArcGIS Pro | 真機確認**未安裝**（`C:\Program Files\ArcGIS\Pro` 不存在）；Pro adapter 維持不得宣稱生產支援。 |
| KEEP | `arcmap_buffer_worker.py` | Py2.7 白名單 Buffer worker；KF-013（中文路徑 `UnicodeEncodeError`，Buffer 成功但 worker exit 1）已修復並真機驗證。 |
| P0 | `src/arcgis_automation/` v2.5 契約層 | 已實作但**零接線**進產品（KF-012）：`composition_root.py` / `real_flow_cli.py` / `gui_*` 完全不引用；產品仍走舊 `MCPTools` / `JobsStore` 路徑。 |
| P0 | 版本控制 | 18 個 `src/arcgis_automation/*.py` 與 20+ `tests/*.py` 未被 git 追蹤（KF-008），包含全部 v2.5 新模組。 |
| REFACTOR | `tests/test_file_size_limit.py` | 掃描範圍（`PROJECT_ROOT.rglob("*.py")`，整個專案根）超出 ARCH.md §11 文字範圍（KF-011）；D-010 決定不豁免、先解決範圍不一致。 |
| 違規 | GUI hard rule 11 | 出處 `deliverables/gstack/designer-gui-audit-2026-10-12.md`：`gui_widgets.py:21-40` `_StructuredLog` 解析 log 當狀態；`gui_handlers.py:20-27` 直接呼叫 `detect_environment()`；`gui_workflow.py:124-134` 與 `workflow_server.py:138-162` GUI 兼任 Orchestrator。 |

## 入口與執行路徑現況補充

- v2.5 契約層唯一執行入口為 `execution_service.accept()`（目前只接受 `buffer`），**尚未被任何 presentation 層呼叫**。
- 產品實際入口為 `real_flow_cli.py` / `workflow_server.py` / `arcmap_mcp_server/server.py`（網頁測控台走 `gui-redesign/bridge`）。

