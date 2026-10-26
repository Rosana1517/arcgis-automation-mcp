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

from arcmap_mcp_server.runner_template import _build_runner_script  # noqa: F401 -- 重匯出：測試與呼叫端一律從 runner 取用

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
    # mkdtemp 原子建立唯一目錄：舊寫法用 getpid()+秒級時間戳，同一秒內的
    # 並發呼叫會互相摧毀對方的暫存目錄（KF-020：teardown rmtree 誤刪同秒目錄）
    temp_dir = Path(tempfile.mkdtemp(prefix="arcmap-mcp-", dir=str(temp_root)))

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
        #
        # 用 Popen 而非 subprocess.run：超時後必須調用 process.kill() 終止子行程，
        # 避免 ArcMap Python 進程殘留佔用系統資源。subprocess.run 在 TimeoutExpired
        # 時不會自動 kill，需要自行處理。
        try:
            process = subprocess.Popen(  # noqa: S603
                [python_exe, str(runner_path), str(payload_path), str(result_path)],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                stdin=subprocess.DEVNULL,
                cwd=str(temp_dir),
                env=env,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except OSError as exc:
            result_payload = {
                "status": "error",
                "stdout": "",
                "stderr": str(exc),
                "data": None,
                "error": {
                    "type": "SubprocessLaunchError",
                    "message": "ArcMap Python 子程序無法啟動：%s" % exc,
                },
            }
            hint = _build_hint(result_payload["stderr"], result_payload["error"])
            return ArcGISExecutionResult(
                status="error",
                exit_code=-1,
                python_exe=os.path.realpath(python_exe),
                stdout="",
                stderr=result_payload["stderr"],
                data=None,
                error=result_payload["error"],
                hint=hint or "請確認 ArcGIS Desktop 10.4 Python 的 DLL、PATH 與授權安裝完整。",
            )
        try:
            stdout, stderr = process.communicate(timeout=timeout_seconds)
            exit_code = process.returncode
        except subprocess.TimeoutExpired:
            process.kill()
            stdout, stderr = process.communicate()
            exit_code = -1
            result_payload = {
                "status": "error",
                "stdout": "",
                "stderr": "ArcMap Python 子行程超時（%d 秒），已被終止。" % timeout_seconds,
                "data": None,
                "error": {"type": "TimeoutError", "message": "ArcMap Python 子行程超時（%d 秒）" % timeout_seconds},
            }
        else:
            if result_path.exists():
                # 2026-10-15：子行程若在寫結果前崩潰（例如 Py2 json.dumps 對
                # 含中文路徑的 traceback 拋 UnicodeDecodeError），結果檔會是
                # 空檔——json.loads 會拋 JSONDecodeError 並穿透整個 tool，
                # 使用者只看到 "Expecting value"。這裡轉成結構化錯誤，保留
                # 子行程的 stderr 供診斷（根因已在 runner_template 修掉）。
                try:
                    result_payload = json.loads(result_path.read_text(encoding="utf-8"))
                except (ValueError, OSError) as exc:
                    result_payload = {
                        "status": "error",
                        "stdout": stdout,
                        "stderr": stderr,
                        "data": None,
                        "error": {
                            "type": "RunnerResultUnreadable",
                            "message": "ArcMap 子行程結果檔無法解析：%s: %s"
                                       % (type(exc).__name__, exc),
                        },
                    }
            else:
                result_payload = {
                    "status": "error",
                    "stdout": stdout,
                    "stderr": stderr,
                    "data": None,
                    "error": {
                        "type": "RunnerExecutionError",
                        "message": "ArcMap Python 子行程未產生結果檔",
                    },
                }

        hint = _build_hint(result_payload.get("stderr", ""), result_payload.get("error"))
        return ArcGISExecutionResult(
            status=result_payload.get("status", "error"),
            exit_code=exit_code,
            python_exe=os.path.realpath(python_exe),
            stdout=result_payload.get("stdout", stdout or ""),
            stderr=result_payload.get("stderr", stderr or ""),
            data=result_payload.get("data"),
            error=result_payload.get("error"),
            hint=hint,
        )

    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def _build_arcmap_subprocess_env(workspace: str | None = None) -> dict[str, str]:
    """建立乾淨的 subprocess 環境變數，避免 TRAE sandbox / 虛擬環境污染，
    並移除認證相關變數防止洩漏至 ArcMap Python 子進程。"""
    drop_keys = {
        "PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV", "__PYVENV_LAUNCHER__",
        # 認證與金鑰（與 _worker_env 黑名單一致，防止 ArcMap subprocess 讀取）
        "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN",
        "AZURE_CLIENT_SECRET", "AZURE_TENANT_ID", "AZURE_CLIENT_ID",
        "AZURE_OPENAI_KEY", "AZURE_OPENAI_ENDPOINT",
        "GITHUB_TOKEN", "GH_TOKEN", "GITLAB_TOKEN",
        "npm_config_token", "NPM_TOKEN",
        "AUTH_PASSWORD", "password",
        "MYSQL_ROOT_PASSWORD", "POSTGRES_PASSWORD", "MONGO_INITDB_ROOT_PASSWORD",
        "SECRET_KEY", "DJANGO_SECRET_KEY",
        "JWT_SECRET", "SIGNING_KEY", "ENCRYPTION_KEY",
        "SLACK_BOT_TOKEN", "SLACK_USER_TOKEN",
        "DISCORD_TOKEN", "DISCORD_BOT_TOKEN",
        "TWITTER_API_KEY", "TWITTER_API_SECRET",
        "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GOOGLE_API_KEY",
        "LLM_API_KEY", "LLM_BASE_URL", "OPENAI_BASE_URL",
    }
    # KF-023/M-1b：專案自己的授權 secret 路徑（licensing.py 的
    # ARCGIS_LICENSE_SECRET_PATH 等）不在上方逐條名單裡，改以樣式攔截——
    # 任何含 SECRET / TOKEN / LICENSE 的金鑰類變數一律不傳給 ArcMap
    # 子進程，避免逐條名單再次漏掉未來新增的變數。
    drop_fragments = ("SECRET", "TOKEN", "LICENSE")
    drop_prefixes = ("TRAE_", "UV_",)
    env = dict(os.environ)
    for key in list(env):
        upper = key.upper()
        if (key in drop_keys
                or any(key.startswith(p) for p in drop_prefixes)
                or any(fragment in upper for fragment in drop_fragments)):
            env.pop(key, None)
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env["ARCGIS_MCP_SUBPROCESS"] = "1"
    arcgis_paths = [
        r"C:\Program Files (x86)\ArcGIS\Desktop10.4\bin",
        r"C:\Python27\ArcGIS10.4",
    ]
    existing_paths = [path for path in arcgis_paths if os.path.isdir(path)]
    if existing_paths:
        env["PATH"] = os.pathsep.join(existing_paths + [env.get("PATH", "")])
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
