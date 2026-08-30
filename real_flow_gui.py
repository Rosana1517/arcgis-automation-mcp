"""可攜式 GUI 冒煙測試入口：tkinter 對話框，供 PyInstaller 打包成獨立 exe 用。

補上 real_flow_cli.py 的坑：console 用 `set /p` 接中文字在不同 codepage 之間
會亂碼（已實測踩到），tkinter 的文字框走 Unicode，不受 console codepage 影響，
是更可靠的輸入管道。跟 real_flow_cli.py 一樣不是 v1 正式對外介面，只服務
「把核心流程搬到另一台機器上、給不熟命令列的人手動驗證」這個具體需求。

跑法（開發機，未打包）：
    python real_flow_gui.py

打包成 exe：見 build_exe.ps1（用 --windowed，雙擊不會跳出 console 黑窗）。
GUI 主體實作抽到 real_flow_gui_main.py（避開 300 行檔案上限規則，見 ARCH.md 第 11 節）。
"""
from __future__ import annotations

import sys
from pathlib import Path

# 讓直接執行時也能找到 src/arcgis_automation 子套件；pytest 靠 pyproject.toml
# 的 pythonpath 設定自動處理，這裡補上根目錄的入口就夠了。
sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

import tkinter as tk

from real_flow_gui_main import SmokeTestGUI


def main() -> None:
    root = tk.Tk()
    SmokeTestGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
