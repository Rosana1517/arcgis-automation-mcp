"""只在專案 .tmp 建立隔離 xlsx fixture；不碰原始資料。"""
from pathlib import Path
import openpyxl

root = Path(__file__).parents[1]
folder = root / ".tmp" / "xlsx_acceptance" / "中文資料"
folder.mkdir(parents=True, exist_ok=True)
book = openpyxl.Workbook()
sheet = book.active
sheet.title = "Sheet1"
sheet.append(["x", "y", "name"])
sheet.append([120.9821, 22.6407, "Test Point A"])
sheet.append([120.9850, 22.6420, "Test Point B"])
book.save(folder / "座標資料.xlsx")
print(folder / "座標資料.xlsx")
