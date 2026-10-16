"""Legacy bridge 的 Excel 暫存 CSV 生命週期工具。

這些工具只在 Python 3 bridge 端執行；產生的 metadata 會隨 change_spec
經過 JSON 傳給 Python 2 worker，而 Legacy Adapter 會忽略未知欄位。
"""
from __future__ import annotations

import csv
import os
import re
import shutil
import tempfile
from pathlib import Path
from typing import Any

from arcgis_automation.adapters.arcpy_legacy_license_fallback import write_schema_ini

TEMP_DIR_KEY = "_arcgis_bridge_temp_dir"
XY_OUTPUT_DIR_KEY = "_arcgis_bridge_xy_output_dir"
WORKSPACE_ROOT_ENV_VAR = "ARCGIS_WORKSPACE_ROOT"
_TEMP_PREFIX = "arcgis_xypoint_"


def _staging_parent() -> str:
    """暫存 CSV 的落點：優先放進政策根（ARCGIS_WORKSPACE_ROOT）。

    2026-10-15 真機實證（KF-025）：暫存 CSV 原本一律建在 %TEMP%，而
    add_xy_table 的 worker 端邊界檢查（KF-023/D-018）會把 %TEMP% 的
    data_path 判為越界並拒絕——等於 .xlsx 在邊界政策下完全不可用。
    中間產物是「已驗證的根內 workbook」衍生的，理應落在根內。
    """
    root = os.environ.get(WORKSPACE_ROOT_ENV_VAR)
    if root and os.path.isdir(root):
        return root
    return tempfile.gettempdir()


def _is_within(path: Path, root: Path) -> bool:
    try:
        return os.path.commonpath((str(path), str(root))) == str(root)
    except ValueError:
        return False


def cleanup_change_spec(change_spec: dict[str, Any]) -> None:
    """清除 bridge 預處理建立的暫存資料夾，且可安全重複呼叫。"""
    temp_dir = change_spec.get(TEMP_DIR_KEY)
    if not temp_dir:
        return

    temp_path = Path(temp_dir).resolve()
    # 只清「自己建的」目錄：名稱須帶 arcgis_xypoint_ 前綴，且落在兩個已知
    # 根之一（系統暫存目錄或政策根）。兩道條件都成立才刪，避免誤刪無關路徑。
    if not temp_path.name.startswith(_TEMP_PREFIX):
        return
    allowed_roots = [Path(tempfile.gettempdir()).resolve()]
    workspace_root = os.environ.get(WORKSPACE_ROOT_ENV_VAR)
    if workspace_root and os.path.isdir(workspace_root):
        allowed_roots.append(Path(workspace_root).resolve())
    if not any(_is_within(temp_path, root) for root in allowed_roots):
        return
    shutil.rmtree(temp_path, ignore_errors=True)


def preprocess_excel_to_csv(
    change_spec: dict[str, Any],
    openpyxl_module: Any,
    error_type: type[Exception] = RuntimeError,
) -> dict[str, Any]:
    """把 add_xy_table 的 Excel 路徑轉成可跨程序使用的暫存 CSV。"""
    prepared = dict(change_spec)
    if prepared.get("action") != "add_xy_table":
        return prepared
    data_path = prepared.get("data_path", "")
    if not data_path:
        return prepared

    # Excel 分頁路徑是 file.xlsx\Sheet1$；先找出實際 workbook 檔案。
    workbook_path = None
    pattern = re.compile(r"(.*\.xls[x]?)[/\\].*", re.IGNORECASE)
    match = pattern.search(data_path)
    if match:
        candidate = match.group(1)
        if os.path.isfile(candidate):
            workbook_path = candidate
    if workbook_path is None:
        return prepared

    # 舊式 BIFF .xls 由 ArcMap worker 的原生資料來源處理；openpyxl 只支援
    # OOXML（.xlsx/.xlsm），不能把 .xls 誤送進 Python 3 預處理流程。
    if Path(workbook_path).suffix.lower() == ".xls":
        return prepared

    last_slash = max(data_path.rfind("\\"), data_path.rfind("/"))
    tail = data_path[last_slash + 1 :] if last_slash != -1 else ""
    sheet_name = tail[:-1] if tail.endswith("$") else None

    if not openpyxl_module:
        raise error_type(
            "add_xy_table 需要 Excel 檔案，但 Python 3 環境沒有安裝 openpyxl，無法轉換。"
            "請安裝 openpyxl 後再試：pip install openpyxl"
        )

    csv_dir = tempfile.mkdtemp(prefix=_TEMP_PREFIX, dir=_staging_parent())
    try:
        basename = os.path.basename(workbook_path)
        clean_name = "".join(
            c if (ord(c) < 128 or c in ".\\/") else "_" for c in basename
        )
        csv_name = os.path.splitext(clean_name)[0] + ".csv"
        csv_path = os.path.join(csv_dir, csv_name)

        workbook = openpyxl_module.load_workbook(
            workbook_path, read_only=True, data_only=True
        )
        if sheet_name is None:
            sheet_name = workbook.sheetnames[0]
        if sheet_name not in workbook.sheetnames:
            workbook.close()
            raise error_type(
                "add_xy_table 的 Excel 找不到分頁「%s」（可用：%s）"
                % (sheet_name, workbook.sheetnames)
            )

        worksheet = workbook[sheet_name]
        try:
            with open(csv_path, "w", newline="", encoding="utf-8") as csv_file:
                writer = csv.writer(csv_file)
                for row in worksheet.iter_rows(values_only=True):
                    writer.writerow([cell if cell is not None else "" for cell in row])
        finally:
            workbook.close()

        write_schema_ini(csv_path, prepared.get("x_field", ""), prepared.get("y_field", ""))
        prepared["data_path"] = csv_path
        prepared[TEMP_DIR_KEY] = csv_dir
        # 永久輸出不能落在待刪除的 bridge 暫存目錄。
        prepared[XY_OUTPUT_DIR_KEY] = os.path.dirname(workbook_path)
    except Exception:
        shutil.rmtree(csv_dir, ignore_errors=True)
        raise
    return prepared
