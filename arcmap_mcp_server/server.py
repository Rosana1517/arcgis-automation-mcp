# -*- coding: utf-8 -*-
"""ArcMap MCP Server：FastMCP 入口，定義所有可呼叫的 ArcGIS tool。

設計理念：
- ping / health_check / doctor 讓 AI 先確認鏈路正常（參考 Sangwxx 做法）
- detect_arcmap_environment：列出發現到的 ArcMap Python 直譯器
- read_state / propose_change / confirm_commit：對齊現有 arcgis_automation API
- run_workflow：執行版本化工作流並保存 agent audit
- list_layers_detailed：列出圖層完整資訊（含資料來源、欄位）
環境探測直接 import 共用 engine_router；ArcPy 只透過白名單 tool/workflow 執行。
"""
from __future__ import annotations
import os
import sys
from pathlib import Path
from typing import Any

# 把本專案 src/ 加進 PYTHONPATH，讓本模組能 import engine_router
_PROJECT_ROOT = Path(__file__).parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))
if not __package__:
    # 支援既有 MCP client 以「python path\\server.py」啟動；否則相對 import
    # 會在載入 FastMCP 前直接失敗，訊息看起來像 MCP server 不存在。
    __package__ = "arcmap_mcp_server"
if str(_PROJECT_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT / "src"))

# 工作區根（ARCGIS_WORKSPACE_ROOT）行程內備援（app 不傳 .mcp.json 的 env、
# 崩潰重生又用快取舊命令，故自備；細節見 env_bootstrap）。須在 import 任何讀取
# 工作區政策的模組前完成。
from arcmap_mcp_server.env_bootstrap import apply_qgis_root_fallback, apply_workspace_root_fallback  # noqa: E402,E501

apply_workspace_root_fallback(_PROJECT_ROOT)
apply_qgis_root_fallback(_PROJECT_ROOT)  # 雙棲：自備 ARCGIS_QGIS_ROOT（qgis_root.txt）

from arcgis_automation.engine_router import AdapterNotFoundError, detect_environment  # noqa: E402
from .workflow_tool import run_workflow as _run_workflow  # noqa: E402

from . import scripts  # noqa: E402
from .runner import SERVER_NAME, ArcGISExecutionResult, run_in_arcmap  # noqa: E402
from .server_doctor import run_doctor  # noqa: E402
from .audit_logger import get_logger  # noqa: E402
from .xy_table_prep import prepare_change_spec as _prepare_change_spec  # noqa: E402

_AUDIT = get_logger()

try:
    from mcp.server.fastmcp import FastMCP  # type: ignore
except ImportError:  # pragma: no cover
    FastMCP = None  # type: ignore[assignment]

if FastMCP is None:
    raise ImportError(
        "arcmap_mcp_server 需要 mcp 套件。請執行：pip install mcp[cli]>=1.9.4"
    )

mcp = FastMCP(
    name=SERVER_NAME,
    instructions=(
        "橋接 AI Agent 與本機 ArcMap（.mxd 檔）。"
        "ArcPy 邏輯統一透過 ArcMap 自帶 Python 子行程執行，"
        "不直接在 MCP 進程裡 import arcpy。"
    ),
    json_response=True,
)

_last_python_exe: str | None = None

def _get_or_detect_python() -> str:
    """回傳偵測到的 ArcMap python.exe 路徑，快取以避免每次都掃描。"""
    global _last_python_exe
    if _last_python_exe is not None:
        return _last_python_exe
    try:
        env = detect_environment()
        _last_python_exe = env.python_exe
    except AdapterNotFoundError as exc:
        raise RuntimeError(str(exc)) from exc
    return _last_python_exe


def _run(
    code: str, *, timeout_seconds: int = 60, workspace: str | None = None
) -> ArcGISExecutionResult:
    """在 ArcMap Python 裡執行 code，包裝成 FastMCP 友好的格式。"""
    python_exe = _get_or_detect_python()
    return run_in_arcmap(
        code, python_exe=python_exe, timeout_seconds=timeout_seconds, workspace=workspace)


