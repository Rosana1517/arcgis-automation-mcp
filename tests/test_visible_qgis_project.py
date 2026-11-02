# -*- coding: utf-8 -*-
"""可見模式的「專案」語意：要開哪一個、以及有沒有東西被丟掉。

這一層是純路徑與字串判斷，不需要 QGIS——所以它該被單獨鎖住。兩個契約：

1. **只接受 QGIS 專案**（.qgs／.qgz）。可見模式跑的是 QGIS，把 .mxd 傳進去
   只會在 20 秒後以「載入不了專案」收場，不如當場講清楚。
2. **絕不寫回原檔**。因此「有變更被丟棄」必須有話可說——`discard_notice`
   在 dirty 時回一句話、乾淨時回空字串（沒改東西也跳警告＝訓練使用者忽略警告）。
"""
from __future__ import annotations

import os

import pytest

from arcgis_automation.visible_qgis_env import VisibleQgisError
from arcgis_automation.visible_qgis_project import (
    resolve_project_path,
    shutdown_notice,
)


# ── resolve_project_path ───────────────────────────────────────────────────


def test_empty_path_means_blank_project():
    """空字串＝空白專案，不是錯誤——那是可見模式的預設行為。"""
    assert resolve_project_path("") == ""


def test_existing_qgs_is_returned_as_absolute_path(tmp_path):
    project = tmp_path / "my.qgs"
    project.write_text("<qgis/>", encoding="utf-8")
    out = resolve_project_path(str(project))
    assert os.path.isabs(out)
    assert out.endswith("my.qgs")


def test_qgz_is_accepted_case_insensitively(tmp_path):
    """壓縮專案（.qgz）同樣是一級公民；Windows 上副檔名大小寫不該有差。"""
    import zipfile

    project = tmp_path / "打包.QGZ"
    with zipfile.ZipFile(project, "w") as bundle:
        bundle.writestr("打包.qgs", "<qgis projectname='x'/>")
    assert resolve_project_path(str(project)).endswith("打包.QGZ")


def test_arcgis_project_is_rejected_with_actionable_message(tmp_path):
    """使用者最可能犯的錯：把背景模式的 .mxd 留在同一欄。訊息要指出該填什麼。"""
    mxd = tmp_path / "地圖.mxd"
    mxd.write_text("fake", encoding="utf-8")
    with pytest.raises(VisibleQgisError) as excinfo:
        resolve_project_path(str(mxd))
    message = str(excinfo.value)
    assert ".qgs" in message and ".mxd" in message


def test_missing_project_file_is_rejected(tmp_path):
    """存在性要當場驗：等到 QGIS 開起來才發現，使用者已經等了 20 秒。"""
    with pytest.raises(VisibleQgisError) as excinfo:
        resolve_project_path(str(tmp_path / "nope.qgs"))
    assert "找不到 QGIS 專案檔" in str(excinfo.value)


def test_file_that_is_not_a_project_is_rejected_before_launch(tmp_path):
    """壞掉的專案會讓 QGIS 彈 modal、連 `--code` 都不執行。

    實測（2026-11-01）：這種情況 driver 一句話都跑不到，host 只能等 60 秒
    逾時，然後報「可能是版本不支援 --code」——完全誤導。所以要在啟動前就擋。
    """
    broken = tmp_path / "broken.qgs"
    broken.write_text("這不是 XML\n", encoding="utf-8")
    with pytest.raises(VisibleQgisError) as excinfo:
        resolve_project_path(str(broken))
    assert "不像 QGIS 專案" in str(excinfo.value)


def test_qgz_that_is_not_a_zip_is_rejected(tmp_path):
    fake = tmp_path / "fake.qgz"
    fake.write_bytes(b"PK not really a zip")
    with pytest.raises(VisibleQgisError) as excinfo:
        resolve_project_path(str(fake))
    assert "不像 QGIS 專案" in str(excinfo.value)


def test_real_qgz_archive_is_accepted(tmp_path):
    """壓縮專案是 zip 內含 .qgs；不能因為它是二進位就誤判成壞檔。"""
    import zipfile

    archive = tmp_path / "ok.qgz"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr("ok.qgs", "<qgis projectname='x'/>")
    assert resolve_project_path(str(archive)).endswith("ok.qgz")


