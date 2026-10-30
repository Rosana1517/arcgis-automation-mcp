"""SPEC v2.5 durable Run Store（SQLite 第一版）。"""
from __future__ import annotations

import contextlib
import json
import shutil
import sqlite3
import time
from pathlib import Path
from typing import Iterator
from uuid import uuid4

from arcgis_automation.application_contracts import ApplicationEvent, utc_now

_BACKUP_SUFFIX = ".bak"


_MIGRATION_V1 = """
CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS runs (
 run_id TEXT PRIMARY KEY, project_id TEXT NOT NULL, status TEXT NOT NULL,
 plan_digest TEXT NOT NULL, runtime_id TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS run_events (
 event_id TEXT PRIMARY KEY, run_id TEXT NOT NULL, sequence INTEGER NOT NULL,
 schema_version TEXT NOT NULL, event_type TEXT NOT NULL, timestamp TEXT NOT NULL, payload_json TEXT NOT NULL,
 UNIQUE(run_id, sequence)
);
CREATE TABLE IF NOT EXISTS run_steps (
 run_id TEXT NOT NULL, step_id TEXT NOT NULL, status TEXT NOT NULL, input_fingerprint TEXT NOT NULL,
 output_refs_json TEXT NOT NULL, PRIMARY KEY(run_id, step_id)
);
"""


