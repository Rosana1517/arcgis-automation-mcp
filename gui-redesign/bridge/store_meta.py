# -*- coding: utf-8 -*-
"""橋接私有側存儲：run 標籤、run 規格側表、橋接審計日誌。

- labels.json：run_id → 語意標籤（自 service.py 遷出，QA S7 的修復載體）。
- run_specs.json：run_id → {tool_id, arguments, label, created_at}——run 事件流
  不含 arguments（worker 的 ACCEPTED payload 為空，arcmap_buffer_worker.py:170），
  「運行記錄→範本」必須在 submit 當下把規格落側表，否則成功 run 無法還原參數。
- bridge_audit.log：plan/execute 的角色、核准者、digest、風險等級與規則指紋
  （安全官 C2/G-A8 的審計閉環）。全部盡力而為：寫失敗不影響執行主鏈。
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

_MAX_ENTRIES = 200
_AUDIT_MAX_BYTES = 2 * 1024 * 1024


def _atomic_write_json(path: Path, obj) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


class MetaStore:
    """labels / run_specs 的原子讀寫 + 審計追加（線程安全，仿 labels.json 模式）。"""

    def __init__(self, labels_path: Path, specs_path: Path, audit_path: Path):
        self._labels_path = labels_path
        self._specs_path = specs_path
        self._audit_path = audit_path
        self._lock = threading.Lock()
        self.labels: dict[str, str] = self._load_labels()

    # ── labels（QA S7）──────────────────────────────────────────
    def _load_labels(self) -> dict[str, str]:
        try:
            data = json.loads(self._labels_path.read_text(encoding="utf-8"))
            return {str(k): str(v) for k, v in data.items()} if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def remember_label(self, run_id: str, label: str) -> None:
        """標籤在 submit 當下就落地（原子寫），reload／重啟都讀得回來。"""
        with self._lock:
            self.labels[run_id] = label
            while len(self.labels) > _MAX_ENTRIES:
                self.labels.pop(next(iter(self.labels)))
            try:
                _atomic_write_json(self._labels_path, self.labels)
            except OSError:
                pass  # 落盤失敗不影響執行，記憶體仍可用

    # ── run specs（運行記錄→範本的數據源）──────────────────────
    def _load_specs(self) -> dict:
        try:
            data = json.loads(self._specs_path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def remember_spec(self, run_id: str, tool_id: str, arguments: dict, label: str) -> None:
        with self._lock:
            specs = self._load_specs()
            specs[run_id] = {
                "tool_id": tool_id,
                "arguments": arguments,
                "label": label,
                "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            }
            while len(specs) > _MAX_ENTRIES:
                specs.pop(next(iter(specs)))
            try:
                _atomic_write_json(self._specs_path, specs)
            except OSError:
                pass

    def spec_for(self, run_id: str) -> dict | None:
        spec = self._load_specs().get(run_id)
        return spec if isinstance(spec, dict) else None

    def specs(self) -> dict:
        return self._load_specs()

    # ── 審計（G-A8/C2）─────────────────────────────────────────
    def audit(self, event: str, **fields) -> None:
        record = {
            "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "event": event,
            **fields,
        }
        try:
            if self._audit_path.exists() and self._audit_path.stat().st_size > _AUDIT_MAX_BYTES:
                self._audit_path.replace(self._audit_path.with_suffix(".log.1"))
            with self._audit_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        except OSError:
            pass
