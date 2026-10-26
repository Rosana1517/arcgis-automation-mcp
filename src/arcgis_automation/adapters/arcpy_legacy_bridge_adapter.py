"""跨行程橋接：從 Python 3 呼叫跑在 Python 2.7 裡的 ArcMapLegacyAdapter。

補上已知問題 #2。實作 GISAdapter Protocol，但每個方法內部都是 subprocess 呼叫
Python 2.7 直譯器執行 legacy_bridge_worker.py，輸入輸出走 JSON，強制帶 timeout——
這是刻意的設計，不是事後補丁：`add_layer` 這類操作曾在真機上無限期卡死過
（見 arcpy_legacy_adapter.py 的診斷記錄），跨行程呼叫不能沒有逾時保底。

⚠️ add_xy_table 的 Excel 路徑會在這裡先轉成 CSV（用 Python 3 的 openpyxl），
再送給 Python 2.7 worker。原因：Python 2.7 的 xlrd 讀 .xlsx 會 crash，
ArcPy 內建 Excel ODBC driver 在這台機器上也無法正常使用（even pure ASCII
temp path 也報 ERROR 000732）。轉成 CSV 後 ArcPy MakeXYEventLayer 吃得下。
"""
from __future__ import annotations

import json
import os
import subprocess
import time
from pathlib import Path
from typing import Any

from arcgis_automation.adapters.arcpy_adapter_utils import MissingSeedProjectError
from arcgis_automation.adapters.arcpy_legacy_adapter import (  # noqa: F401 -- 業務邏輯錯誤需原樣傳遞，不被 BridgeError 包覆
    CommitWriteError,
    LayerNotFoundError,
    RasterCalibrateError,
    SpatialReferenceRequiredError,
    UnsupportedActionError,
)
from arcgis_automation.adapters.arcpy_legacy_license_fallback import find_license_file
from arcgis_automation.adapters.arcpy_legacy_bridge_temp import (
    cleanup_change_spec as _cleanup_bridge_temp,
    preprocess_excel_to_csv as _preprocess_excel_to_csv_impl,
)
from arcgis_automation.errors import AdapterError, GeoprocessingError, ProjectNotFoundError

try:
    import openpyxl
except ImportError:
    openpyxl = None

# 只讀 / 冪等方法：授權握手瞬態卡死時可安全退避重試（見 _call 說明）。
# propose_change / confirm_commit 是非冪等 GP 操作，嚴格不重試（避免重複套用）。
_IDEMPOTENT_METHODS = frozenset({"product_info", "read_state"})

_WORKER_SCRIPT = Path(__file__).resolve().parent.parent / "legacy_bridge_worker.py"
_SRC_DIR = Path(__file__).resolve().parent.parent.parent

DEFAULT_TIMEOUT_SECONDS = 60

# 已知業務邏輯錯誤：worker 回傳的 error_type 字串對照回原始例外型別。
# IOError 是 Python 2/3 裡「檔案不存在」的通用基底類別（arcpy_legacy_data_sources 用它報資料找不到），分類成 ProjectNotFoundError（SEV4）不被 BridgeError（SEV3）吞掉。
# arcpy.ExecuteError 是 GP 工具執行失敗時的專屬例外（ERROR 000xxx），分類成 GeoprocessingError（SEV2）。
KNOWN_ERRORS: dict[str, type] = {
    "SpatialReferenceRequiredError": SpatialReferenceRequiredError,
    "LayerNotFoundError": LayerNotFoundError,
    "UnsupportedActionError": UnsupportedActionError,
    "RasterCalibrateError": RasterCalibrateError,
    "IOError": ProjectNotFoundError,
    "CommitWriteError": ProjectNotFoundError,
    "GeoprocessingError": GeoprocessingError,
}


class BridgeTimeoutError(AdapterError):
    """Python 2.7 worker 逾時未回應，且（對冪等方法）已用盡所有退避重試。

    不代表 arcpy 動作失敗，但也不能假設它成功——呼叫端必須視為不確定狀態。
    注意：冪等方法（product_info / read_state）會自動退避重試，因此本例外只會
    在「重試全部失敗」後拋出；非冪等方法（propose_change / confirm_commit）
    不重試，首次逾時即拋出。兩者都不應由呼叫端自動重試。
    """


