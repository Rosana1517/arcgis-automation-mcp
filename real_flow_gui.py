"""⚠️ 已棄用（DEPRECATED）：tkinter 桌面入口。

決策 D-ROADMAP-01（見 ROADMAP.md §4）：以**網頁測控台**（`gui-redesign/`）為
唯一正式產品介面。本 tkinter 入口能力較少（無 QGIS 引擎、無預覽指紋 digest、
無風險分級、無四字確認），且 `快速開始.md` 已把網頁測控台列為建議入口。
本輪採「文件先行、棄用標註」：功能仍可用、不移除碼；下一輪再評估移除。
改用方式：雙擊 `gui-redesign/bridge/start_console.bat`。

────────────────────────────────────────────────────────────────────────
可攜式 GUI 冒煙測試入口：tkinter 對話框，供 PyInstaller 打包成獨立 exe 用。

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
import warnings
from pathlib import Path

# 讓直接執行時也能找到 src/arcgis_automation 子套件；pytest 靠 pyproject.toml
# 的 pythonpath 設定自動處理，這裡補上根目錄的入口就夠了。
sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

import tkinter as tk

from real_flow_gui_main import SmokeTestGUI

# D-ROADMAP-01：棄用提示文字（單一來源，bat / docs / 本檔口徑一致）。
_DEPRECATION_BANNER = (
    "【已棄用 DEPRECATED】此 tkinter 桌面入口已標記棄用，功能較少。\n"
    "請改用網頁測控台：雙擊 gui-redesign\\bridge\\start_console.bat\n"
    "（完整功能：QGIS 引擎、預覽指紋、風險分級、四字確認）。詳見 ROADMAP.md §4。"
)


def _emit_deprecation_notice() -> None:
    """非阻塞棄用提示：DeprecationWarning + stderr 橫幅。

    刻意不彈 modal 對話框——`dist_exe_smoke` 以無人值守方式啟動 GUI exe，
    modal 會卡住事件迴圈。改以不阻塞的管道提示，並在下方把視窗標題標註棄用。
    """
    warnings.warn(_DEPRECATION_BANNER, DeprecationWarning, stacklevel=2)
    print(_DEPRECATION_BANNER, file=sys.stderr, flush=True)


def main() -> None:
    _emit_deprecation_notice()
    root = tk.Tk()
    SmokeTestGUI(root)
    # 在使用者眼前把入口標記為棄用（非阻塞）；SmokeTestGUI 原本設為「ArcGIS 自動化助手」。
    root.title("ArcGIS 自動化助手 — 已棄用 (DEPRECATED)，建議改用網頁測控台")
    root.mainloop()


if __name__ == "__main__":
    main()