def _file_not_found(project_path: str) -> dict[str, Any]:
    """四個 tool 入口共用的「找不到 .mxd」回應（原本同一行被複製了四次）。"""
    return {
        "status": "error",
        "error": {
            "type": "FileNotFoundError",
            "message": "找不到檔案：{}".format(project_path),
        },
    }


# KF-023：MCP tool 鏈的工作區邊界（SA-01/D-018 政策延伸到模板 codegen 路徑）。
# 實作拆到 server_boundary.py 維持本檔 300 行上限；policy 邏輯唯一來源是
# arcgis_automation.workspace_paths。
from .server_boundary import guard_workspace_boundary as _guard_workspace_boundary  # noqa: E402
from . import qgis_route  # noqa: E402 -- 雙棲 Phase 3b：.qgs 專案分流到 QgisAdapter


def _tool_result(result: ArcGISExecutionResult) -> dict[str, Any]:
    out = result.to_dict()
    # 為了 MCP 友好，把 data 攤平到 top-level（若 data 是 dict）
    if isinstance(out.get("data"), dict):
        out.update(out.pop("data"))
    return out


@mcp.tool()
def ping() -> dict[str, Any]:
    """確認 MCP server 本身是否 reachable。最快、最輕量。"""
    return {"status": "ok", "server": SERVER_NAME}

@mcp.tool()
def health_check() -> dict[str, Any]:
    """檢查 ArcMap Python 是否能正常 import arcpy，回傳產品版本與授權狀態。"""
    try:
        result = _run(scripts.build_arcpy_health_code(), timeout_seconds=30)
    except RuntimeError as exc:
        return {"status": "error", "message": str(exc)}
    return _tool_result(result)

@mcp.tool()
def doctor() -> dict[str, Any]:
    """執行完整健康檢查，包含環境探測、arcpy 可用性、建議事項。"""
    return run_doctor(SERVER_NAME, _run, detect_environment)

@mcp.tool()
def detect_arcmap_environment() -> dict[str, Any]:
    """列出本機偵測到的所有 ArcMap/ArcGIS Pro Python 直譯器及各自狀態。"""
    from arcgis_automation.engine_router import (  # noqa: E402
        _discover_python_candidates,
        _probe,
    )

    candidates = _discover_python_candidates()
    results = []
    for exe in candidates:
        probe = _probe(exe)
        exists = os.path.isfile(exe)
        results.append({
            "python_exe": exe,
            "exists": exists,
            "probe_result": probe or "not_reachable",
        })
    return {
        "candidates": results,
        "count": len(candidates),
    }

@mcp.tool()
def read_state(project_path: str) -> dict[str, Any]:
    """讀取 .mxd 檔案的目前狀態（圖層清單、Data Frame 清單）。"""
    boundary = _guard_workspace_boundary(project_path=project_path)
    if boundary:
        return boundary
    if qgis_route.is_qgis_project(project_path):
        return qgis_route.read_state(project_path)
    if not os.path.isfile(project_path):
        return _file_not_found(project_path)
    result = _run(scripts.build_read_state_code(project_path), timeout_seconds=30)
    if result.status == "error":
        return _tool_result(result)
    return _tool_result(result)


@mcp.tool()
def list_layers_detailed(
    project_path: str,
    include_fields: bool = False,
) -> dict[str, Any]:
    """列出 .mxd 中所有圖層的詳細資訊（含資料來源、欄位）。"""
    boundary = _guard_workspace_boundary(project_path=project_path)
    if boundary:
        return boundary
    if not os.path.isfile(project_path):
        return _file_not_found(project_path)
    result = _run(
        scripts.build_list_layers_detailed_code(project_path, include_fields),
        timeout_seconds=60,
    )
    return _tool_result(result)


