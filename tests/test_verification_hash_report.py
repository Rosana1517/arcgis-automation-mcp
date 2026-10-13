import json
from pathlib import Path

from verification_hash_report import collect, compare


def test_collect_and_compare_unchanged(tmp_path: Path) -> None:
    file_path = tmp_path / "source.txt"
    file_path.write_text("before", encoding="utf-8")
    before = {"files": collect([file_path])}
    after = {"files": collect([file_path])}
    result = compare(before, after)
    assert result["unchanged"] is True
    assert result["changed"] == []


def test_compare_reports_changed_added_removed(tmp_path: Path) -> None:
    old = tmp_path / "old.txt"
    new = tmp_path / "new.txt"
    old.write_text("old", encoding="utf-8")
    new.write_text("new", encoding="utf-8")
    before = {"files": {"same": {"sha256": "a", "size": 1}, "removed": {"sha256": "b", "size": 1}}}
    after = {"files": {"same": {"sha256": "c", "size": 1}, "added": {"sha256": "d", "size": 1}}}
    result = compare(before, after)
    assert result["unchanged"] is False
    assert result["changed"] == ["same"]
    assert result["added"] == ["added"]
    assert result["removed"] == ["removed"]