class RunStoreRepository:
    def __init__(self, db_path: Path | str) -> None:
        self._path = Path(db_path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._backup_done = False
        self._migrate()

    # ── 備份／還原（2026-10-29：與 jobs_store 對齊，見 _backup_before_write）──
    @property
    def backup_path(self) -> Path:
        """`<db>.bak`——與 jobs_store 同一套命名慣例。"""
        return self._path.with_name(self._path.name + _BACKUP_SUFFIX)

    def _backup_before_write(self) -> None:
        """本行程第一次寫入前留一份可復原備份（每個行程一次）。

        為什麼不照 jobs_store 那樣「每次寫入前都複製」：RunStore 每收一筆事件就
        寫一次，一個 run 至少 5 筆；每次複製整份 DB（實測 250KB）會把事件流拖成
        O(n²)，而事件流是產品的真實來源，拖慢它等於拖慢每一條 run。

        改用**每個行程開工前的狀態**留一份：代價只有一次，能還原歷史；代價是
        本行程新增的 run 不在備份內（比完全沒有復原路徑好，且與 jobs_store 的
        「寫入前快照」語義一致——只是粒度是行程而非單筆）。

        快照走 SQLite 的 backup API 而非 `copy2`：後者只複製主檔，異常終止後
        `-wal` 裡尚未 checkpoint 的事件會漏掉。
        """
        if self._backup_done:
            return
        self._backup_done = True
        if not self._path.exists() or self._path.stat().st_size == 0:
            return                                   # 全新庫沒東西可備份
        try:
            source = sqlite3.connect(self._path, timeout=15)
            try:
                target = sqlite3.connect(self.backup_path)
                try:
                    source.backup(target)            # 一致性快照（含 WAL 內容）
                finally:
                    target.close()
            finally:
                source.close()
        except sqlite3.Error:
            pass                                     # 備份失敗不得阻止服務啟動

    def restore_from_backup(self) -> bool:
        """驗證備份可讀後還原；找不到備份或備份也壞回 False（絕不覆蓋現有檔）。

        先驗證再覆蓋：寧可回報「無法還原」，也不要用一個同樣壞掉的檔蓋掉
        現場證據——那會讓事故變成不可追查。
        """
        backup = self.backup_path
        if not backup.exists() or not _is_readable_run_store(backup):
            return False
        for suffix in ("-wal", "-shm"):
            side = self._path.with_name(self._path.name + suffix)
            if side.exists():
                try:
                    side.unlink()
                except OSError:
                    pass
        shutil.copy2(backup, self._path)
        return True

    @contextlib.contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        # timeout=15：WAL 下多寫者（橋接輪詢／執行執行緒／診斷腳本）競爭時，
        # 寧可等鎖也不要立刻失敗——事件流是產品的真實來源，丟一筆就毀一條 run。
        connection = sqlite3.connect(self._path, timeout=15, isolation_level="IMMEDIATE")
        connection.row_factory = sqlite3.Row
        try:
            connection.execute("PRAGMA foreign_keys = ON")
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _write(self, action):
        """執行一次寫入交易；偶發的 OperationalError（唯讀／鎖）退避重試。

        Windows 上 WAL 的 -shm/-wal 在少數時機會被外部短暫鎖住，SQLite 會回
        `attempt to write a readonly database`。這不是資料錯誤，重試即可；
        不重試就會像 2026-10-17 復驗時那樣，整條 run 的事件被靜默丟掉。
        """
        self._backup_before_write()
        for attempt in range(4):
            try:
                with self._transaction() as connection:
                    return action(connection)
            except sqlite3.OperationalError:
                if attempt == 3:
                    raise
                time.sleep(0.05 * (2 ** attempt))
        return None  # pragma: no cover - 迴圈必然 return 或 raise

    def _migrate(self) -> None:
        def action(connection):
            connection.execute("PRAGMA journal_mode = WAL")
            connection.executescript(_MIGRATION_V1)
            connection.execute(
                "INSERT OR IGNORE INTO schema_migrations(version, applied_at) VALUES(1, ?)", (utc_now(),)
            )
        self._write(action)

    def create_run(self, project_id: str, plan_digest: str, runtime_id: str) -> str:
        run_id, now = str(uuid4()), utc_now()

        def action(connection):
            connection.execute(
                "INSERT INTO runs VALUES (?, ?, 'accepted', ?, ?, ?, ?)",
                (run_id, project_id, plan_digest, runtime_id, now, now),
            )
        self._write(action)
        return run_id

    def append_event(self, event: ApplicationEvent) -> bool:
        if event.run_id is None:
            raise ValueError("run event requires run_id")

        def action(connection):
            if connection.execute("SELECT 1 FROM runs WHERE run_id = ?", (event.run_id,)).fetchone() is None:
                raise KeyError("unknown run_id")
            existing = connection.execute("SELECT 1 FROM run_events WHERE event_id = ?", (event.event_id,)).fetchone()
            if existing is not None:
                return False
            expected = connection.execute(
                "SELECT COALESCE(MAX(sequence), 0) + 1 FROM run_events WHERE run_id = ?", (event.run_id,)
            ).fetchone()[0]
            if event.sequence != expected:
                raise ValueError("event sequence expected %d, received %d" % (expected, event.sequence))
            connection.execute(
                "INSERT INTO run_events VALUES (?, ?, ?, ?, ?, ?, ?)",
                (event.event_id, event.run_id, event.sequence, event.schema_version, event.event_type,
                 event.timestamp, json.dumps(event.payload, ensure_ascii=False, sort_keys=True)),
            )
            status = _status_from_event(event.event_type, event.payload)
            if status:
                connection.execute("UPDATE runs SET status = ?, updated_at = ? WHERE run_id = ?", (status, utc_now(), event.run_id))
            return True

        return self._write(action)

    def next_sequence(self, run_id: str) -> int:
        """該 run 下一個可用 sequence（MAX+1；無事件 → 1）。"""
        with self._transaction() as connection:
            return connection.execute(
                "SELECT COALESCE(MAX(sequence), 0) + 1 FROM run_events WHERE run_id = ?", (run_id,)
            ).fetchone()[0]

    def replay_events(self, run_id: str, after_sequence: int = 0) -> list[dict]:
        with self._transaction() as connection:
            rows = connection.execute(
                "SELECT * FROM run_events WHERE run_id = ? AND sequence > ? ORDER BY sequence", (run_id, after_sequence)
            ).fetchall()
        return [{**dict(row), "payload": json.loads(row["payload_json"])} for row in rows]

    def replay_events_many(self, run_ids: list[str], after_sequence: int = 0) -> dict[str, list[dict]]:
        """批量讀取多個 run 的事件（dict: run_id → 有序事件）。

        GUI 輪詢 /api/runs 要一次組裝 50 個 run 的歷史：逐個 replay_events
        等於每 run 開一條 SQLite 連接（Windows 上每次 connect+select ~35ms，
        51 次連接把輪詢響應拖到 5s+，流帶首屏空白同價）。批量版用一條 IN
        查詢、一次連接拿完，語義與 replay_events 完全一致（含 after_sequence）。
        """
        if not run_ids:
            return {}
        placeholders = ",".join("?" * len(run_ids))
        with self._transaction() as connection:
            rows = connection.execute(
                "SELECT * FROM run_events WHERE run_id IN (%s) AND sequence > ? "
                "ORDER BY run_id, sequence" % placeholders,
                (*run_ids, after_sequence),
            ).fetchall()
        out: dict[str, list[dict]] = {}
        for row in rows:
            out.setdefault(row["run_id"], []).append(
                {**dict(row), "payload": json.loads(row["payload_json"])})
        return out

    def checkpoint_step(self, run_id: str, step_id: str, status: str, input_fingerprint: str, output_refs: list[dict]) -> None:
        def action(connection):
            connection.execute(
                "INSERT OR REPLACE INTO run_steps VALUES (?, ?, ?, ?, ?)",
                (run_id, step_id, status, input_fingerprint, json.dumps(output_refs, ensure_ascii=False)),
            )
        self._write(action)

    def get_run(self, run_id: str) -> dict | None:
        with self._transaction() as connection:
            row = connection.execute("SELECT * FROM runs WHERE run_id = ?", (run_id,)).fetchone()
        return dict(row) if row else None

    def list_runs(self, limit: int = 50) -> list[dict]:
        """RunState 契約 Q5 的 run_id=null 情形：最近 run 摘要（新到舊）。"""
        with self._transaction() as connection:
            rows = connection.execute(
                "SELECT * FROM runs ORDER BY created_at DESC, rowid DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(row) for row in rows]


_TERMINAL_STATUSES = ("succeeded", "failed", "cancelled", "partial")


def _is_readable_run_store(path: Path) -> bool:
    """備份檔是不是一個「讀得出來、而且有 RunStore 兩張核心表」的 SQLite。

    只看檔案存在與大小不夠：中斷的複製會留下大小正常但 header 壞掉的檔。
    """
    try:
        connection = sqlite3.connect("file:%s?mode=ro" % path.as_posix(), uri=True)
    except sqlite3.Error:
        return False
    try:
        names = {row[0] for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
    except sqlite3.Error:
        return False
    finally:
        connection.close()
    return {"runs", "run_events"} <= names


def _status_from_event(event_type: str, payload: dict | None = None) -> str | None:
    """事件 → run 狀態推導。

    KF-018 修正：RunFinished 舊寫法一律推導 "succeeded"，會把
    FINISHED{status:"cancelled"} 翻回 succeeded——取消鏈最後一格失真。
    現在 RunFinished 讀 payload.status，落在合法終態集合內原樣回傳，
    未知或缺省回落 "failed"（比舊的恆 succeeded 安全：寧可把沒報告成功的
    結果視為失敗，也不把取消偽裝成成功）。
    """
    if event_type == "RunFinished":
        status = (payload or {}).get("status")
        return status if status in _TERMINAL_STATUSES else "failed"
    return {"RunStarted": "running", "Error": "failed", "CancelAcknowledged": "cancelled"}.get(event_type)
