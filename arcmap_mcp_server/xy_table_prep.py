# -*- coding: utf-8 -*-
"""MCP 模板 codegen 鏈的 .xlsx 預處理（KF-027，2026-10-16 修復）。

**問題**：ArcMap 10.4.1 內建的 Python 2.7 沒有 openpyxl，讀不了 OOXML
（.xlsx/.xlsm/.xlsb）。模板 codegen 鏈把 `table_path` 直送
`MakeXYEventLayer_management`，對 .xlsx 一律回
`ERROR 000732: XY Table: Dataset ... does not exist or is not supported`
——等於 **.xlsx 在舊棧 MCP 鏈完全不可用**（只有走 bridge adapter 的
`run_workflow` 路徑才支援）。同一份 .xlsx 走兩條鏈結果不同，屬真實能力缺口。

**策略**：轉檔必須在 Python 3 端（MCP server 行程）完成，與 bridge adapter
同思路，但落點改成**與 workbook 同目錄的 `<stem>__xy_table.csv`**：

- 可見、可預期、可重複產生（propose 與 commit 算出同一條路徑，不會因
  propose 先落地而造成 commit 撞 `ERROR 000725`，見 KF-024 的錯開手法）；
- 一定落在政策根內（workbook 本身已被邊界檢查過），不需要暫存目錄清理生命週期；
- 輸出 shapefile 由 `script_helpers._add_xy_table` 從 `dirname(table_path)`
  推導成 `<workbook_dir>/_xy_converted/`，與 bridge 鏈的
  `_arcgis_bridge_xy_output_dir` 行為一致。

`.xls`（BIFF）不動——ArcMap 原生可讀，真機 3/3 PASS（`realmachine_xls_acceptance.py`）。
openpyxl 不存在時原樣回傳，讓 worker 誠實回 ERROR 000732，不假裝支援。
"""
from __future__ import annotations

import csv
import os
from typing import Any

try:  # openpyxl 只在 .venv-mcp（MCP server 行程）有裝
    import openpyxl
except ImportError:  # pragma: no cover - 環境相依
    openpyxl = None  # type: ignore[assignment]

# ArcMap 讀 OOXML 需要的分頁語法尾碼（與 script_helpers._excel_table_base 同規則）
_EXCEL_EXTS = (".xlsx", ".xlsm", ".xlsb")
_SHEET_KEYWORD = "sheet"
# 衍生 CSV 的檔名尾碼：<workbook_stem>__xy_table.csv
_CSV_SUFFIX = "__xy_table.csv"


def _split_table_path(table_path: str) -> tuple[str, str | None]:
    """剝掉 Excel 分頁語法（`a.xlsx\\Sheet1$` → `(a.xlsx, "Sheet1")`）。

    只認「副檔名緊接分隔符 + sheet」的形態，與
    `script_helpers._excel_table_base` 規則一致，避免把合法目錄名
    （如 `C:\\Sheets\\a.xls`）誤切。
    """
    lowered = table_path.lower()
    for ext in _EXCEL_EXTS:
        for sep in ("\\", "/"):
            idx = lowered.find(ext + sep + _SHEET_KEYWORD)
            if idx != -1:
                workbook = table_path[: idx + len(ext)]
                sheet = table_path[idx + len(ext) + len(sep) :]
                if sheet.endswith("$"):
                    sheet = sheet[:-1]
                return workbook, sheet or None
    return table_path, None


def _drop_section(text: str, section: str) -> str:
    """移除 schema.ini 裡指定 CSV 的舊區段，保留其他檔案的設定。"""
    kept: list[str] = []
    skipping = False
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            skipping = stripped.lower() == section.lower()
        if not skipping:
            kept.append(line)
    return "\n".join(kept)


