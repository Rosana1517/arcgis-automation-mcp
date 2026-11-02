# -*- coding: utf-8 -*-
"""工作流執行的**唯一**外部入口：先取 per-project 鎖，再交給 executor。

為什麼要這一層，而不是直接在 `executor.execute_workflow` 裡取鎖：

1. `executor.py` 已經貼著單檔 300 行的硬上限，沒有空間再放鎖的邏輯；
2. `execute_workflow` 是 GUI（經 service 層）與 workflow server 真正的共同
   咽喉點——鎖放在這裡，未來多出第三、第四個入口也漏不掉；
3. 離線示範（`real=False`，全 mock、不碰任何共享資源）用 `lock_project=False`
   明確豁免，不需要在鎖裡猜「這次算不算真的在寫檔」——猜錯就會出現「兩份
   示範不能同時跑」這種莫名其妙的限制。
"""
from __future__ import annotations

from typing import Any

from arcgis_automation.workflow import executor
from arcgis_automation.workflow.executor import WorkflowExecutionResult
from arcgis_automation.workspace_lock import workspace_lock

__all__ = ["execute_workflow"]


def execute_workflow(
    workflow: Any,
    mcp_tools: Any,
    project_path: str,
    *,
    lock_project: bool = True,
    **kwargs: Any,
) -> WorkflowExecutionResult:
    """先取 per-project 互斥鎖，再把其餘參數原樣轉給 `executor.execute_workflow`。

    鎖的粒度是**專案檔**（不是工作區資料夾）：同一資料夾的兩個不同 .mxd 可以
    同時執行，同一個 .mxd 的第二個執行會立刻拿到 `WorkspaceBusyError`。

    `lock_project=False` 只給離線示範用——那條路徑所有依賴都是 mock，不會碰
    任何共享資源，鎖了只會製造假限制。

    `kwargs` 原樣轉發（`progress_callback` / `audit_callback` / `skip_disabled`），
    不逐一列出參數名：executor 之後加參數時這一層不會靜默吞掉它。
    """
    if not lock_project:
        return executor.execute_workflow(workflow, mcp_tools, project_path, **kwargs)
    purpose = str(getattr(workflow, "name", "") or "")
    with workspace_lock(project_path, purpose=purpose):
        return executor.execute_workflow(workflow, mcp_tools, project_path, **kwargs)
