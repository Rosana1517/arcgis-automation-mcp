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

import csv
import json
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from arcgis_automation.adapters.arcpy_adapter_utils import MissingSeedProjectError
from arcgis_automation.adapters.arcpy_legacy_adapter import (  # noqa: F401 -- 業務邏輯錯誤需原樣傳遞，不被 BridgeError 包覆
    LayerNotFoundError,
    RasterCalibrateError,
    SpatialReferenceRequiredError,
    UnsupportedActionError,
)
from arcgis_automation.adapters.arcpy_legacy_license_fallback import (
    find_license_file,
    write_schema_ini,
)

try:
    import openpyxl
except ImportError:
    openpyxl = None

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
        2. 存入 pending_changes 讓 confirm_commit 拿到同樣的 CSV 路徑
        """
        return self._preprocess_excel_to_csv(change_spec)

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
            # 已知業務邏輯錯誤（MissingSeedProjectError / SpatialReferenceRequiredError
            # / LayerNotFoundError / UnsupportedActionError / RasterCalibrateError）不該
            # 被 BridgeError 包覆——呼叫端依賴這些型別做分派，包一層就再也認不出來。
            # MissingSeedProjectError 因為要帶 seed_path 元資料，已在前一行處理；
            # 其餘的從 worker 回傳的 error_type 字串對照回原始例外型別，直接重拋。
            KNOWN_ERRORS: dict[str, type] = {
                "SpatialReferenceRequiredError": SpatialReferenceRequiredError,
                "LayerNotFoundError": LayerNotFoundError,
                "UnsupportedActionError": UnsupportedActionError,
                "RasterCalibrateError": RasterCalibrateError,
            }
            if response["error_type"] in KNOWN_ERRORS:
                exc_cls = KNOWN_ERRORS[response["error_type"]]
                raise exc_cls(response["error_message"])
            if response["error_type"] == "MissingSeedProjectError":
                raise MissingSeedProjectError(response["seed_path"])
            raise BridgeError(f"{response['error_type']}: {response['error_message']}")
        result: dict[str, Any] = response["result"]
        return result

    @staticmethod
    def _preprocess_excel_to_csv(change_spec: dict[str, Any]) -> dict[str, Any]:
        """把 add_xy_table 的 Excel 路徑（含 \SheetN$ 分頁語法）轉成 CSV 路徑。

        若 change_spec 不是 add_xy_table、沒有 data_path、或 data_path 不是 Excel，
        原樣回傳。轉換後的 CSV 寫在暫存目錄（temp\\arcgis_xypoint\\），檔名保留
        原始 Excel 檔名去掉非 ASCII 字元（保證 ArcPy 能正確解析）。

        注意：開頭會 strip 掉 data_path 尾端的分頁語法（如 \\Sheet1$、\\座標資料$），
        因為 openpyxl 吃的是「活頁簿路徑 + sheet 名稱」，而不是這種 folder-style
        語法；轉出的 CSV 路徑也不帶有分頁語法，讓 worker 端可以原樣使用。
        """
        if change_spec.get("action") != "add_xy_table":
            return change_spec
        data_path = change_spec.get("data_path", "")
        if not data_path:
            return change_spec

        # data_path 可能是混合斜線格式（如 C:/foo/xy_table.xlsx\Sheet1$），
        # os.path.splitext 對這種路徑會回傳空副檔名，所以先手動找出活頁簿路徑
        #（以 .xlsx 或 .xls 結尾的最長前綴），再用 splitext 確認副檔名。
        workbook_path = None
        for ext in (".xlsx", ".xls"):
            idx = data_path.lower().find(ext)
            if idx != -1:
                candidate = data_path[: idx + len(ext)]
                if os.path.isfile(candidate):
                    workbook_path = candidate
                    break
        if workbook_path is None:
            return change_spec

        ext_part = os.path.splitext(workbook_path)[1].lower()
        if ext_part not in (".xlsx", ".xls"):
            return change_spec

        # 找分頁語法（\\Sheet1$、/座標資料$ 等），切掉尾端取得 sheet_name。
        last_slash = data_path.rfind("\\")
        tail = data_path[last_slash + 1:] if last_slash != -1 else ""
        last_slash_fwd = data_path.rfind("/")
        if last_slash_fwd > last_slash:
            tail = data_path[last_slash_fwd + 1:]

        if tail.endswith("$"):
            sheet_name = tail[:-1]
        else:
            sheet_name = None

        if not openpyxl:
            raise BridgeError(
                "add_xy_table 需要 Excel 檔案，但 Python 3 環境沒有安裝 openpyxl，無法轉換。"
                "請安裝 openpyxl 後再試：pip install openpyxl"
            )

        # 確認活頁簿存在
        if not os.path.exists(workbook_path):
            return change_spec  # 讓 worker 端自己報 FileNotFoundError

        # 用 openpyxl 讀取指定 sheet，轉成 CSV。
        # 使用 tempfile.mkdtemp 創建獨立的子目錄（prefix 帶隨機字串），
        # 避免與先前測試殘留的 _xy_converted/、schema.ini 等 ArcGIS scratch 檔衝突——
        # 那些舊檔會干擾 ACE/Jet ODBC 引擎對 CSV 的解讀，導致 ERROR 000212。
        csv_dir = tempfile.mkdtemp(prefix="arcgis_xypoint_")

        # 檔名：取原始 Excel 檔名去掉 non-ASCII 字元，副檔名改成 .csv
        basename = os.path.basename(workbook_path)
        clean_name = "".join(
            c if (ord(c) < 128 or c in ".\\/") else "_" for c in basename
        )
        csv_name = os.path.splitext(clean_name)[0] + ".csv"
        csv_path = os.path.join(csv_dir, csv_name)

        # 讀 openpyxl：read_only=True 效能較好，data_only=True 拿算好的值（不是公式）
        wb = openpyxl.load_workbook(workbook_path, read_only=True, data_only=True)
        if sheet_name is None:
            sheet_name = wb.sheetnames[0]
        if sheet_name not in wb.sheetnames:
            wb.close()
            raise BridgeError(
                "add_xy_table 的 Excel 找不到分頁「%s」（可用分頁：%s）"
                % (sheet_name, wb.sheetnames)
            )

        ws = wb[sheet_name]
        try:
            with open(csv_path, "w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                for row in ws.iter_rows(values_only=True):
                    writer.writerow([cell if cell is not None else "" for cell in row])
        finally:
            wb.close()

        # 立即寫入 schema.ini，告訴 ArcPy ODBC 文字驅動程式哪些欄位是 Double。
        # 若不寫入，ODBC 會根據前 N 筆資料自動偵測型別；當資料值看起來像整數
        # （例如 121、25）或包含純數字字串時，ODBC 可能把經緯度欄位標為 Text，
        # 導致 MakeXYEventLayer 報 ERROR 000212「Cannot create XY event source」。
        # 這裡主動宣告 X/Y 欄位為 Double，確保座標值一律被當成數值處理。
        x_field = change_spec.get("x_field", "")
        y_field = change_spec.get("y_field", "")
        write_schema_ini(csv_path, x_field, y_field)

        change_spec["data_path"] = csv_path
        return change_spec

    def _worker_env(self) -> dict[str, str]:
        env = dict(os.environ)
        env["PYTHONPATH"] = str(_SRC_DIR)
        # 這台機器的授權子系統會在中途卡住（ProductInfo 秒回、但第一個 GP 工具
        # CreateFeatureclass_management 無限期等待），根本原因是 subprocess 沒有
        # LM_LICENSE_FILE 指向本機 service.txt，FlexNet 無法立即找到授權伺服器。
        # 在 ArcMap 裡授權已由桌面應用程式握有，所以 ArcMap Python 視窗正常；
        # 但 subprocess 需要明確告知 license file 位置。這裡自動尋找並設定，
        # 避免每次都要靠使用者手動設環境變數。
        if "LM_LICENSE_FILE" not in env:
            lm_path = find_license_file()
            if lm_path is not None:
                env["LM_LICENSE_FILE"] = lm_path
        return env
