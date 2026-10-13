"""spec: arcgis-automation-v1-spec.md Child Issue #1."""
from __future__ import annotations

import pytest

from arcgis_automation import jobs_store
from arcgis_automation.jobs_store import ADAPTER_ARCPY_LEGACY, ADAPTER_ARCPY_PRO


@pytest.fixture()
def store(tmp_path):
    """一個乾淨、指向暫存目錄的 store，測試之間互不干擾（不動到真實 ~/.arcgis-automation/jobs.db）。"""
    return jobs_store.JobsStore(tmp_path / "jobs.db")


def test_create_job_then_get_job_returns_same_data(store):
    job_id = store.create_job(
        project_path="C:\\proj\\city.aprx",
        adapter_used=ADAPTER_ARCPY_PRO,
        requirement_spec={"layers_needed": ["roads"]},
    )

    job = store.get_job(job_id)

    assert job is not None
    assert job["job_id"] == job_id
    assert job["project_path"] == "C:\\proj\\city.aprx"
    assert job["adapter_used"] == ADAPTER_ARCPY_PRO
    assert job["requirement_spec"] == {"layers_needed": ["roads"]}
    assert job["created_at"] == job["updated_at"]


def test_get_job_for_unknown_id_returns_none_not_exception(store):
    assert store.get_job("does-not-exist") is None


def test_db_file_and_tables_are_created_on_first_call(tmp_path):
    db_path = tmp_path / "nested" / "jobs.db"
    assert not db_path.exists()

    store = jobs_store.JobsStore(db_path)
    store.create_job(
        project_path="C:\\proj\\a.mxd",
        adapter_used=ADAPTER_ARCPY_LEGACY,
        requirement_spec={},
    )

    assert db_path.exists()


def test_record_revision_twice_appends_two_rows_and_bumps_updated_at(store):
    job_id = store.create_job("C:\\proj\\a.aprx", ADAPTER_ARCPY_PRO, {})
    created = store.get_job(job_id)["updated_at"]

    store.record_revision(job_id, "加了道路圖層")
    store.record_revision(job_id, "改了比例尺")

    job = store.get_job(job_id)
    assert job["updated_at"] >= created
    assert len(job["revisions"]) == 2
    assert job["revisions"][0]["change_summary"] == "加了道路圖層"
    assert job["revisions"][1]["change_summary"] == "改了比例尺"


def test_set_pending_change_twice_keeps_only_the_latest(store):
    """一個 job 同時只能有一筆待確認變更——第二次覆蓋第一次,不是累加。"""
    job_id = store.create_job("C:\\proj\\a.aprx", ADAPTER_ARCPY_PRO, {})

    store.set_pending_change(job_id, {"action": "set_label"})
    token_2 = store.set_pending_change(job_id, {"action": "set_symbology"})

    pending = store.get_pending_change(job_id)
    assert pending is not None
    assert pending["change_token"] == token_2
    assert pending["change_spec"] == {"action": "set_symbology"}


def test_get_pending_change_for_job_with_none_returns_none(store):
    job_id = store.create_job("C:\\proj\\a.aprx", ADAPTER_ARCPY_PRO, {})
    assert store.get_pending_change(job_id) is None


def test_clear_pending_change_removes_it(store):
    job_id = store.create_job("C:\\proj\\a.aprx", ADAPTER_ARCPY_PRO, {})
    store.set_pending_change(job_id, {"action": "set_label"})

    store.clear_pending_change(job_id)

    assert store.get_pending_change(job_id) is None


def test_agent_audit_is_persisted_and_returned_with_job(store):
    job_id = store.create_job("C:\\proj\\a.mxd", ADAPTER_ARCPY_LEGACY, {})
    audit = {"node_id": "security", "role": "Security Engineer", "blocked": False,
             "input_sha256": "abc"}
    audit_id = store.record_agent_audit(job_id, audit)
    assert audit_id > 0
    assert store.get_agent_audits(job_id)[0]["role"] == "Security Engineer"
    assert store.get_job(job_id)["agent_audits"][0]["input_sha256"] == "abc"


