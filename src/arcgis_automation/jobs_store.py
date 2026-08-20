"""Job/Session 持久化層。spec: arcgis-automation-v1-spec.md Child Issue #1。

只管資料存取，不知道 arcpy 或 LLM 的存在（見 ARCH.md 第 6 節分層原則）。
"""
from __future__ import annotations

import contextlib
import json
import sqlite3
import uuid
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# 具名常數取代裸字串狀態值，打字錯誤會在載入時就被 Python 抓到，而不是變成一筆髒資料。
ADAPTER_ARCPY_PRO = "arcpy_pro"
ADAPTER_ARCPY_LEGACY = "arcpy_legacy"

_DEFAULT_DB_PATH = Path.home() / ".arcgis-automation" / "jobs.db"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    job_id            TEXT PRIMARY KEY,
    project_path      TEXT NOT NULL,
    adapter_used      TEXT NOT NULL,
    requirement_spec  TEXT NOT NULL,
    created_at        TEXT NOT NULL,
    updated_at        TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS revisions (
    revision_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id         TEXT NOT NULL REFERENCES jobs(job_id),
    committed_at   TEXT NOT NULL,
    change_summary TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS pending_changes (
    job_id        TEXT PRIMARY KEY REFERENCES jobs(job_id),
    change_token  TEXT NOT NULL,
    change_spec   TEXT NOT NULL,
    proposed_at   TEXT NOT NULL
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class JobsStore:
    """一個 SQLite-backed 的 Job/Session store。

    每個實例綁定一個 db 檔案路徑；v1 預設路徑是 ~/.arcgis-automation/jobs.db，
    但建構子接受自訂路徑，方便測試用 tmp_path 隔離，不動到使用者的真實資料庫。
    """

    def __init__(self, db_path: Path | str = _DEFAULT_DB_PATH) -> None:
        self._db_path = Path(db_path)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._transaction() as conn:
            conn.executescript(_SCHEMA)

    @contextlib.contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        """開一條連線、包成交易、結束時一定關閉。

        sqlite3.Connection 的 context manager 只負責 commit/rollback，不會關閉連線——
        每次呼叫都開新連線卻不關,長時間執行會累積未釋放的檔案控制代碼,在 Windows 上
        容易撞到檔案鎖定問題,所以外面再包一層 contextlib.closing 確保連線一定被關閉。
        """
        conn = sqlite3.connect(self._db_path)
        with contextlib.closing(conn), conn:
            yield conn

    def create_job(
        self,
        project_path: str,
        adapter_used: str,
        requirement_spec: dict[str, Any],
    ) -> str:
        job_id = str(uuid.uuid4())
        now = _now()
        with self._transaction() as conn:
            conn.execute(
                """
                INSERT INTO jobs (job_id, project_path, adapter_used, requirement_spec,
                                   created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (job_id, project_path, adapter_used, json.dumps(requirement_spec), now, now),
            )
        return job_id

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        with self._transaction() as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute("SELECT * FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
            if row is None:
                return None

            revision_rows = conn.execute(
                "SELECT revision_id, committed_at, change_summary FROM revisions "
                "WHERE job_id = ? ORDER BY revision_id ASC",
                (job_id,),
            ).fetchall()

        return {
            "job_id": row["job_id"],
            "project_path": row["project_path"],
            "adapter_used": row["adapter_used"],
            "requirement_spec": json.loads(row["requirement_spec"]),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "revisions": [
                {
                    "revision_id": r["revision_id"],
                    "committed_at": r["committed_at"],
                    "change_summary": r["change_summary"],
                }
                for r in revision_rows
            ],
        }

    def record_revision(self, job_id: str, change_summary: str) -> int:
        """寫入一筆修改紀錄，回傳新建立的 revision_id（confirm_commit 要把它回傳給呼叫端）。"""
        now = _now()
        with self._transaction() as conn:
            cursor = conn.execute(
                "INSERT INTO revisions (job_id, committed_at, change_summary) VALUES (?, ?, ?)",
                (job_id, now, change_summary),
            )
            conn.execute("UPDATE jobs SET updated_at = ? WHERE job_id = ?", (now, job_id))
            revision_id = cursor.lastrowid
        assert revision_id is not None  # AUTOINCREMENT 主鍵，INSERT 成功後必有值
        return revision_id

    def set_pending_change(self, job_id: str, change_spec: dict[str, Any]) -> str:
        """寫入/覆蓋這個 job 的待確認變更，回傳新的 change_token。

        job_id 是 pending_changes 的 PRIMARY KEY，所以 REPLACE 天然滿足
        「一個 job 同時只有一筆待確認變更、新的覆蓋舊的」這條 spec 規則。
        """
        change_token = str(uuid.uuid4())
        with self._transaction() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO pending_changes
                    (job_id, change_token, change_spec, proposed_at)
                VALUES (?, ?, ?, ?)
                """,
                (job_id, change_token, json.dumps(change_spec), _now()),
            )
        return change_token

    def get_pending_change(self, job_id: str) -> dict[str, Any] | None:
        with self._transaction() as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                "SELECT * FROM pending_changes WHERE job_id = ?", (job_id,)
            ).fetchone()
        if row is None:
            return None
        return {
            "job_id": row["job_id"],
            "change_token": row["change_token"],
            "change_spec": json.loads(row["change_spec"]),
            "proposed_at": row["proposed_at"],
        }

    def clear_pending_change(self, job_id: str) -> None:
        with self._transaction() as conn:
            conn.execute("DELETE FROM pending_changes WHERE job_id = ?", (job_id,))