# ── shutdown_notice ────────────────────────────────────────────────────────


def test_clean_project_says_nothing():
    """沒改東西就不要講話——否則使用者會學會忽略這類警告。"""
    assert shutdown_notice({"closed_by": "not_started"}) == ""
    assert shutdown_notice({"closed_by": "graceful",
                            "project": {"dirty": False, "file": "P:/a.qgs"}}) == ""
    assert shutdown_notice({"closed_by": "graceful", "project": {}}) == ""


def test_unknown_project_state_is_loud():
    """「不知道存了沒有」必須吵，不能當成「沒事」。

    這條釘住的是真機踩到的資料遺失：關窗逾時被 taskkill，driver 沒回報，
    上層收到空字典 → 靜默 → 使用者以為一切正常，實際變更已經沒了。
    """
    for closed_by in ("taskkill", "graceful", ""):
        notice = shutdown_notice({"closed_by": closed_by, "project": None})
        assert "無法確認" in notice, (closed_by, notice)


def test_dirty_project_reports_the_file_that_was_not_saved():
    notice = shutdown_notice({"project": {"dirty": True, "file": "P:/a.qgs"}})
    assert "P:/a.qgs" in notice
    assert "沒有存回" in notice
    assert "存回專案" in notice  # 要指出是「沒勾選」，不是「壞掉了」


def test_dirty_blank_project_explains_what_is_lost():
    """空白專案也可能 dirty（加了圖層）；不能因為沒有檔名就靜默。

    原本用「該專案」當 fallback，句子會變成「沒有存回 該專案」——中文不該
    有那個空格；而且對空白專案講「你的變更」，會讓一步都沒動的使用者去找
    一個不存在的操作（畫面上那些圖層是自動化加的）。
    """
    notice = shutdown_notice({"project": {"dirty": True, "file": ""}})
    assert "空白專案" in notice and "沒有存檔" in notice
    assert "圖層" in notice       # 指出消失的是什麼
    assert "存回專案" in notice   # 指出下次怎麼留住
    assert "該專案" not in notice  # fallback 的怪句子不能回來


def test_saved_project_names_the_backup_file():
    """存回去了就要講備份在哪——那是使用者唯一的退路。"""
    notice = shutdown_notice({"project": {
        "dirty": True, "file": "P:/a.qgs", "saved": True,
        "backup": "P:/a.backup-20261101-133600.qgs",
        "file_version": "3.44.15-Solothurn", "app_version": "3.44.15-Solothurn"}})
    assert "已把變更存回" in notice
    assert "a.backup-20261101-133600.qgs" in notice
    assert "舊版" not in notice  # 同版本不該嚇人


def test_version_upgrade_is_reported():
    """存檔會把專案升到當前 QGIS 格式，舊版之後可能打不開——這件事要說。"""
    notice = shutdown_notice({"project": {
        "dirty": True, "file": "P:/a.qgs", "saved": True, "backup": "P:/a.bak.qgs",
        "file_version": "3.28.3-Firenze", "app_version": "3.44.15-Solothurn"}})
    assert "3.28.3-Firenze" in notice and "3.44.15-Solothurn" in notice
    assert "舊版" in notice and "備份" in notice


def test_patch_level_difference_is_not_a_version_warning():
    """3.44.5 → 3.44.15 是同一個格式，不該跳版本警告。"""
    notice = shutdown_notice({"project": {
        "dirty": True, "file": "P:/a.qgs", "saved": True, "backup": "P:/a.bak.qgs",
        "file_version": "3.44.5", "app_version": "3.44.15-Solothurn"}})
    assert "舊版" not in notice


def test_backup_failure_blocks_the_write():
    """備份失敗就不寫——沒有退路的寫入等於不可逆，寧可這次不存。"""
    notice = shutdown_notice({"project": {
        "dirty": True, "file": "P:/a.qgs", "saved": False,
        "save_reason": "backup_failed", "error": "拒絕存取"}})
    assert "備份原檔失敗" in notice and "拒絕存取" in notice


def test_write_failure_still_points_at_the_backup():
    notice = shutdown_notice({"project": {
        "dirty": True, "file": "P:/a.qgs", "saved": False,
        "save_reason": "write_failed", "backup": "P:/a.bak.qgs"}})
    assert "失敗" in notice and "a.bak.qgs" in notice
