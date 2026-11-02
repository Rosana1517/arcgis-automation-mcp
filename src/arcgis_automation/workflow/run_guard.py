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

from arcgis_automation.runtime_lane import (
    CancelToken,
    QueuePriority,
    maybe_runtime_lane,
)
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
    runtime: str = "",
    priority: QueuePriority = QueuePriority.NORMAL,
    cancel_token: CancelToken | None = None,
    **kwargs: Any,
) -> WorkflowExecutionResult:
    """§24 執行佇列的收斂點：先排 per-runtime 車道，再取 per-project 鎖，才執行。

    兩層各管一件事（見 `runtime_lane` / `workspace_lock`）：
    - RuntimeLane（`runtime`）：同一引擎一次只跑一個作業，不同專案也排隊序列化
      （SPEC §24 預設；並行需實機證據）。`runtime` 空字串＝不序列化。
    - WorkspaceLock（`project_path`）：同一專案檔第二個執行立刻 `WorkspaceBusyError`。

    `lock_project=False` 只給離線示範用——全 mock、不碰共享資源，兩層都豁免。

    `kwargs` 原樣轉發（`progress_callback` / `audit_callback` / `skip_disabled`），
    不逐一列出參數名：executor 之後加參數時這一層不會靜默吞掉它。
    """
    if not lock_project:
        return executor.execute_workflow(workflow, mcp_tools, project_path, **kwargs)
    purpose = str(getattr(workflow, "name", "") or "")
    lane = maybe_runtime_lane(runtime, priority=priority,
                              cancel_token=cancel_token, purpose=purpose)
    # 順序要緊：WorkspaceLock 在**外**（同一專案第二次立刻 WorkspaceBusyError，
    # 不被引擎車道吞成排隊）；RuntimeLane 在**內**（不同專案同引擎才排隊序列化）。
    # WorkspaceLock 是 fail-fast（不等待），故不會與車道互等造成死結。
    with workspace_lock(project_path, purpose=purpose):
        with lane:
            return executor.execute_workflow(workflow, mcp_tools, project_path, **kwargs)
