# -*- coding: utf-8 -*-
"""工作流持久化層：儲存/載入/搜尋 JSON 格式的工作流檔案。

工作流檔案放在 ~/.arcgis-automation/workflows/ 目錄下，
每個工作流一個 .json 檔，檔名為 {workflow_id}.json。
"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

from arcgis_automation.workflow.models import Workflow

_DEFAULT_DIR = Path.home() / ".arcgis-automation" / "workflows"

# 只允許字母、數字、底線、連字號；拒絕 ../、\ 等路徑穿越字元
_VALID_WORKFLOW_ID_RE = re.compile(r"^[a-zA-Z0-9_\-]+$")


def _configured_dir() -> Path:
    configured = os.environ.get("ARCGIS_WORKFLOW_DIR", "").strip()
    return Path(configured) if configured else _DEFAULT_DIR


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class WorkflowStore:
    """工作流 JSON 檔案儲存庫。"""

    def __init__(self, base_dir: Path | str | None = None) -> None:
        self._base_dir = Path(base_dir) if base_dir is not None else _configured_dir()
        self._base_dir.mkdir(parents=True, exist_ok=True)

    def save(self, workflow: Workflow) -> Workflow:
        """儲存或更新一筆工作流。

        2026-09-20 code review 抓到：workflow.id 完全由呼叫端的 JSON body 提供
        （Workflow.from_dict 直接信任 data["id"]），save() 原本沒有像 load()/
        delete() 一樣驗證格式，直接拼進檔案路徑寫入——id 帶 "../../..." 可以
        把任意內容寫到 base_dir 之外的檔案系統路徑（CWE-22 任意檔案寫入，比
        單純的讀取洩漏更危險）。補上跟 load/delete 相同的白名單驗證。
        """
        if not _VALID_WORKFLOW_ID_RE.match(workflow.id):
            raise ValueError(f"workflow.id 格式不合法（只允許字母/數字/底線/連字號）：{workflow.id!r}")
        now = _now_iso()
        workflow.updated_at = now
        if not workflow.created_at:
            workflow.created_at = now
        path = self._base_dir / f"{workflow.id}.json"
        path.write_text(json.dumps(workflow.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        return workflow

    def load(self, workflow_id: str) -> Workflow | None:
        if not _VALID_WORKFLOW_ID_RE.match(workflow_id):
            return None
        path = self._base_dir / f"{workflow_id}.json"
        if not path.exists():
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        return Workflow.from_dict(data)

    def delete(self, workflow_id: str) -> bool:
        if not _VALID_WORKFLOW_ID_RE.match(workflow_id):
            return False
        path = self._base_dir / f"{workflow_id}.json"
        if path.exists():
            path.unlink()
            return True
        return False

    def list_all(self) -> list[Workflow]:
        workflows: list[Workflow] = []
        for path in sorted(self._base_dir.glob("*.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                workflows.append(Workflow.from_dict(data))
            except (json.JSONDecodeError, OSError):
                continue
        return workflows

    def find_by_name(self, name_pattern: str) -> list[Workflow]:
        pattern = name_pattern.lower()
        return [w for w in self.list_all() if pattern in w.name.lower()]
