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
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class JobsStoreCorruptionError(Exception):
    """jobs.db 損毀，且 .bak 備份也無法拿來還原時拋出。

    對應 PRD 2026-08-25「錯誤復原機制」的錯誤狀態：「備份也壞掉才視為不可回復
    （明確告知使用者，不靜默建立空白資料庫蓋過去）」——不能吞掉這個情況、
    也不能悄悄用一個空白 db 取代，讓使用者以為資料還在。
    """


class JobsStore:
    """一個 SQLite-backed 的 Job/Session store。

    每個實例綁定一個 db 檔案路徑；v1 預設路徑是 ~/.arcgis-automation/jobs.db，
    但建構子接受自訂路徑，方便測試用 tmp_path 隔離，不動到使用者的真實資料庫。
    """

    def __init__(self, db_path: Path | str | None = None, *, _init_schema: bool = True) -> None:
        self._db_path = Path(db_path) if db_path is not None else _configured_default_db_path()
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        # _init_schema=False 用來建立「只綁路徑、不碰 db 檔案」的輕量實例，
        # 專供 open_or_restore 在 db 已損毀時呼叫 restore_from_backup()——這時
        # 若照常 executescript 會立刻在損毀檔案上拋 DatabaseError，還沒機會還原。
        if _init_schema:
            with self._transaction() as conn:
                conn.executescript(_SCHEMA)

    @property
    def _backup_path(self) -> Path:
        return self._db_path.with_name(self._db_path.name + ".bak")

    def _backup_before_write(self) -> None:
        """寫入交易前，把目前的 db 檔案複製成 `.bak`。

        單一使用者、低寫入量的工具，用「每次寫入前整檔複製」這種最簡單的做法
        就夠了，不需要 diff/多版本備份這類過度設計——db 檔案本身通常不大，
        複製一次的成本可忽略。`exists()` 這個 guard 正常流程下不會擋到什麼
        （`__init__` 的 `executescript` 已經是一次真正的 commit，db 檔案在第一次
        呼叫這裡之前就存在），保留只是防禦 db 檔案被外部意外刪除的極端情況。
        """
        if self._db_path.exists():
            shutil.copy2(self._db_path, self._backup_path)

    def restore_from_backup(self) -> None:
        """從 `.bak` 還原 jobs.db，供呼叫端在偵測到 db 損毀時使用。

        還原前先用 `PRAGMA integrity_check` 驗證備份本身是完整的 SQLite 檔案——
        如果連備份都壞了才悄悄複製過去，使用者會以為資料救回來了，實際上換了
        一顆一樣壞的檔案，比明確報錯更糟。備份不存在或備份本身損毀，兩種情況
        都對應 PRD 的「備份也壞掉才視為不可回復」，統一拋 JobsStoreCorruptionError。
        """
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
        }

    def record_revision(self, job_id: str, change_summary: str) -> int:
        """寫入一筆修改紀錄，回傳新建立的 revision_id（confirm_commit 要把它回傳給呼叫端）。"""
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
        """寫入/覆蓋這個 job 的待確認變更，回傳新的 change_token。

        job_id 是 pending_changes 的 PRIMARY KEY，所以 REPLACE 天然滿足
        「一個 job 同時只有一筆待確認變更、新的覆蓋舊的」這條 spec 規則。
        """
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


# SQLite 對「檔案內容根本不是資料庫／頁面損壞」時的訊息特徵。只有這類才代表
# db 真的損毀、值得拿 .bak 還原；database is locked / disk I/O error / disk full
# 這些同屬 DatabaseError 但是暫時性狀況，拿較舊的 .bak 蓋過去會靜默回退掉最後
# 一次寫入，違反「錯誤不可靜默降級」原則，所以要放行讓它照原樣往上拋。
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
    """開啟 JobsStore；db 檔案若「真的損毀」，自動嘗試從 `.bak` 還原後再開啟。

    正常路徑就是一個普通的 `JobsStore(db_path)`。只有開啟當下 SQLite 判定檔案
    內容損毀（訊息符合 `_CORRUPTION_MARKERS`）時，才走還原：用一個
    `_init_schema=False` 的輕量實例呼叫 `restore_from_backup()`，成功就重新正常
    開啟；失敗（沒有 `.bak`、或 `.bak` 本身也壞了）就讓 `JobsStoreCorruptionError`
    往上拋，**絕不**靜默用一個空白 db 蓋過去（PRD「不靜默建立空白資料庫覆蓋」）。

    暫時性的 `DatabaseError`（db 被鎖定、磁碟 I/O 錯誤等）不屬於損毀——原樣往上
    拋，不能拿較舊的 `.bak` 覆蓋一顆其實健康、只是當下打不開的 db。
    """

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