def test_revisions_and_pending_changes_never_store_binary_image_data(store):
    """驗證欄位型別是 TEXT——寫入圖片路徑字串不會意外把圖片內容存進資料庫。"""
    job_id = store.create_job("C:\\proj\\a.aprx", ADAPTER_ARCPY_PRO, {})

    store.set_pending_change(job_id, {"preview_path": "C:\\tmp\\preview_x.png"})
    store.record_revision(job_id, "更新了 C:\\tmp\\preview_x.png 對應的樣式")

    pending = store.get_pending_change(job_id)
    assert isinstance(pending["change_spec"]["preview_path"], str)
    job = store.get_job(job_id)
    assert isinstance(job["revisions"][0]["change_summary"], str)


# --- 錯誤復原機制（PRD 2026-08-25 新增）：寫入前自動備份 ---------------------------


def test_write_operation_creates_backup_of_previous_db_state(tmp_path):
    """每次寫入交易前，先把目前的 db 檔案內容複製成 .bak——備份內容應該是
    「這次寫入之前」的狀態，而不是這次寫入之後的狀態。"""
    db_path = tmp_path / "jobs.db"
    backup_path = tmp_path / "jobs.db.bak"
    store = jobs_store.JobsStore(db_path)

    # __init__ 已經透過 executescript 建立 db 檔案本身（只有空 schema），所以第一次
    # create_job 呼叫時就已經有東西可備份，備份內容應該是「還沒有任何 job」的狀態。
    job_id_1 = store.create_job("C:\\proj\\a.aprx", ADAPTER_ARCPY_PRO, {})
    assert backup_path.exists()
    assert jobs_store.JobsStore(backup_path).get_job(job_id_1) is None

    store.create_job("C:\\proj\\b.aprx", ADAPTER_ARCPY_PRO, {})

    assert backup_path.exists()
    backup_store = jobs_store.JobsStore(backup_path)
    assert backup_store.get_job(job_id_1) is not None


def test_record_revision_set_pending_change_clear_pending_change_all_trigger_backup(tmp_path):
    db_path = tmp_path / "jobs.db"
    backup_path = tmp_path / "jobs.db.bak"
    store = jobs_store.JobsStore(db_path)
    job_id = store.create_job("C:\\proj\\a.aprx", ADAPTER_ARCPY_PRO, {})

    store.record_revision(job_id, "改動 1")
    assert backup_path.exists()
    backup_path.unlink()

    store.set_pending_change(job_id, {"action": "set_label"})
    assert backup_path.exists()
    backup_path.unlink()

    store.clear_pending_change(job_id)
    assert backup_path.exists()


def test_restore_from_backup_recovers_job_after_db_file_corrupted(tmp_path):
    db_path = tmp_path / "jobs.db"
    store = jobs_store.JobsStore(db_path)
    job_id = store.create_job("C:\\proj\\a.aprx", ADAPTER_ARCPY_PRO, {})
    # 再寫一次，讓 .bak 確實存在（.bak 是這次寫入前的狀態，含第一筆 job）。
    store.record_revision(job_id, "test revision")

    # 模擬 jobs.db 損毀（例如程序被中斷寫到一半）。
    db_path.write_bytes(b"corrupted garbage, not a sqlite file")

    store.restore_from_backup()

    restored_store = jobs_store.JobsStore(db_path)
    assert restored_store.get_job(job_id) is not None


def test_restore_from_backup_raises_when_no_backup_exists(tmp_path):
    db_path = tmp_path / "jobs.db"
    store = jobs_store.JobsStore(db_path)  # 從沒寫入過，沒有 .bak 可用

    with pytest.raises(jobs_store.JobsStoreCorruptionError):
        store.restore_from_backup()


def test_restore_from_backup_raises_when_backup_itself_is_corrupt(tmp_path):
    db_path = tmp_path / "jobs.db"
    backup_path = tmp_path / "jobs.db.bak"
    store = jobs_store.JobsStore(db_path)
    store.create_job("C:\\proj\\a.aprx", ADAPTER_ARCPY_PRO, {})
    backup_path.write_bytes(b"not a valid sqlite file either")

    with pytest.raises(jobs_store.JobsStoreCorruptionError):
        store.restore_from_backup()


