# -*- coding: utf-8 -*-
"""ArcMap MCP Server：FastMCP 入口，定義所有可呼叫的 ArcGIS tool。

設計理念：
- ping / health_check / doctor 讓 AI 先確認鏈路正常（參考 Sangwxx 做法）
- detect_arcmap_environment：列出發現到的 ArcMap Python 直譯器
- read_state / propose_change / confirm_commit：對齊現有 arcgis_automation API
- list_layers_detailed：列出圖層完整資訊（含資料來源、欄位）
- execute_raw_arcpy：讓 AI 自由編寫 ArcPy 腳本（需使用者確認）

環境探測直接 import 共用 engine_router；ArcPy 執行走 runner.py 的 code-injection。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

# 把本專案 src/ 加進 PYTHONPATH，讓本模組能 import engine_router
_PROJECT_ROOT = Path(__file__).parent.parent
if str(_PROJECT_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT / "src"))

from arcgis_automation.engine_router import AdapterNotFoundError, detect_environment  # noqa: E402

from . import scripts  # noqa: E402
from .runner import SERVER_NAME, ArcGISExecutionResult, run_in_arcmap  # noqa: E402
from .server_doctor import run_doctor  # noqa: E402
from .audit_logger import get_logger  # noqa: E402

_AUDIT = get_logger()

# ── MCP 實例 ──────────────────────────────────────────────────────────────────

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


# ── 內部 helper ───────────────────────────────────────────────────────────────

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


def _tool_result(result: ArcGISExecutionResult) -> dict[str, Any]:
    out = result.to_dict()
    # 為了 MCP 友好，把 data 攤平到 top-level（若 data 是 dict）
    if isinstance(out.get("data"), dict):
        out.update(out.pop("data"))
    return out


# ── ping ──────────────────────────────────────────────────────────────────────

@mcp.tool()
def ping() -> dict[str, Any]:
    """確認 MCP server 本身是否 reachable。最快、最輕量。"""
    return {"status": "ok", "server": SERVER_NAME}


# ── health_check ──────────────────────────────────────────────────────────────

@mcp.tool()
def health_check() -> dict[str, Any]:
    """檢查 ArcMap Python 是否能正常 import arcpy，回傳產品版本與授權狀態。"""
    try:
        result = _run(scripts.build_arcpy_health_code(), timeout_seconds=30)
    except RuntimeError as exc:
        return {"status": "error", "message": str(exc)}
    return _tool_result(result)


# ── doctor ────────────────────────────────────────────────────────────────────

@mcp.tool()
def doctor() -> dict[str, Any]:
    """執行完整健康檢查，包含環境探測、arcpy 可用性、建議事項。"""
    return run_doctor(SERVER_NAME, _run, detect_environment)


# ── detect_arcmap_environment ─────────────────────────────────────────────────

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


# ── read_state ────────────────────────────────────────────────────────────────

@mcp.tool()
def read_state(project_path: str) -> dict[str, Any]:
    """讀取 .mxd 檔案的目前狀態（圖層清單、Data Frame 清單）。"""
    if not os.path.isfile(project_path):
        return _file_not_found(project_path)
    result = _run(scripts.build_read_state_code(project_path), timeout_seconds=30)
    if result.status == "error":
        return _tool_result(result)
    return _tool_result(result)


# ── list_layers_detailed ──────────────────────────────────────────────────────

@mcp.tool()
def list_layers_detailed(
    project_path: str,
    include_fields: bool = False,
) -> dict[str, Any]:
    """列出 .mxd 中所有圖層的詳細資訊（含資料來源、欄位）。"""
    if not os.path.isfile(project_path):
        return _file_not_found(project_path)
    result = _run(
        scripts.build_list_layers_detailed_code(project_path, include_fields),
        timeout_seconds=60,
    )
    return _tool_result(result)


# ── propose_change ────────────────────────────────────────────────────────────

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
    if not os.path.isfile(project_path):
        return _file_not_found(project_path)
    _AUDIT.info(
        "propose_change | project_path=%s | change_spec=%s | preview_path=%s",
        project_path, change_spec, preview_path,
    )
    code = scripts.build_propose_change_code(change_spec, preview_path or "")
    result = _run(code, timeout_seconds=60)
    status = result.status
    _AUDIT.info("propose_change | status=%s", status)
    return _tool_result(result)


# ── confirm_commit ────────────────────────────────────────────────────────────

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
    if not os.path.isfile(project_path):
        return _file_not_found(project_path)
    _AUDIT.info(
        "confirm_commit | project_path=%s | change_spec=%s | dry_run=%s",
        project_path, change_spec, dry_run,
    )
    commit_spec = dict(change_spec)
    commit_spec["_mxd_path"] = project_path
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


# ── execute_raw_arcpy（進階）─────────────────────────────────────────────────

@mcp.tool()
def execute_raw_arcpy(
    code: str,
    description: str = "",
) -> dict[str, Any]:
    """自由執行一段 ArcPy 腳本（進階工具，需謹慎使用）。

    適合一次性分析、除錯、或在現有工具無法滿足時執行特殊邏輯。
    所有 arcpy 物件在 namespace 裡都可直接使用（arcpy 已自動匯入）。
    若想回傳結果，請呼叫 set_result(your_value)。
    """
    if not code.strip():
        return {"status": "error", "error": {"type": "ValueError", "message": "code 不能為空"}}
    result = _run(code, timeout_seconds=120)
    return _tool_result(result)


# ── 主函式 ────────────────────────────────────────────────────────────────────

def main() -> None:
    """CLI 入口：由 pyproject.toml 的 scripts 區段呼叫。"""
    mcp.run()


if __name__ == "__main__":
    main()
