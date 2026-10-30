# -*- coding: utf-8 -*-
"""RunStore 的備份／還原（P0-6）。

UX 審計 2026-10-29 第 6 條：同一產品裡兩套審計存儲的可靠性不對等——
`jobs_store` 有 `_backup_before_write` + `restore_from_backup`，而
`run_store` 對 `backup|.bak|copy2` **命中 0 次**。偏偏 `runs.db` 才是
網頁控制台唯一在寫的審計本體，壞了就沒有任何復原路徑。

本檔釘住三件事：
1. 每個行程第一次寫入前留一份 `.bak`（全新庫不備份，沒有東西可備）；
2. 主檔損毀後能從 `.bak` 還原出歷史；
3. 備份本身壞掉時**拒絕還原**且不覆蓋現場——寧可回報無法還原，也不能用
   同樣壞掉的檔蓋掉事故證據。
"""
from __future__ import annotations

from arcgis_automation.run_store import RunStoreRepository


def test_new_database_is_not_backed_up(tmp_path):
    """全新庫：沒有東西可備份，不該產生空 .bak。"""
    RunStoreRepository(tmp_path / "runs.db")
    assert not (tmp_path / "runs.db.bak").exists()


def test_backup_is_taken_when_next_session_opens_existing_database(tmp_path):
    db = tmp_path / "runs.db"
    first = RunStoreRepository(db)
    run_id = first.create_run("proj", "digest", "qgis")
    assert not (tmp_path / "runs.db.bak").exists()   # 第一行程開庫時檔案還不存在

    RunStoreRepository(db)                           # 第二行程：開庫即快照
    assert (tmp_path / "runs.db.bak").exists()

    # 備份本身必須是「讀得出來、且有 RunStore 核心表」的 SQLite
    restored = RunStoreRepository(tmp_path / "runs.db.bak")
    assert [r["run_id"] for r in restored.list_runs()] == [run_id]


def test_restore_recovers_history_after_corruption(tmp_path):
    db = tmp_path / "runs.db"
    run_id = RunStoreRepository(db).create_run("proj", "digest", "qgis")
    session = RunStoreRepository(db)
    assert session.backup_path.exists()

    db.write_bytes(b"this is not a sqlite database" * 64)   # 模擬主檔損毀
    assert session.restore_from_backup() is True

    assert [r["run_id"] for r in RunStoreRepository(db).list_runs()] == [run_id]


def test_restore_without_backup_returns_false(tmp_path):
    store = RunStoreRepository(tmp_path / "runs.db")
    assert store.restore_from_backup() is False


def test_restore_refuses_corrupt_backup_and_keeps_live_database(tmp_path):
    db = tmp_path / "runs.db"
    run_id = RunStoreRepository(db).create_run("proj", "digest", "qgis")
    session = RunStoreRepository(db)
    session.backup_path.write_bytes(b"garbage backup")      # 備份也壞了

    assert session.restore_from_backup() is False
    # 現場不得被蓋掉：壞備份不能拿來覆寫唯一還讀得出來的資料
    assert [r["run_id"] for r in session.list_runs()] == [run_id]
