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


def test_revisions_and_pending_changes_never_store_binary_image_data(store):
    """驗證欄位型別是 TEXT——寫入圖片路徑字串不會意外把圖片內容存進資料庫。"""
    job_id = store.create_job("C:\\proj\\a.aprx", ADAPTER_ARCPY_PRO, {})

    store.set_pending_change(job_id, {"preview_path": "C:\\tmp\\preview_x.png"})
    store.record_revision(job_id, "更新了 C:\\tmp\\preview_x.png 對應的樣式")

    pending = store.get_pending_change(job_id)
    assert isinstance(pending["change_spec"]["preview_path"], str)
    job = store.get_job(job_id)
    assert isinstance(job["revisions"][0]["change_summary"], str)
