"""可攜式 CLI 冒煙測試入口，供 PyInstaller 打包成獨立 exe 用。

給熟悉命令列的人用；不熟命令列/中文字在 console 打字容易亂碼的情境，改用
正式介面「網頁測控台」（gui-redesign/，見 快速開始.md）。
（原 tkinter 桌面入口 real_flow_gui.py 已依 D-ROADMAP-01 移除。）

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

from real_flow_core import FlowOutcome, _error_summary, run_flow
from arcgis_automation.application_service import HumanApproval
from arcgis_automation.structured_logger import StructuredLogger
from arcmap_mcp_server.diagnostics import collect_diagnostics


def _validate_project(args: argparse.Namespace) -> None:
    """前置驗證 --project 路徑，失敗時 exit 1。"""
    project_path = Path(args.project_path)
    if not project_path.exists():
        print(
            f"[錯誤] 找不到專案檔案：{project_path}\n"
            "請確認路徑正確，或先建立空白 .mxd / .aprx 專案。\n"
            "可透過 ARCGIS_BLANK_MXD_SEED / ARCGIS_BLANK_APRX_SEED 指定種子檔案。",
            file=sys.stderr,
        )
        sys.exit(1)
    suffix = project_path.suffix.lower()
    if suffix not in {".mxd", ".aprx"}:
        print(
            f"[警告] 副檔名 {suffix!r} 非標準 .mxd / .aprx，"
            "流程可能無法正常處理，請確認檔案格式。",
            file=sys.stderr,
        )


def _on_results(outcome: FlowOutcome, errors: list) -> None:
    """CLI 端接收 run_flow 回傳的結構化錯誤，印出 severity 排序摘要。

    agency-agents SRE 可觀測性模式：錯誤收集 + 結構化事後摘要，
    讓終端使用者能直覺看出哪幾個步驟失敗（按嚴重性由重到輕排序）。
    """
    if outcome == FlowOutcome.SUCCESS:
        return
    summary = _error_summary(errors)
    if summary:
        print("\n" + summary, file=sys.stderr)
    if outcome == FlowOutcome.PARTIAL:
        print("[警告] 部分步驟失敗，請檢視上方錯誤摘要", file=sys.stderr)
    else:
        print("[錯誤] 流程完全失敗，未產生任何輸出", file=sys.stderr)


def main() -> int:
    parser = argparse.ArgumentParser(description="ArcGIS 自動化核心流程冒煙測試（不走 MCP，直接呼叫組裝根）")
    parser.add_argument("project_path", nargs="?", help="目標 .mxd / .aprx 路徑")
    parser.add_argument("--text", help="需求描述文字，會真的送去 LLM API 分析")
    parser.add_argument("--image", help="範例圖面路徑（可跟 --text 一起給，也可單獨給")
    parser.add_argument("--approve", action="store_true",
                        help="每個預覽步驟逐一要求人工確認後才提交")
    parser.add_argument("--diagnostics", metavar="DIR", help="產生診斷 ZIP 到指定目錄後結束")
    args = parser.parse_args()
    if args.diagnostics:
        print(f"診斷包：{collect_diagnostics(args.diagnostics, include_arcmap=True)}")
        return 0
    if not args.project_path:
        parser.error("未指定 project_path；或使用 --diagnostics DIR")
    if not args.text and not args.image:
        parser.error("--text 與 --image 至少要給一個")
    _validate_project(args)

    print("[模式] 真實 ArcGIS")
    logger = StructuredLogger(print)
    def approval_callback(preview):
        if not args.approve:
            return None
        print("\n=== 待人工批准的預覽 ===")
        print(f"工具：{preview.tool}")
        print(f"差異：{preview.diff_summary}")
        print(f"預覽檔：{preview.preview_path or '(無)'}")
        answer = input("輸入 APPROVE 提交，其他內容取消：").strip()
        if answer != "APPROVE":
            return None
        approved_by = input("請輸入批准者識別：").strip()
        if not approved_by:
            return None
        return HumanApproval(True, approved_by, preview.preview_token, preview.request_digest)
    try:
        success = run_flow(
            args.project_path,
            args.text,
            args.image,
            log=logger,
            results_callback=_on_results,
            approval_callback=approval_callback,
        )
    finally:
        logger.close()
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())
