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

from arcmap_mcp_server.env_bootstrap import build_arcmap_subprocess_env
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

        env = build_arcmap_subprocess_env(workspace=workspace)

        # noqa: S603 — 不經過 shell，argv 是固定的四個元素：python_exe 來自
        # ArcMap 安裝路徑偵測，另外三個是本函式剛建立的暫存檔路徑。使用者提供的
        # code 走 payload.json，不進 argv，所以沒有命令注入面。
        #
        # 用 Popen 而非 subprocess.run：超時後必須調用 process.kill() 終止子行程，
        # 避免 ArcMap Python 進程殘留佔用系統資源。subprocess.run 在 TimeoutExpired
        # 時不會自動 kill，需要自行處理。
        stdout_path = temp_dir / "stdout.txt"
        stderr_path = temp_dir / "stderr.txt"

        def _read_capture(path: Path) -> str:
            try:
                return path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                return ""

        # 用檔案導向而非 PIPE：ArcMap 開含線上底圖的 mxd 時，arcpy 會生出常駐
        # 孫行程（網路／服務 helper），它們繼承 stdout/stderr 的 PIPE 寫握把且
        # 不釋放——process.communicate() 會一直等 PIPE EOF，即使 runner 腳本早已
        # 跑完、result.json 也已寫好，仍卡到逾時被誤殺（2026-10-26 以 PIPE vs
        # 檔案導向對照實證：同一腳本檔案導向 6.2s 完成、PIPE+communicate 30s 逾時）。
        # 導向檔案後只等子行程本身結束（process.wait），孫行程不再卡住收尾。
        try:
            _out_f = open(str(stdout_path), "w", encoding="utf-8", errors="replace")
            _err_f = open(str(stderr_path), "w", encoding="utf-8", errors="replace")
            try:
                process = subprocess.Popen(  # noqa: S603
                    [python_exe, str(runner_path), str(payload_path), str(result_path)],
                    stdout=_out_f,
                    stderr=_err_f,
                    stdin=subprocess.DEVNULL,
                    cwd=str(temp_dir),
                    env=env,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            finally:
                # 父行程釋放自己手上的寫握把；子／孫行程已各自繼承一份。
                _out_f.close()
                _err_f.close()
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
        # 等「結果」而非等「行程退出」：read_state／buffer 等操作在 ~6s 就把
        # result.json 寫好，但開含線上底圖的 mxd 會讓 arcpy 的直譯器關閉收尾額外
        # 卡約 30s 才真的結束行程（2026-10-26 儀器化實證：result.json 6.0s 寫出
        # status=success 64 圖層，行程 36.0s 才 exit rc=0）。因此輪詢 result.json：
        # 一寫好就讀取回傳，不等行程退出；殘留行程直接 kill 回收，避免把「已成功」
        # 誤報成逾時。真逾時＝到期時 result.json 仍未產生。
        import time as _time

        def _result_ready() -> bool:
            try:
                return result_path.exists() and result_path.stat().st_size > 0
            except OSError:
                return False

        _deadline = _time.monotonic() + timeout_seconds
        while True:
            if _result_ready():
                break
            if process.poll() is not None:
                break  # 行程已退出（成功無結果檔，或崩潰）
            if _time.monotonic() >= _deadline:
                break
            _time.sleep(0.25)

        _timed_out = (not _result_ready()) and process.poll() is None
        if process.poll() is None:
            # 結果已備妥但行程仍在收尾，或真的逾時——兩種都終止以回收資源。
            process.kill()
            try:
                process.wait(timeout=5)
            except Exception:  # noqa: BLE001 -- 回收盡力而為，不可因殘留行程拖住
                pass

        stdout = _read_capture(stdout_path)
        stderr = _read_capture(stderr_path)

        if _timed_out:
            result_payload = {
                "status": "error",
                "stdout": "",
                "stderr": "ArcMap Python 子行程超時（%d 秒），已被終止。" % timeout_seconds,
                "data": None,
                "error": {"type": "TimeoutError", "message": "ArcMap Python 子行程超時（%d 秒）" % timeout_seconds},
            }
        elif result_path.exists():
            # 2026-10-15：子行程若在寫結果前崩潰（例如 Py2 json.dumps 對含中文
            # 路徑的 traceback 拋 UnicodeDecodeError），結果檔會是空檔——json.loads
            # 會拋 JSONDecodeError 並穿透整個 tool，使用者只看到 "Expecting value"。
            # 這裡轉成結構化錯誤，保留子行程的 stderr 供診斷。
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

        _status_val = result_payload.get("status", "error")
        if _timed_out:
            exit_code = -1
        elif _status_val == "success":
            exit_code = 0
        else:
            exit_code = process.returncode if process.returncode is not None else 1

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
