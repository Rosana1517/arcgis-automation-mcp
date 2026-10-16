"""arcmap_mcp_server/xy_table_prep.py 的單元測試（KF-027）。"""
from __future__ import annotations

import csv
import os

import pytest
from arcmap_mcp_server import xy_table_prep as prep


def _write_xlsx(path, rows, sheet="Sheet1"):
    """用 openpyxl 造一個最小 .xlsx（測試本身跑在 Py3，裝得到 openpyxl）。"""
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = sheet
    for row in rows:
        ws.append(row)
    wb.save(str(path))
    wb.close()


ROWS = [("name", "x", "y"), ("A", 120.9, 22.6), ("B", 121.1, 22.8)]


def test_non_xy_action_spec_is_untouched(tmp_path):
    spec = {"action": "add_layer", "data_path": str(tmp_path / "a.lyr")}
    assert prep.prepare_change_spec(spec) == spec


def test_xls_table_path_is_left_for_arcmap(tmp_path):
    """BIFF .xls 由 ArcMap 原生讀，不做 Py3 預處理（真機 3/3 PASS）。"""
    src = tmp_path / "lon1.xls"
    src.write_bytes(b"\xd0\xcf\x11\xe0")
    spec = {"action": "add_xy_table", "table_path": str(src) + "\\Sheet1$",
            "x_field": "wfood", "y_field": "wfuel"}
    assert prep.prepare_change_spec(spec) == spec


def test_xlsx_is_converted_to_csv_beside_workbook(tmp_path):
    book = tmp_path / "\u5ea7\u6a19\u8cc7\u6599.xlsx"
    _write_xlsx(book, ROWS)
    spec = {"action": "add_xy_table",
            "table_path": str(book) + "\\Sheet1$",
            "x_field": "x", "y_field": "y", "layer": "pts"}
    prepared = prep.prepare_change_spec(spec)
    expected = tmp_path / "\u5ea7\u6a19\u8cc7\u6599__xy_table.csv"
    assert prepared["table_path"] == str(expected)
    assert prepared["action"] == "add_xy_table"
    assert prepared["x_field"] == "x"  # 其餘欄位不動
    assert expected.is_file()
    with expected.open(encoding="utf-8", newline="") as fh:
        rows = list(csv.reader(fh))
    assert rows[0] == ["name", "x", "y"]
    assert rows[1] == ["A", "120.9", "22.6"]


def test_conversion_is_deterministic_across_calls(tmp_path):
    """propose 與 commit 必須算出同一條 CSV 路徑（否則 commit 會找不到檔）。"""
    book = tmp_path / "a.xlsx"
    _write_xlsx(book, ROWS)
    spec = {"action": "add_xy_table", "table_path": str(book) + "\\Sheet1$",
            "x_field": "x", "y_field": "y"}
    first = prep.prepare_change_spec(spec)["table_path"]
    second = prep.prepare_change_spec(spec)["table_path"]
    assert first == second


def test_schema_ini_declares_columns_by_header_name(tmp_path):
    """X/Y 欄位依表頭名稱定位，不寫死 Col2/Col3（X 在第 3 欄也必須正確）。"""
    book = tmp_path / "b.xlsx"
    _write_xlsx(book, [("x", "label", "y"), (120.9, "A", 22.6)])
    spec = {"action": "add_xy_table", "table_path": str(book) + "\\Sheet1$",
            "x_field": "x", "y_field": "y"}
    prepared = prep.prepare_change_spec(spec)
    ini = tmp_path / "schema.ini"
    text = ini.read_text(encoding="utf-8")
    assert prepared["table_path"].endswith("b__xy_table.csv")
    assert "[b__xy_table.csv]" in text
    assert "Col1=x Double" in text
    assert "Col3=y Double" in text
    assert "Col2=" not in text


def test_schema_ini_merges_and_preserves_other_sections(tmp_path):
    book = tmp_path / "c.xlsx"
    _write_xlsx(book, ROWS)
    ini = tmp_path / "schema.ini"
    ini.write_text("[other.csv]\nCol1=id Text\n", encoding="utf-8")
    spec = {"action": "add_xy_table", "table_path": str(book) + "\\Sheet1$",
            "x_field": "x", "y_field": "y"}
    prep.prepare_change_spec(spec)
    text = ini.read_text(encoding="utf-8")
    assert "[other.csv]" in text and "Col1=id Text" in text
    assert "[c__xy_table.csv]" in text
    # 重跑不得留下重複區段
    prep.prepare_change_spec(spec)
    assert ini.read_text(encoding="utf-8").count("[c__xy_table.csv]") == 1


