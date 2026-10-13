from pathlib import Path

import pytest

from arcgis_automation.workflow.agent_policy import AgentPolicyError, load_agent_policy


def test_load_agent_policy_returns_hash_for_project_root(tmp_path: Path):
    policy = tmp_path / "AGENTS.md"
    policy.write_text("policy-v1", encoding="utf-8")
    path, digest = load_agent_policy(tmp_path)
    assert path == str(policy)
    assert len(digest) == 64


def test_load_agent_policy_rejects_missing_file(tmp_path: Path):
    with pytest.raises(AgentPolicyError, match="AGENTS.md"):
        load_agent_policy(tmp_path)
