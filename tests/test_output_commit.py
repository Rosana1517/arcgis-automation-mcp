import pytest

from arcgis_automation.output_commit import FileCommitStrategy, OutputCommitError


def test_file_commit_promotes_valid_temporary_output_without_overwrite(tmp_path):
    temporary, output = tmp_path / "temp.bin", tmp_path / "out.bin"
    temporary.write_bytes(b"result")
    result = FileCommitStrategy().promote(temporary, output)
    assert result.status == "promoted"
    assert output.read_bytes() == b"result"
    assert not temporary.exists()


def test_file_commit_rejects_missing_or_existing_output(tmp_path):
    strategy = FileCommitStrategy()
    with pytest.raises(OutputCommitError, match="missing"):
        strategy.promote(tmp_path / "missing", tmp_path / "out")
    temporary, output = tmp_path / "temp", tmp_path / "out"
    temporary.write_bytes(b"new")
    output.write_bytes(b"old")
    with pytest.raises(OutputCommitError, match="already exists"):
        strategy.promote(temporary, output)
    assert temporary.read_bytes() == b"new"
