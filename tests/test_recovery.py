import pytest

from arcgis_automation.recovery import RecoveryError, TemporaryOutputRecovery


def test_recovery_removes_only_existing_files_inside_temporary_root(tmp_path):
    root = tmp_path / "temp"
    root.mkdir()
    output = root / "partial.txt"
    output.write_text("partial", encoding="utf-8")
    result = TemporaryOutputRecovery(root).cleanup([output, root / "gone.txt"])
    assert result.status == "cleaned"
    assert not output.exists()
    assert len(result.retained) == 1


def test_recovery_rejects_path_escape_and_directories(tmp_path):
    root = tmp_path / "temp"
    root.mkdir()
    with pytest.raises(RecoveryError, match="escapes"):
        TemporaryOutputRecovery(root).cleanup([tmp_path / "persistent.txt"])
    nested_directory = root / "nested"
    nested_directory.mkdir()
    with pytest.raises(RecoveryError, match="directory"):
        TemporaryOutputRecovery(root).cleanup([nested_directory])