def _write_schema_ini(
    csv_path: str, header: list[Any] | None, x_field: str, y_field: str
) -> None:
    """依**實際表頭**宣告 X/Y 欄為 Double，避免 ODBC 猜成 Text。

    ArcMap 的文字驅動會從前幾列猜欄型別；經緯度若全是整數或被引號包住，
    可能被判成 Text，`MakeXYEventLayer` 就回 ERROR 000212。這裡依表頭名稱
    定位真正的欄序，只宣告找得到的欄位——不像 bridge 版本寫死 Col2/Col3，
    那份寫法在 X 位於其他欄時會給出錯誤的 Double 宣告。找不到欄名就整段略過
    （不猜），並以合併方式更新既有 schema.ini，不影響其他 CSV 的設定。
    """
    if not header or not x_field or not y_field:
        return
    names = [str(cell).strip() if cell is not None else "" for cell in header]
    decls = [
        "Col%d=%s Double" % (names.index(field) + 1, field)
        for field in (x_field, y_field)
        if field in names
    ]
    if not decls:
        return
    section = "[%s]" % os.path.basename(csv_path)
    schema_path = os.path.join(os.path.dirname(csv_path), "schema.ini")
    existing = ""
    if os.path.isfile(schema_path):
        with open(schema_path, "r", encoding="utf-8") as fh:
            existing = fh.read()
    kept = _drop_section(existing, section)
    with open(schema_path, "w", encoding="utf-8") as fh:
        if kept.strip():
            fh.write(kept.rstrip("\n") + "\n")
        fh.write(section + "\n" + "\n".join(decls) + "\n")


def _export_sheet_to_csv(
    workbook: str, sheet: str | None, csv_path: str, x_field: str, y_field: str
) -> None:
    """把 workbook 指定分頁匯出成 UTF-8 CSV 並寫 schema.ini。"""
    assert openpyxl is not None  # 呼叫端已檢查
    wb = openpyxl.load_workbook(workbook, read_only=True, data_only=True)
    try:
        if sheet is None:
            sheet = wb.sheetnames[0]
        if sheet not in wb.sheetnames:
            raise ValueError(
                "Excel 找不到分頁「%s」（可用：%s）" % (sheet, wb.sheetnames)
            )
        worksheet = wb[sheet]
        header: list[Any] | None = None
        with open(csv_path, "w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            for index, row in enumerate(worksheet.iter_rows(values_only=True)):
                writer.writerow(["" if cell is None else cell for cell in row])
                if index == 0:
                    header = list(row)
    finally:
        wb.close()
    _write_schema_ini(csv_path, header, x_field, y_field)


def prepare_change_spec(change_spec: dict[str, Any]) -> dict[str, Any]:
    """回傳新 spec：`add_xy_table` 的 .xlsx 先轉成同目錄 CSV，其餘原樣回傳。

    非 add_xy_table、.xls/CSV、workbook 不存在、或沒有 openpyxl 時都原樣
    回傳（後者讓 worker 誠實回 ERROR 000732）。

    ⚠️ 已知取捨（如實記錄）：目標 CSV 若已存在會被覆寫。檔名
    `<stem>__xy_table.csv` 是從「使用者明確指定要做 XY 轉換的 workbook」
    衍生的中間產物，且必須可預期重現，propose 與 commit 才算出同一條路徑
    （否則 commit 會因 propose 先落地而撞 KF-024 的 ERROR 000725）。若該檔
    是使用者自建資料，此處會覆寫它——已在 KNOWN_FAILURES 記錄為殘留項。
    轉檔中途失敗則刪掉半截 CSV，不留損毀的中間檔。
    """
    prepared = dict(change_spec)
    if prepared.get("action") != "add_xy_table" or openpyxl is None:
        return prepared
    table_path = prepared.get("table_path", "")
    if not table_path:
        return prepared
    workbook, sheet = _split_table_path(table_path)
    if workbook == table_path:  # 沒有分頁語法 → 不是 OOXML 路徑
        return prepared
    if os.path.splitext(workbook)[1].lower() not in _EXCEL_EXTS:
        return prepared
    if not os.path.isfile(workbook):
        return prepared
    stem = os.path.splitext(os.path.basename(workbook))[0]
    csv_path = os.path.join(os.path.dirname(workbook), stem + _CSV_SUFFIX)
    try:
        _export_sheet_to_csv(
            workbook, sheet, csv_path,
            prepared.get("x_field", ""), prepared.get("y_field", ""),
        )
    except Exception:
        # 不留半截 CSV：下一個 caller 會把它當成有效輸入（真機會拿到欄位
        # 不全的資料，而不是乾淨的錯誤）。對照 bridge 版本的
        # preprocess_excel_to_csv 同樣有這層清理。
        try:
            os.remove(csv_path)
        except OSError:
            pass
        raise
    prepared["table_path"] = csv_path
    return prepared
