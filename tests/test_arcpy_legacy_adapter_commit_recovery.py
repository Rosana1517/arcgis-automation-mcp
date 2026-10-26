"""spec: arcgis-automation-v1-spec.md Child Issue #5，PRD 2026-08-25 錯誤復原機制。

從 test_arcpy_legacy_adapter.py 拆出來——原檔案加上這兩個測試後超過 300 行上限
（見 ARCH.md 第 11 節檔案上限規則），這兩個測試專門測 confirm_commit 寫入最終
檔案失敗時的還原邏輯，切出獨立檔案不影響原檔案其他測試的可讀性。
"""
from __future__ import annotations

import re
import shutil
from pathlib import Path
from unittest import mock

import pytest

from arcgis_automation.adapters.arcpy_legacy_adapter import (
    ArcMapLegacyAdapter,
    CommitWriteError,
)


def _make_fake_arcpy(layer_names: list[str]):
    layers = []
    for n in layer_names:
        layer = mock.Mock()
        layer.name = n
        layer.labelClasses = [mock.Mock()]
        layers.append(layer)

    df = mock.Mock()
    fake_mapping = mock.Mock()
    fake_mapping.MapDocument.return_value = mock.Mock()
    fake_mapping.ListDataFrames.return_value = [df]
    fake_mapping.ListLayers.return_value = layers

    fake_arcpy = mock.Mock()
    fake_arcpy.mapping = fake_mapping
    return fake_arcpy, fake_mapping, df, layers


def test_confirm_commit_restores_original_file_when_final_rename_fails(tmp_path):
    """PRD 2026-08-25 錯誤復原機制：.mxd 寫入失敗時要還原原檔，不能讓原檔憑空消失。

    既有的 confirm_commit 實作是「saveACopy 到暫存檔 -> os.remove(project_path)
    -> os.rename(tmp_path, project_path)」，如果 remove 已經執行、rename 才失敗，
    原檔案會完全消失、什麼都補救不回來——這裡模擬 rename 失敗，驗證原檔內容存活。
    """
    fake_arcpy, fake_mapping, _, _ = _make_fake_arcpy(["roads"])
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)
    mxd = fake_mapping.MapDocument.return_value
    target = tmp_path / "a.mxd"
    target.write_bytes(b"old content")

    def fake_save_a_copy(path: str) -> None:
        Path(path).write_bytes(b"new content")

    mxd.saveACopy.side_effect = fake_save_a_copy

    with mock.patch(
        "arcgis_automation.adapters.arcpy_legacy_adapter.os.rename",
        side_effect=OSError("simulated rename failure"),
    ):
        with pytest.raises(CommitWriteError):
            adapter.confirm_commit(
                str(target), {"action": "export_layout", "output_path": str(tmp_path / "x.pdf")}
            )

    assert target.exists()
    assert target.read_bytes() == b"old content"
    # 還原成功後備份檔沒必要留著，避免使用者誤以為 .bak 才是「安全版本」。
    assert not (tmp_path / "a.mxd.bak").exists()


def test_confirm_commit_keeps_backup_when_rename_and_restore_both_fail(tmp_path):
    """最壞情況：rename 失敗後連還原備份都失敗——這時 .bak 絕對不能被清掉，
    它是使用者唯一的救援線索，錯誤訊息也要講清楚備份放在哪。"""
    fake_arcpy, fake_mapping, _, _ = _make_fake_arcpy(["roads"])
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)
    mxd = fake_mapping.MapDocument.return_value
    target = tmp_path / "a.mxd"
    target.write_bytes(b"old content")

    def fake_save_a_copy(path: str) -> None:
        Path(path).write_bytes(b"new content")

    mxd.saveACopy.side_effect = fake_save_a_copy

    real_copy2 = shutil.copy2

    def copy2_fails_on_restore(src: str, dst: str) -> None:
        # 第一次呼叫是「備份原檔」，要放行；第二次呼叫（還原）才模擬失敗。
        if src == str(target) + ".bak":
            raise OSError("simulated restore failure")
        real_copy2(src, dst)

    with mock.patch(
        "arcgis_automation.adapters.arcpy_legacy_adapter.os.rename",
        side_effect=OSError("simulated rename failure"),
    ), mock.patch(
        "arcgis_automation.adapters.arcpy_legacy_adapter.shutil.copy2",
        side_effect=copy2_fails_on_restore,
    ):
        with pytest.raises(CommitWriteError, match=re.escape(str(target) + ".bak")):
            adapter.confirm_commit(
                str(target), {"action": "export_layout", "output_path": str(tmp_path / "x.pdf")}
            )

    # 還原本身也失敗了——target 停在「已刪除」狀態沒辦法補救，.bak 是唯一救援
    # 線索，絕對不能被清掉。
    assert (tmp_path / "a.mxd.bak").exists()
    assert (tmp_path / "a.mxd.bak").read_bytes() == b"old content"


def test_confirm_commit_disables_relative_paths_before_save(tmp_path):
    """2026-10-23 真機實證：saveACopy 到暫存目錄時 ArcMap 會按暫存檔位置重算相對
    路徑，rename 回原位後所有圖層 dataSource 被污染成 ..\\..\\Desktop\\Project 2
    形態（每輪開+存累加一層），後續 GP action 即 ERROR 000732。保存前必須關閉
    相對路徑儲存——tests/realmachine_*.py 驗收腳本早已一律如此（demo 報告 §4.2）。
    """
    fake_arcpy, fake_mapping, _, _ = _make_fake_arcpy(["roads"])
    adapter = ArcMapLegacyAdapter(arcpy_module=fake_arcpy)
    mxd = fake_mapping.MapDocument.return_value
    target = tmp_path / "a.mxd"
    target.write_bytes(b"old content")
    mxd.saveACopy.side_effect = lambda path: Path(path).write_bytes(b"new content")

    result = adapter.confirm_commit(
        str(target), {"action": "export_layout", "output_path": str(tmp_path / "x.pdf")}
    )

    assert result["success"] is True
    assert mxd.relativePaths is False
