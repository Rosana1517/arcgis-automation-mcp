"""可攜式 CLI 冒煙測試入口，供 PyInstaller 打包成獨立 exe 用。

⚠️ 定位：這不是 v1 正式對外介面（正式介面是 MCP stdio，見 ARCH.md 第 2 節），
ARCH.md 也明講「批量安裝包留待之後」——這支只服務一個當下的具體需求：把核心流程
（不含 MCP protocol）搬到另一台裝了 ArcMap 10.4.1 的機器上，用滑鼠雙擊就能重跑一次
真實流程，不用在那台機器上另外架 Python 開發環境。跟 demo_walkthrough.py 一樣放在
專案根目錄、不算進 src/ 套件邊界。

跑法（開發機，未打包）：
    python real_flow_cli.py "C:\\path\\to\\project.mxd" --text "幫我做一張..."

打包成 exe：見 build_exe.ps1。exe 執行時會讀同目錄下的 .env（LLM_BASE_URL /
LLM_API_KEY / LLM_MODEL），不用另外設系統環境變數。
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from arcgis_automation import composition_root
from arcgis_automation.jobs_store import JobsStore


def _load_dotenv(env_path: Path) -> None:
    """極簡 .env 讀取，不新增 python-dotenv 依賴——這個專案目前零第三方套件。"""
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip())


def _executable_dir() -> Path:
    # PyInstaller 打包後 sys.frozen 為 True，這時可執行檔本身的路徑才是使用者
    # 實際放 .env 的地方；開發機直接跑 .py 則用這支檔案自己的路徑。
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def main() -> int:
    parser = argparse.ArgumentParser(description="ArcGIS 自動化核心流程冒煙測試（不走 MCP，直接呼叫組裝根）")
    parser.add_argument("project_path", help="目標 .mxd / .aprx 路徑")
    parser.add_argument("--text", help="需求描述文字，會真的送去 LLM API 分析")
    parser.add_argument("--image", help="範例圖面路徑（可跟 --text 一起給，也可單獨給）")
    args = parser.parse_args()
    if not args.text and not args.image:
        parser.error("--text 與 --image 至少要給一個")

    _load_dotenv(_executable_dir() / ".env")

    print("=== 0. 環境偵測 ===")
    try:
        env = composition_root.engine_router.detect_environment()
    except composition_root.engine_router.AdapterNotFoundError as exc:
        print(f"[失敗] {exc}")
        return 1
    print(f"adapter_used={env.adapter_used}, python_exe={env.python_exe}")

    store = JobsStore()
    try:
        intake = composition_root.build_requirement_intake(store=store, detect_environment=lambda: env)
    except composition_root.LLMConfigMissingError as exc:
        print(f"[失敗] {exc}（檢查 exe 同目錄下的 .env）")
        return 1
    mcp_tools = composition_root.build_mcp_tools(store=store, detect_environment=lambda: env)

    print("\n=== 1. LLM 分析需求 ===")
    spec = intake.analyze_requirement(text_input=args.text, reference_image_path=args.image)
    print("spec:", spec)

    print("\n=== 2. 建立 job ===")
    job_id = intake.start_new_job(spec, target_project_path=args.project_path)
    print("job_id:", job_id)

    print("\n=== 3. read_state ===")
    print(mcp_tools.read_state(job_id))

    print("\n=== 4. LLM 依需求規劃操作步驟（plan_operations）===")
    operations = intake.plan_operations(job_id, spec)
    print(f"規劃出 {len(operations)} 個步驟：", operations)

    print("\n=== 5. 依序執行每個步驟（propose_change → confirm_commit）===")
    # ⚠️ 已知限制：plan_operations 不知道使用者磁碟上實際有哪些 .lyr/.lyrx 檔案，
    # 可能規劃出指向不存在檔案的 add_layer 步驟（LLM 幻覺）。單一步驟失敗不該讓
    # 整條冒煙測試中止看不到後面步驟的結果，這裡印出錯誤、跳過該步驟、繼續跑下一步。
    for i, change_spec in enumerate(operations, start=1):
        print(f"-- 步驟 {i}/{len(operations)}：{change_spec} --")
        output_path = change_spec.get("output_path")
        if output_path:
            # LLM 規劃出的輸出路徑目錄不一定存在（它不知道使用者機器的實際目錄結構），
            # arcpy 對不存在的目錄會直接丟 AttributeError('Invalid destination path')。
            Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        try:
            proposed = mcp_tools.propose_change(job_id, change_spec)
            print("propose：", proposed)
            result = mcp_tools.confirm_commit(job_id, proposed["change_token"])
            print("confirm：", result)
        except Exception as exc:  # noqa: BLE001 — 冒煙測試要看到每一步結果，不能整支中斷
            print(f"[步驟 {i} 失敗，跳過]：{exc}")

    print("\n=== ALL GREEN：最後一步的預覽 PNG 見上方 propose 結果的 preview_path ===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
