"""Job/Session 持久化層。spec: arcgis-automation-v1-spec.md Child Issue #1。

只管資料存取，不知道 arcpy 或 LLM 的存在（見 ARCH.md 第 6 節分層原則）。
"""
from __future__ import annotations

import contextlib
import json
import os
import shutil
import sqlite3
import uuid
from collections.abc import Callable, Iterator
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# 具名常數取代裸字串狀態值，打字錯誤會在載入時就被 Python 抓到，而不是變成一筆髒資料。
ADAPTER_ARCPY_PRO = "arcpy_pro"
ADAPTER_ARCPY_LEGACY = "arcpy_legacy"
# 雙棲第二引擎：QGIS（GDAL / qgis_process / PyQGIS 為運算核心，無 FlexNet 授權）。
# 引擎選擇邏輯見 engine_selection.py；對應 adapter 實作於 Phase 2 接線。
ADAPTER_QGIS = "qgis"

_DEFAULT_DB_PATH = Path.home() / ".arcgis-automation" / "jobs.db"


def _configured_default_db_path() -> Path:
    """取得可選的 DB 路徑覆寫，方便可攜式測試包避開不可寫入的家目錄。"""
    configured = os.environ.get("ARCGIS_JOBS_DB", "").strip()
    return Path(configured) if configured else _DEFAULT_DB_PATH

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

CREATE TABLE IF NOT EXISTS agent_audits (
    audit_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id         TEXT NOT NULL REFERENCES jobs(job_id),
    recorded_at    TEXT NOT NULL,
    audit_json     TEXT NOT NULL
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class JobsStoreCorruptionError(Exception):
    """jobs.db 與備份都無法還原時拋出。"""


class JobsStore:
    """SQLite-backed 的 Job/Session store。"""

    def __init__(self, db_path: Path | str | None = None, *, _init_schema: bool = True) -> None:
        self._db_path = Path(db_path) if db_path is not None else _configured_default_db_path()
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        # _init_schema=False 用來建立「只綁路徑、不碰 db 檔案」的輕量實例，
        # 專供 open_or_restore 在 db 已損毀時呼叫 restore_from_backup()——這時
        # 若照常 executescript 會立刻在損毀檔案上拋 DatabaseError，還沒機會還原。
        if _init_schema:
            with self._transaction() as conn:
                conn.execute("PRAGMA journal_mode = WAL")  # 多行程同時寫才不撞 locked
                conn.executescript(_SCHEMA)

    @property
    def _backup_path(self) -> Path:
        return self._db_path.with_name(self._db_path.name + ".bak")

    def _backup_before_write(self) -> None:
        """寫入前保留一份可復原備份——SQLite backup API，不是 shutil.copy2。
        copy2 在另一個行程交易進行中會抓到半寫入的主檔（pre-image 在 -journal 裡），
        存成壞 .bak 後下次啟動反而拿它蓋回 live DB；backup 取的是交易一致快照。
        """
        if not self._db_path.exists():
            return
        with contextlib.closing(sqlite3.connect(self._db_path, timeout=15)) as source, \
                contextlib.closing(sqlite3.connect(self._backup_path)) as target:
            source.backup(target)

    def restore_from_backup(self) -> None:
        """驗證備份完整後還原 jobs.db。"""
        if not self._backup_path.exists():
            raise JobsStoreCorruptionError(
                "jobs.db 已損毀，且找不到備份檔案可還原：%s" % self._backup_path
            )

        try:
            conn = sqlite3.connect(self._backup_path)
            with contextlib.closing(conn):
                result = conn.execute("PRAGMA integrity_check").fetchone()
        except sqlite3.DatabaseError as exc:
            raise JobsStoreCorruptionError(
                "jobs.db 已損毀，且備份檔案本身也無法讀取，不可回復：%s（%s）"
                % (self._backup_path, exc)
            ) from exc

        if result is None or result[0] != "ok":
            raise JobsStoreCorruptionError(
                "jobs.db 已損毀，且備份檔案本身完整性檢查失敗，不可回復：%s"
                % self._backup_path
            )

        shutil.copy2(self._backup_path, self._db_path)

    @contextlib.contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        """開一條連線、包成交易、結束時一定關閉。

        sqlite3.Connection 的 context manager 只負責 commit/rollback，不會關閉連線——
        每次呼叫都開新連線卻不關,長時間執行會累積未釋放的檔案控制代碼,在 Windows 上
        容易撞到檔案鎖定問題,所以外面再包一層 contextlib.closing 確保連線一定被關閉。

        timeout=15：多寫者競爭時寧可等鎖也不要立刻失敗——一筆 job 沒寫進去，事後
        就查不到那次執行。
        """
        conn = sqlite3.connect(self._db_path, timeout=15)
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
        self._backup_before_write()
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
            "agent_audits": self.get_agent_audits(job_id),
        }

    def record_agent_audit(self, job_id: str, audit: dict[str, Any]) -> int:
        """將 agent 決策紀錄綁定到 job，讓單次執行可完整還原。"""
        self._backup_before_write()
        with self._transaction() as conn:
            cursor = conn.execute(
                "INSERT INTO agent_audits (job_id, recorded_at, audit_json) VALUES (?, ?, ?)",
                (job_id, _now(), json.dumps(audit, ensure_ascii=False, sort_keys=True)),
            )
            audit_id = cursor.lastrowid
        assert audit_id is not None
        return audit_id

    def get_agent_audits(self, job_id: str) -> list[dict[str, Any]]:
        with self._transaction() as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT audit_id, recorded_at, audit_json FROM agent_audits "
                "WHERE job_id = ? ORDER BY audit_id ASC", (job_id,)
            ).fetchall()
        return [
            {"audit_id": row["audit_id"], "recorded_at": row["recorded_at"],
             **json.loads(row["audit_json"])}
            for row in rows
        ]

    def record_revision(self, job_id: str, change_summary: str) -> int:
        now = _now()
        self._backup_before_write()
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
        change_token = str(uuid.uuid4())
        self._backup_before_write()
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
        self._backup_before_write()
        with self._transaction() as conn:
            conn.execute("DELETE FROM pending_changes WHERE job_id = ?", (job_id,))


# 只對明確的 SQLite 損毀訊息執行備份還原；鎖定與 I/O 錯誤原樣上拋。
_CORRUPTION_MARKERS = (
    "file is not a database",
    "database disk image is malformed",
    "not a database",
)


def _looks_like_corruption(exc: sqlite3.DatabaseError) -> bool:
    message = str(exc).lower()
    return any(marker in message for marker in _CORRUPTION_MARKERS)


def open_or_restore(
    db_path: Path | str | None = None,
    *,
    log: Callable[[str], None] | None = None,
) -> JobsStore:
    """開啟 store；明確損毀時從 `.bak` 還原，暫時性錯誤不降級。"""

    def _emit(message: str) -> None:
        if log is not None:
            log(message)

    try:
        return JobsStore(db_path)
    except sqlite3.DatabaseError as exc:
        if not _looks_like_corruption(exc):
            raise
        _emit("偵測到 jobs.db 損毀，嘗試從備份還原…")
        recovery = JobsStore(db_path, _init_schema=False)
        recovery.restore_from_backup()  # 可能拋 JobsStoreCorruptionError（不可回復）
        _emit("已從備份還原 jobs.db（來源：%s）。" % recovery._backup_path)
        return JobsStore(db_path)
