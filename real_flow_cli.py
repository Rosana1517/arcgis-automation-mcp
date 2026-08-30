"""可攜式 CLI 冒煙測試入口，供 PyInstaller 打包成獨立 exe 用。

給熟悉命令列的人用；不熟命令列/中文字在 console 打字容易亂碼的情境，改用
real_flow_gui.py（tkinter 對話框，不受 console codepage 影響）。

跑法（開發機，未打包）：
    python real_flow_cli.py "C:\\path\\to\\project.mxd" --text "幫我做一張..."

打包成 exe：見 build_exe.ps1。exe 執行時會讀同目錄下的 .env（LLM_BASE_URL /
LLM_API_KEY / LLM_MODEL），不用另外設系統環境變數。
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

# 讓直接執行時也能找到 src/arcgis_automation 子套件；pytest 靠 pyproject.toml
# 的 pythonpath 設定自動處理，這裡補上根目錄的入口就夠了。
sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from real_flow_core import run_flow


def main() -> int:
    parser = argparse.ArgumentParser(description="ArcGIS 自動化核心流程冒煙測試（不走 MCP，直接呼叫組裝根）")
    parser.add_argument("project_path", help="目標 .mxd / .aprx 路徑")
    parser.add_argument("--text", help="需求描述文字，會真的送去 LLM API 分析")
    parser.add_argument("--image", help="範例圖面路徑（可跟 --text 一起給，也可單獨給）")
    args = parser.parse_args()
    if not args.text and not args.image:
        parser.error("--text 與 --image 至少要給一個")

    success = run_flow(args.project_path, args.text, args.image, log=print)
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())
