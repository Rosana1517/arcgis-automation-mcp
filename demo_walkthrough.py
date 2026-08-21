"""手動驗收用的示範腳本，對應 PRD.md 驗收清單第 2、4 項。

不是自動化測試（那些在 tests/ 裡），這支是給你「用眼睛看行為」用的。
因為本機沒有 ArcGIS Pro 授權，這裡用假的 Adapter 頂替，你看到的圖層資料是假資料，
但 job 建立、propose/confirm、續改、job 紀錄查詢這些流程邏輯是真的在跑。

跑法：
    python demo_walkthrough.py
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path
from typing import Any

# Windows 主控台預設編碼常不是 UTF-8，中文字會印成亂碼——強制輸出用 UTF-8。
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from arcgis_automation.jobs_store import ADAPTER_ARCPY_PRO, JobsStore
from arcgis_automation.llm_client import LLMClient
from arcgis_automation.mcp_tools import MCPTools
from arcgis_automation.requirement_intake import RequirementIntake


class DemoAdapter:
    """假的 Adapter——真實情境下這裡會是 ArcPyProAdapter，真的呼叫 arcpy.mp。"""

    def read_state(self, project_path: str) -> dict[str, Any]:
        return {"layers": ["roads", "parcels"], "layouts": ["Layout1"]}

    def propose_change(self, project_path, change_spec, preview_path):
        Path(preview_path).write_bytes(b"fake preview image")
        return {"diff_summary": "would apply: {}".format(change_spec)}

    def confirm_commit(self, project_path, change_spec):
        print("  [DemoAdapter] 這一步在真實環境會真的寫入 .aprx，這裡只是模擬成功")
        return {"success": True}


class DemoLLMClient(LLMClient):
    """假的 LLM——真實情境下這裡會是真的 GPT-4V/Claude API 呼叫。"""

    def analyze_requirement(self, text_input, reference_image_path):
        return {"layers_needed": ["roads"], "scale": "1:5000"}

    def translate_revision(self, instruction, current_state):
        print("  [DemoLLMClient] 收到續改指令：{!r}，目前狀態：{}".format(instruction, current_state))
        return {"action": "set_symbology", "layer": "roads", "params": {"color": "red"}}

    def plan_operations(self, requirement_spec, current_state):
        print("  [DemoLLMClient] 依需求規劃操作步驟：{}".format(requirement_spec))
        return [{"action": "export_layout", "output_path": "C:\\demo\\out.pdf"}]


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)
        store = JobsStore(tmp_path / "jobs.db")
        mcp_tools = MCPTools(
            store=store,
            adapters={ADAPTER_ARCPY_PRO: DemoAdapter()},
            preview_dir=tmp_path / "previews",
        )
        intake = RequirementIntake(
            store=store,
            llm=DemoLLMClient(),
            mcp_tools=mcp_tools,
            detect_adapter=lambda: ADAPTER_ARCPY_PRO,  # 真實環境會是 engine_router.detect_adapter
        )

        print("=== 1. 輸入需求，建立新 job ===")
        spec = intake.analyze_requirement(text_input="畫一張市區道路圖，比例尺 1:5000")
        print("需求分析結果：", spec)

        job_id = intake.start_new_job(spec, target_project_path="C:\\demo\\city.aprx")
        print("建立的 job_id：", job_id)

        print("\n=== 2. 第一次微調：propose → confirm ===")
        proposed = mcp_tools.propose_change(job_id, {"action": "add_layer", "data_path": "roads.shp"})
        print("預覽：", proposed)
        result = mcp_tools.confirm_commit(job_id, proposed["change_token"])
        print("確認結果：", result)

        print("\n=== 3. 用自然語言下第二次續改指令（不用整個重跑） ===")
        change_spec = intake.translate_revision(job_id, "把道路圖層改成紅色")
        print("翻譯出的 change_spec：", change_spec)
        proposed_2 = mcp_tools.propose_change(job_id, change_spec)
        result_2 = mcp_tools.confirm_commit(job_id, proposed_2["change_token"])
        print("第二次確認結果：", result_2)

        print("\n=== 4. 查 job 紀錄（對應 PRD 驗收清單第 4 項） ===")
        job = store.get_job(job_id)
        print("job_id:", job["job_id"])
        print("project_path:", job["project_path"])
        print("adapter_used:", job["adapter_used"])
        print("revisions 共 {} 筆：".format(len(job["revisions"])))
        for r in job["revisions"]:
            print("  - revision_id={}, committed_at={}, change_summary={}".format(
                r["revision_id"], r["committed_at"], r["change_summary"]
            ))


if __name__ == "__main__":
    main()