@mcp.tool()
def propose_change(
    project_path: str,
    change_spec: dict[str, Any],
    preview_path: str | None = None,
) -> dict[str, Any]:
    """提出一項變更（不實際寫入 .mxd），回傳 diff_summary 與 preview_path。

    change_spec 格式：
      {"action": "add_layer", "data_path": "path/to/layer.lyr"}
      {"action": "add_xy_table", "table_path": "...", "x_field": "...", "y_field": "..."}
      {"action": "set_symbology", "layer": "name", "params": {"symbology_layer_file": "..."}}
      {"action": "set_label", "layer": "name", "params": {"size": 10, "color": [0,0,0]}}
      {"action": "export_layout", "output_path": "path/to/output.png"}
    """
    boundary = _guard_workspace_boundary(project_path=project_path,
                                         change_spec=change_spec,
                                         preview_path=preview_path)
    if boundary:
        return boundary
    if qgis_route.is_qgis_project(project_path):
        return qgis_route.propose_change(project_path, change_spec, preview_path)
    if not os.path.isfile(project_path):
        return _file_not_found(project_path)
    _AUDIT.info(
        "propose_change | project_path=%s | change_spec=%s | preview_path=%s",
        project_path, change_spec, preview_path,
    )
    propose_spec = dict(change_spec)
    propose_spec["_mxd_path"] = project_path
    # KF-027：模板鏈的 ArcMap Py2.7 讀不了 OOXML，.xlsx 先在 Py3 端轉成
    # 與 workbook 同目錄的 CSV（propose/commit 算出同一路徑，可重複）。
    propose_spec = _prepare_change_spec(propose_spec)
    code = scripts.build_propose_change_code(propose_spec, preview_path or "")
    result = _run(code, timeout_seconds=60)
    status = result.status
    _AUDIT.info("propose_change | status=%s", status)
    return _tool_result(result)


@mcp.tool()
def confirm_commit(
    project_path: str,
    change_spec: dict[str, Any],
    dry_run: bool = False,
) -> dict[str, Any]:
    """將 propose_change 提出的變更實際寫入 .mxd（會備份為 .mxd.bak）。

    dry_run 參數：
      - False（預設）：執行所有驗證後，將變更實際寫入 .mxd 檔案。
      - True：執行所有驗證邏輯（包含 ArcPy 操作），但不寫入 .mxd；回傳
        {status: "dry_run", preview: {…}, commit_required_operations: […]}.
        適用於 AI 在呼叫前再次確認「這份變更是否正確」。
    """
    boundary = _guard_workspace_boundary(project_path=project_path,
                                         change_spec=change_spec)
    if boundary:
        return boundary
    if qgis_route.is_qgis_project(project_path):
        return qgis_route.confirm_commit(project_path, change_spec, dry_run=dry_run)
    if not os.path.isfile(project_path):
        return _file_not_found(project_path)
    _AUDIT.info(
        "confirm_commit | project_path=%s | change_spec=%s | dry_run=%s",
        project_path, change_spec, dry_run,
    )
    commit_spec = dict(change_spec)
    commit_spec["_mxd_path"] = project_path
    # KF-027：同 propose_change——.xlsx 先轉 CSV，兩次呼叫結果一致。
    commit_spec = _prepare_change_spec(commit_spec)
    code = scripts.build_confirm_commit_code(commit_spec, dry_run=dry_run)
    if dry_run:
        result = _run(code, timeout_seconds=60)
        if result.status == "success" and isinstance(result.data, dict):
            status_val = result.data.get("status", "dry_run")
            if status_val == "dry_run":
                preview = result.data.get("preview", {})
                ops = result.data.get("commit_required_operations", [])
                return {
                    "status": "dry_run",
                    "preview": preview,
                    "commit_required_operations": ops,
                }
        return _tool_result(result)
    result = _run(code, timeout_seconds=60)
    status = result.status
    _AUDIT.info("confirm_commit | status=%s", status)
    return _tool_result(result)


@mcp.tool()
def run_workflow(
    project_path: str,
    workflow: dict[str, Any],
) -> dict[str, Any]:
    """執行工作流；每個 agent node 的決策會綁定到回傳的 job_id。"""
    # KF-023：入口先擋 project_path（node 參數的路徑由 workflow→adapter 鏈
    # 的 _ensure_change_spec_paths 檢查，兩層互補）
    boundary = _guard_workspace_boundary(project_path=project_path)
    if boundary:
        return boundary
    return _run_workflow(project_path, workflow)

def main() -> None:
    """CLI 入口：由 pyproject.toml 的 scripts 區段呼叫。"""
    mcp.run()
if __name__ == "__main__": main()