def test_schema_ini_skipped_when_fields_not_in_header(tmp_path):
    """表頭裡兩個欄位都找不到就整段略過，不猜欄序。"""
    book = tmp_path / "d.xlsx"
    _write_xlsx(book, ROWS)
    spec = {"action": "add_xy_table", "table_path": str(book) + "\\Sheet1$",
            "x_field": "nope", "y_field": "missing"}
    prepared = prep.prepare_change_spec(spec)
    assert prepared["table_path"].endswith("__xy_table.csv")
    assert not (tmp_path / "schema.ini").exists()


def test_schema_ini_declares_only_fields_found_in_header(tmp_path):
    """只找得到 y 時，只宣告 y，不猜 x 的欄序。"""
    book = tmp_path / "d2.xlsx"
    _write_xlsx(book, ROWS)
    spec = {"action": "add_xy_table", "table_path": str(book) + "\\Sheet1$",
            "x_field": "nope", "y_field": "y"}
    prep.prepare_change_spec(spec)
    text = (tmp_path / "schema.ini").read_text(encoding="utf-8")
    assert "Col3=y Double" in text
    assert "nope" not in text


def test_missing_sheet_raises(tmp_path):
    book = tmp_path / "e.xlsx"
    _write_xlsx(book, ROWS, sheet="Data")
    spec = {"action": "add_xy_table", "table_path": str(book) + "\\Sheet1$",
            "x_field": "x", "y_field": "y"}
    with pytest.raises(ValueError, match="\u627e\u4e0d\u5230\u5206\u9801"):
        prep.prepare_change_spec(spec)


def test_missing_workbook_is_left_untouched(tmp_path):
    spec = {"action": "add_xy_table",
            "table_path": str(tmp_path / "gone.xlsx") + "\\Sheet1$",
            "x_field": "x", "y_field": "y"}
    assert prep.prepare_change_spec(spec) == spec


def test_without_openpyxl_spec_is_untouched(tmp_path, monkeypatch):
    """沒裝 openpyxl 時原樣回傳，讓 worker 誠實回 ERROR 000732。"""
    book = tmp_path / "f.xlsx"
    _write_xlsx(book, ROWS)
    spec = {"action": "add_xy_table", "table_path": str(book) + "\\Sheet1$",
            "x_field": "x", "y_field": "y"}
    monkeypatch.setattr(prep, "openpyxl", None)
    assert prep.prepare_change_spec(spec) == spec
    assert not (tmp_path / "f__xy_table.csv").exists()


def test_partial_csv_is_removed_when_conversion_fails(tmp_path, monkeypatch):
    """轉檔中途失敗不得留下半截 CSV（下個 caller 會把它當有效輸入）。"""
    book = tmp_path / "g.xlsx"
    _write_xlsx(book, ROWS)
    spec = {"action": "add_xy_table", "table_path": str(book) + "\\Sheet1$",
            "x_field": "x", "y_field": "y"}
    csv_path = tmp_path / "g__xy_table.csv"
    real_export = prep._export_sheet_to_csv

    def boom(*args, **kwargs):
        with open(csv_path, "w", encoding="utf-8") as fh:  # 模擬半截寫入
            fh.write("name,x\nA,1\n")
        raise RuntimeError("disk full")

    monkeypatch.setattr(prep, "_export_sheet_to_csv", boom)
    with pytest.raises(RuntimeError, match="disk full"):
        prep.prepare_change_spec(spec)
    assert not csv_path.exists(), "半截 CSV 必須被清掉"
    monkeypatch.setattr(prep, "_export_sheet_to_csv", real_export)


def test_split_table_path_only_strips_sheet_syntax(tmp_path):
    """合法目錄名不得被誤切成分頁語法。"""
    weird = str(tmp_path / "Sheets") + os.sep + "a.xlsx"
    assert prep._split_table_path(weird) == (weird, None)
    book = str(tmp_path / "g.xlsx")
    assert prep._split_table_path(book + "\\Sheet1$") == (book, "Sheet1")
    assert prep._split_table_path(book + "/Sheet1") == (book, "Sheet1")
    assert prep._split_table_path(book) == (book, None)
