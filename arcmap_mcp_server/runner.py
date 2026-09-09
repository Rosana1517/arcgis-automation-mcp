# -*- coding: utf-8 -*-
"""Runner：在 ArcMap Python 子行程裡執行 ArcPy 腳本，回傳結構化結果。

設計對齊 Sangwxx/ArcGIS-Pro-Bridge-MCP-Server 的 arcgis_runtime_utils.py，
但把 subprocess 指向偵測到的 ArcMap python.exe（而非 Pro Python）。
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SERVER_NAME = "ArcGIS ArcMap Bridge MCP Server"
DEFAULT_TIMEOUT_SECONDS = 60


class ArcGISDiscoveryError(RuntimeError):
    """未能發現 ArcMap Python 直譯器。"""


class ArcGISExecutionResult:
    def __init__(
        self,
        status: str,
        exit_code: int,
        python_exe: str,
        stdout: str,
        stderr: str,
        data: Any | None = None,
        error: dict[str, Any] | None = None,
        hint: str | None = None,
    ):
        self.status = status
        self.exit_code = exit_code
        self.python_exe = python_exe
        self.stdout = stdout
        self.stderr = stderr
        self.data = data
        self.error = error
        self.hint = hint

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "exit_code": self.exit_code,
            "python_exe": self.python_exe,
            "stdout": self.stdout,
            "stderr": self.stderr,
            "data": self.data,
            "error": self.error,
            "hint": self.hint,
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        }


def _build_runner_script() -> str:
    """生成在 ArcMap Python 中執行的包裝腳本。

    讀取 payload_path（JSON），執行 code，寫入 result_path（JSON）。
    Python 2/3 相容，不含任何先進特性。
    """
    return r"""
import os, sys, json, io, traceback

payload_path = sys.argv[1]
result_path = sys.argv[2]

payload = json.loads(io.open(payload_path, 'r', encoding='utf-8').read())
# inject unicode_literals so \uXXXX literals (non-ASCII paths) decode as unicode
code = u"from __future__ import unicode_literals\n" + payload['code']

stdout_buf = io.StringIO()
stderr_buf = io.StringIO()
namespace = {
    '__name__': '__main__',
    '__file__': os.path.join(os.path.dirname(payload_path), 'user_code.py'),
    '__arcgis_mcp_result__': None,
}

def set_result(value):
    namespace['__arcgis_mcp_result__'] = value

namespace['set_result'] = set_result

error = None
status = 'success'

try:
    import arcpy  # type: ignore
    namespace['arcpy'] = arcpy
    os.environ['ARCGIS_MCP_WORKSPACE'] = payload.get('workspace', '') or ''
    exec(compile(code, namespace['__file__'], 'exec'), namespace, namespace)
except Exception as exc:  # noqa
    status = 'error'
    # format exc via unicode; builtin str() breaks on Py2.7 unicode error messages
    error = {
        'type': exc.__class__.__name__,
        'message': u"%s" % exc,
        'traceback': traceback.format_exc(),
    }

result = {
    'status': status,
    'stdout': stdout_buf.getvalue(),
    'stderr': stderr_buf.getvalue(),
    'data': namespace.get('__arcgis_mcp_result__'),
    'error': error,
}

out_dir = os.path.dirname(result_path)
if out_dir and not os.path.isdir(out_dir):
    os.makedirs(out_dir)
with open(result_path, 'wb') as f:
    f.write(json.dumps(result, ensure_ascii=False, indent=2, default=str).encode('utf-8'))
sys.exit(0 if status == 'success' else 1)
"""


def run_in_arcmap(
    code: str,
    *,
    python_exe: str,
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
    workspace: str | None = None,
) -> ArcGISExecutionResult:
    """在指定的 ArcMap Python 直譯器裡執行 code，回傳結構化結果。

    工作流程：
    1. 建立臨時工作區
    2. 把 payload（code + workspace）寫成 JSON
    3. 寫入 runner.py 包裝腳本
    4. subprocess 執行：python_exe runner.py payload.json result.json
    5. 讀取 result.json，清理暫存目錄
    """
    temp_root = Path(tempfile.gettempdir())
    temp_dir = temp_root / f"arcmap-mcp-{os.getpid()}-{datetime.now().strftime('%Y%m%d%H%M%S')}"
    temp_dir.mkdir(parents=True, exist_ok=True)

    payload_path = temp_dir / "payload.json"
    result_path = temp_dir / "result.json"
    runner_path = temp_dir / "runner.py"

    try:
        payload = {
            "code": code,
            "workspace": workspace or "",
        }
        payload_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        runner_path.write_text(_build_runner_script(), encoding="utf-8")

        env = _build_arcmap_subprocess_env(workspace=workspace)

        # noqa: S603 — 不經過 shell，argv 是固定的四個元素：python_exe 來自
        # ArcMap 安裝路徑偵測，另外三個是本函式剛建立的暫存檔路徑。使用者提供的
        # code 走 payload.json，不進 argv，所以沒有命令注入面。
        completed = subprocess.run(  # noqa: S603
            [python_exe, str(runner_path), str(payload_path), str(result_path)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            stdin=subprocess.DEVNULL,
            cwd=str(temp_dir),
            env=env,
            timeout=timeout_seconds,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )

        if result_path.exists():
            result_payload = json.loads(result_path.read_text(encoding="utf-8"))
        else:
            result_payload = {
                "status": "error",
                "stdout": completed.stdout,
                "stderr": completed.stderr,
                "data": None,
                "error": {
                    "type": "RunnerExecutionError",
                    "message": "ArcMap Python 子行程未產生結果檔",
                },
            }

        hint = _build_hint(result_payload.get("stderr", ""), result_payload.get("error"))
        return ArcGISExecutionResult(
            status=result_payload.get("status", "error"),
            exit_code=completed.returncode,
            python_exe=os.path.realpath(python_exe),
            stdout=result_payload.get("stdout", ""),
            stderr=result_payload.get("stderr", completed.stderr or ""),
            data=result_payload.get("data"),
            error=result_payload.get("error"),
            hint=hint,
        )

    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def _build_arcmap_subprocess_env(workspace: str | None = None) -> dict[str, str]:
    """建立乾淨的 subprocess 環境變數，避免 TRAE sandbox / 虛擬環境污染。"""
    drop_keys = {"PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV", "__PYVENV_LAUNCHER__"}
    drop_prefixes = ("TRAE_", "UV_",)
    env = dict(os.environ)
    for key in list(env):
        if key in drop_keys or any(key.startswith(p) for p in drop_prefixes):
            env.pop(key, None)
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env["ARCGIS_MCP_SUBPROCESS"] = "1"
    if workspace:
        env["ARCGIS_MCP_WORKSPACE"] = workspace
    return env


def _build_hint(stderr: str, error: dict[str, Any] | None) -> str | None:
    combined = "\n".join(filter(None, [stderr, (error or {}).get("message", "")]))
    lowered = combined.lower()
    if "schema lock" in lowered or "cannot acquire a lock" in lowered:
        return "偵測到 ArcGIS 資料鎖定，請關閉占用該圖層的 ArcMap 或其他程式後重試。"
    if "license" in lowered and "not available" in lowered:
        return "偵測到 ArcGIS 授權問題，請確認 ArcMap 授權狀態正常。"
    if "module not found" in lowered and "arcpy" in lowered:
        return "找不到 arcpy 模組，請確認選中的是 ArcMap 自帶的 Python 直譯器。"
    return None
