"""載入工作流 agent 規範，並提供可追蹤的規範版本識別。"""
from __future__ import annotations

import hashlib
from pathlib import Path


class AgentPolicyError(RuntimeError):
    """正式工作流缺少必要 agent 規範時拋出。"""


def load_agent_policy(project_root: str | Path | None = None) -> tuple[str, str]:
    """回傳 `(policy_path, sha256)`；找不到規範時拒絕執行。"""
    root = Path(project_root) if project_root else Path(__file__).resolve().parents[3]
    path = root / "AGENTS.md"
    if not path.is_file():
        raise AgentPolicyError("找不到 AGENTS.md，拒絕執行正式工作流")
    content = path.read_bytes()
    return str(path), hashlib.sha256(content).hexdigest()