class BridgeError(AdapterError):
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
        try:
            result = self._call(
                "propose_change",
                {
                    "project_path": project_path,
                    "change_spec": change_spec,
                    "preview_path": preview_path,
                },
            )
        except Exception:
            # propose 失敗時沒有可供 confirm_commit 使用的 pending change，
            # 因此這次預處理建立的 CSV 不應殘留在磁碟上。
            self.cleanup_change_spec(change_spec)
            raise

        if result.get("unsupported_options") or not result.get("success", True):
            self.cleanup_change_spec(change_spec)
        return result

    def confirm_commit(
        self, project_path: str, change_spec: dict[str, Any], dry_run: bool = False
    ) -> dict[str, Any]:
        try:
            result = self._call(
                "confirm_commit",
                {
                    "project_path": project_path,
                    "change_spec": change_spec,
                    "dry_run": dry_run,
                },
            )
        except BridgeTimeoutError:
            # timeout 代表 worker 端狀態不確定；保留暫存檔與 pending change，
            # 讓上層可以依既有的「不可自動重試」策略人工處理。
            raise
        except Exception:
            self.cleanup_change_spec(change_spec)
            raise
        else:
            # 不論 worker 回報成功或明確失敗，confirm 已經是這筆 pending
            # change 的終點；MCPTools 會同步清除 pending，這裡清除暫存 CSV。
            self.cleanup_change_spec(change_spec)
            return result

    def product_info(self) -> str:
        """呼叫 Python 2.7 worker 的 product_info，回傳 arcpy.ProductInfo() 字串。

        用於 GP 健康檢查：在正式流程之前先打一個輕量探針，確認 bridge 通路可以
        正常運作、不卡在授權握手層級。授權正常的機器這個呼叫毫秒級完成；授權
        未啟用的機器會卡死，透過 timeout 轉成 BridgeTimeoutError，由 caller
        進一步包裝成 GPHealthCheckError。
        """
        response = self._call("product_info", {})
        return str(response.get("product_info", ""))

    def preprocess_change_spec(self, change_spec: dict[str, Any]) -> dict[str, Any]:
        """把 add_xy_table 的 Excel 路徑（含 \\SheetN$ 分頁語法）轉成 CSV 路徑。

        此方法在 MCPTools.propose_change 裡會被提前呼叫（在 adapter.propose_change
        與 store.set_pending_change 之前），確保預處理後的 CSV 路徑同時用於：
        1. 送給 Python 2.7 worker 執行 propose_change
        2. 存入 pending_changes 讓 confirm_commit 拿到同樣的 CSV 路徑。
        """
        return self._preprocess_excel_to_csv(change_spec)

    @staticmethod
    def cleanup_change_spec(change_spec: dict[str, Any]) -> None:
        """清除這個 bridge 預處理建立的暫存資料夾。

        只接受本 adapter 寫入的 metadata，且再次確認資料夾位於系統暫存目錄、
        名稱符合本 adapter 的 prefix；一般 CSV、Excel 與其他 bridge action
        不會被這個清理流程碰到。方法刻意做成 idempotent，方便 MCPTools 在
        adapter 自己清理後再做一次交易層清理。
        """
        _cleanup_bridge_temp(change_spec)

    @staticmethod
    def _retry_backoff_seconds() -> float:
        """冪等方法逾時重試的退避秒數（預設 2.0，指數遞增：2, 4, 8…）。

        可經環境變數 ARCGIS_BRIDGE_RETRY_BACKOFF_SECONDS 調整；
        設 0 表示不等待（測試或極低延遲場景用）。
        """
        raw = os.environ.get("ARCGIS_BRIDGE_RETRY_BACKOFF_SECONDS", "2.0")
        try:
            val = float(raw)
        except ValueError:
            val = 2.0
        return max(0.0, val)

    def _call(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        request: dict[str, Any] = {"method": method}
        request.update(params)

        # ArcGIS 授權子系統（FlexNet 供應商守護進程 ARCGIS.exe）會「間歇性」在
        # 授權握手層級卡死：壞窗口通常很短（數秒到數分鐘），過了就自癒。這種
        # 瞬態卡死對「只讀 / 冪等」的探針（product_info / read_state）可以安全
        # 退避重試——每次重試都是全新 subprocess，守護進程恢復時就能成功，把
        # 「卡死失敗」轉成「略延遲的成功」。非冪等方法（propose_change /
        # confirm_commit）嚴格不重試（見 BridgeTimeoutError：重試會重複套用）。
        max_retries = 0
        if method in _IDEMPOTENT_METHODS:
            raw = os.environ.get("ARCGIS_BRIDGE_MAX_RETRIES", "1")
            try:
                max_retries = max(0, int(raw))
            except ValueError:
                max_retries = 1

        for attempt in range(1 + max_retries):
            try:
                completed = subprocess.run(
                    [self._python27_exe, str(_WORKER_SCRIPT)],
                    input=json.dumps(request).encode("utf-8"),
                    capture_output=True,
                    timeout=self._timeout_seconds,
                    env=self._worker_env(),
                )
                break
            except subprocess.TimeoutExpired:
                if attempt < max_retries:
                    time.sleep(self._retry_backoff_seconds() * (2 ** attempt))
                    continue
                raise BridgeTimeoutError(
                    f"Legacy worker 在 {self._timeout_seconds} 秒內沒有回應"
                    f"（method={method}，已重試 {max_retries} 次仍逾時）"
                    "——不確定 arcpy 那邊實際發生了什麼，不能自動重試。"
                )

        # completed 在此必定已賦值：逾時分支已經 raise，正常分支在 break 前賦值。
        output = completed.stdout.strip().decode("utf-8") if completed.stdout else ""
        stderr_text = (
            completed.stderr.decode("utf-8", errors="replace").strip() if completed.stderr else ""
        )
        if not output:
            raise BridgeError(
                f"Legacy worker 沒有輸出任何結果（method={method}）。stderr: {stderr_text}"
            )

        # 只取最後一行——中間如果 arcpy 印了雜訊到 stdout，不會污染 JSON 解析。
        try:
            response = json.loads(output.splitlines()[-1])
        except (json.JSONDecodeError, IndexError):
            raise BridgeError(
                f"Legacy worker 回傳非 JSON 格式輸出（method={method}）。"
                f"stderr: {stderr_text[:200]}"
            )
        if not response["ok"]:
            if response["error_type"] == "MissingSeedProjectError":
                raise MissingSeedProjectError(response["seed_path"])
            if response["error_type"] in KNOWN_ERRORS:
                exc_cls = KNOWN_ERRORS[response["error_type"]]
                diagnostic = response.get("gp_diagnostics")
                suffix = "\nworker GP diagnostics: %s" % json.dumps(
                    diagnostic, ensure_ascii=True, sort_keys=True
                ) if diagnostic else ""
                raise exc_cls(response["error_message"] + suffix)
            detail = response.get("traceback", "")
            suffix = "\nworker traceback: %s" % detail if detail else ""
            diagnostic = response.get("gp_diagnostics")
            if diagnostic:
                suffix += "\nworker GP diagnostics: %s" % json.dumps(
                    diagnostic, ensure_ascii=True, sort_keys=True
                )
            raise BridgeError(f"{response['error_type']}: {response['error_message']}{suffix}")
        result: dict[str, Any] = response["result"]
        return result

    @staticmethod
    def _preprocess_excel_to_csv(change_spec: dict[str, Any]) -> dict[str, Any]:
        """把 add_xy_table 的 Excel 路徑（含 \\SheetN$ 分頁語法）轉成 CSV 路徑。

        注意：此方法會對輸入的 change_spec 進行淺拷貝後修改，不影響 caller 持有的原始 dict 引用。
        """
        return _preprocess_excel_to_csv_impl(change_spec, openpyxl, BridgeError)

    @staticmethod
    def _worker_env() -> dict[str, str]:
        """複製 os.environ 移除敏感鍵（黑名單），強制設定 PYTHONPATH 與 LM_LICENSE_FILE。"""
        env = dict(os.environ)
        SENSITIVE_KEYS = frozenset([
            "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN",
            "AZURE_CLIENT_SECRET", "AZURE_TENANT_ID", "AZURE_CLIENT_ID",
            "AZURE_OPENAI_KEY", "AZURE_OPENAI_ENDPOINT",
            "GITHUB_TOKEN", "GH_TOKEN", "GITLAB_TOKEN",
            "npm_config_token", "NPM_TOKEN",
            "AUTH_PASSWORD", "password", "PWD",
            "MYSQL_ROOT_PASSWORD", "POSTGRES_PASSWORD", "MONGO_INITDB_ROOT_PASSWORD",
            "SECRET_KEY", "DJANGO_SECRET_KEY",
            "JWT_SECRET", "SIGNING_KEY", "ENCRYPTION_KEY",
            "SLACK_BOT_TOKEN", "SLACK_USER_TOKEN",
            "DISCORD_TOKEN", "DISCORD_BOT_TOKEN",
            "TWITTER_API_KEY", "TWITTER_API_SECRET",
            "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GOOGLE_API_KEY",
            "LLM_API_KEY", "LLM_BASE_URL", "OPENAI_BASE_URL",
        ])
        for key in SENSITIVE_KEYS:
            env.pop(key, None)
        env["PYTHONPATH"] = str(_SRC_DIR)
        if "LM_LICENSE_FILE" not in env:
            lm_path = find_license_file()
            if lm_path is not None:
                env["LM_LICENSE_FILE"] = lm_path
        return env
