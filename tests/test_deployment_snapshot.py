from pathlib import Path

from deployment_snapshot import create_snapshot, restore_snapshot


def test_snapshot_and_restore_round_trip(tmp_path: Path) -> None:
    source = tmp_path / "source"
    snapshot = tmp_path / "snapshot"
    target = tmp_path / "target"
    source.mkdir()
    (source / "version.txt").write_text("v1", encoding="utf-8")
    (source / "config.json").write_text("{}", encoding="utf-8")
    assert create_snapshot(source, snapshot, "1.0.0")["file_count"] == 2
    (source / "version.txt").write_text("v2", encoding="utf-8")
    result = restore_snapshot(snapshot, target)
    assert result["version"] == "1.0.0"
    assert (target / "version.txt").read_text(encoding="utf-8") == "v1"


def test_snapshot_refuses_nonempty_destination(tmp_path: Path) -> None:
    source = tmp_path / "source"
    snapshot = tmp_path / "snapshot"
    source.mkdir()
    snapshot.mkdir()
    (snapshot / "existing").write_text("do not overwrite", encoding="utf-8")
    try:
        create_snapshot(source, snapshot, "1.0.0")
    except FileExistsError:
        pass
    else:
        raise AssertionError("expected non-empty snapshot refusal")