# --- open_or_restore：開啟時偵測損毀就自動還原（SPEC 01） -------------------------


def test_open_or_restore_returns_usable_store_for_healthy_db(tmp_path):
    """db 完好時，open_or_restore 就是一個普通的開啟，資料照樣讀得到。"""
    db_path = tmp_path / "jobs.db"
    store = jobs_store.JobsStore(db_path)
    job_id = store.create_job("C:\\proj\\a.aprx", ADAPTER_ARCPY_PRO, {})

    reopened = jobs_store.open_or_restore(db_path)

    assert reopened.get_job(job_id) is not None


def test_open_or_restore_auto_restores_corrupted_db_from_backup(tmp_path):
    """db 損毀但有完好 .bak 時，open_or_restore 自動還原，救回 .bak 裡的 job。"""
    db_path = tmp_path / "jobs.db"
    store = jobs_store.JobsStore(db_path)
    job_id = store.create_job("C:\\proj\\a.aprx", ADAPTER_ARCPY_PRO, {})
    store.record_revision(job_id, "test revision")  # 讓 .bak 存在且含這筆 job

    db_path.write_bytes(b"corrupted garbage, not a sqlite file")

    logs: list[str] = []
    restored = jobs_store.open_or_restore(db_path, log=logs.append)

    assert restored.get_job(job_id) is not None
    assert any("還原" in line for line in logs)


def test_open_or_restore_raises_corruption_error_when_no_backup(tmp_path):
    """db 損毀又沒有 .bak：明確拋 JobsStoreCorruptionError，不得靜默換成空白 db。"""
    db_path = tmp_path / "jobs.db"
    jobs_store.JobsStore(db_path)  # 建了 db 但從沒寫入 → 沒有 .bak
    db_path.write_bytes(b"corrupted garbage, not a sqlite file")

    with pytest.raises(jobs_store.JobsStoreCorruptionError):
        jobs_store.open_or_restore(db_path)


def test_open_or_restore_raises_when_backup_also_corrupt(tmp_path):
    """db 損毀、.bak 本身也損毀：不可回復，明確拋 JobsStoreCorruptionError。"""
    db_path = tmp_path / "jobs.db"
    backup_path = tmp_path / "jobs.db.bak"
    store = jobs_store.JobsStore(db_path)
    store.create_job("C:\\proj\\a.aprx", ADAPTER_ARCPY_PRO, {})

    db_path.write_bytes(b"corrupted garbage")
    backup_path.write_bytes(b"also corrupt")

    with pytest.raises(jobs_store.JobsStoreCorruptionError):
        jobs_store.open_or_restore(db_path)


def test_open_or_restore_does_not_restore_on_transient_error(tmp_path, monkeypatch):
    """db 被鎖定這類暫時性 DatabaseError 不算損毀：原樣上拋，不得拿較舊 .bak
    覆蓋一顆其實健康、只是當下打不開的 db（否則會靜默回退最後一次寫入）。"""
    import sqlite3

    db_path = tmp_path / "jobs.db"
    store = jobs_store.JobsStore(db_path)
    job_id = store.create_job("C:\\proj\\a.aprx", ADAPTER_ARCPY_PRO, {})
    store.record_revision(job_id, "健康資料，不該被舊備份蓋掉")

    # 讓開啟時拋出「非損毀」的 DatabaseError（模擬 db 被鎖定）。
    real_init = jobs_store.JobsStore.__init__

    def fake_init(self, path=None, *, _init_schema=True):
        if _init_schema:
            raise sqlite3.OperationalError("database is locked")
        real_init(self, path, _init_schema=_init_schema)

    monkeypatch.setattr(jobs_store.JobsStore, "__init__", fake_init)

    with pytest.raises(sqlite3.OperationalError):
        jobs_store.open_or_restore(db_path)
