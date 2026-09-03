"""跨行程橋接：從 Python 3 呼叫跑在 Python 2.7 裡的 ArcMapLegacyAdapter。

補上已知問題 #2。實作 GISAdapter Protocol，但每個方法內部都是 subprocess 呼叫
Python 2.7 直譯器執行 legacy_bridge_worker.py，輸入輸出走 JSON，強制帶 timeout——
這是刻意的設計，不是事後補丁：`add_layer` 這類操作曾在真機上無限期卡死過
（見 arcpy_legacy_adapter.py 的診斷記錄），跨行程呼叫不能沒有逾時保底。
"""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any

from arcgis_automation.adapters.arcpy_adapter_utils import MissingSeedProjectError

_WORKER_SCRIPT = Path(__file__).resolve().parent.parent / "legacy_bridge_worker.py"
_SRC_DIR = Path(__file__).resolve().parent.parent.parent

DEFAULT_TIMEOUT_SECONDS = 60


class BridgeTimeoutError(Exception):
    """Python 2.7 worker 逾時未回應。

    不代表 arcpy 動作失敗，但也不能假設它成功——呼叫端必須視為不確定狀態，
    不能自動重試（重試 add_layer 這類非幂等操作可能造成重複套用）。
    """


class BridgeError(Exception):
    """Python 2.7 worker 端拋出的例外，已轉換成這邊的例外重新拋出。"""


class ArcMapLegacyBridgeAdapter:
    """實作 adapters.protocol.GISAdapter，透過跨行程橋接呼叫真正的 Legacy Adapter。"""

    def __init__(
        self,
        python27_exe: str,
        timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
    ) -> None:
        self._python27_exe = python27_exe
        self._timeout_seconds = timeout_seconds

    def read_state(self, project_path: str) -> dict[str, Any]:
        return self._call("read_state", {"project_path": project_path})

    def propose_change(
        self, project_path: str, change_spec: dict[str, Any], preview_path: str
    ) -> dict[str, Any]:
        return self._call(
            "propose_change",
            {
                "project_path": project_path,
                "change_spec": change_spec,
                "preview_path": preview_path,
            },
        )

    def confirm_commit(self, project_path: str, change_spec: dict[str, Any]) -> dict[str, Any]:
        return self._call(
            "confirm_commit", {"project_path": project_path, "change_spec": change_spec}
        )

    def _call(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        request: dict[str, Any] = {"method": method}
        request.update(params)

        try:
            completed = subprocess.run(
                [self._python27_exe, str(_WORKER_SCRIPT)],
                input=json.dumps(request),
                capture_output=True,
                text=True,
                timeout=self._timeout_seconds,
                env=self._worker_env(),
            )
        except subprocess.TimeoutExpired:
            raise BridgeTimeoutError(
                f"Legacy worker 在 {self._timeout_seconds} 秒內沒有回應（method={method}）"
                "——不確定 arcpy 那邊實際發生了什麼，不能自動重試。"
            )

        output = completed.stdout.strip()
        if not output:
            raise BridgeError(
                f"Legacy worker 沒有輸出任何結果（method={method}）。stderr: {completed.stderr}"
            )

        # 只取最後一行——中間如果 arcpy 印了雜訊到 stdout，不會污染 JSON 解析。
        response = json.loads(output.splitlines()[-1])
        if not response["ok"]:
            # MissingSeedProjectError 只從 worker 帶回最基本的 seed_path 欄位
            # （見 legacy_bridge_worker.py 的說明：Python 2.7 + 中文路徑跨行程
            # 序列化整段訊息不可靠），完整的指引文字在這一端用同一份
            # build_missing_seed_message() 邏輯重新組出來，兩邊訊息保證一致。
            if response["error_type"] == "MissingSeedProjectError":
                raise MissingSeedProjectError(response["seed_path"])
            raise BridgeError(f"{response['error_type']}: {response['error_message']}")
        result: dict[str, Any] = response["result"]
        return result

    def _worker_env(self) -> dict[str, str]:
        env = dict(os.environ)
        env["PYTHONPATH"] = str(_SRC_DIR)
        return env
