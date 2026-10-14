"""建立與比對驗收來源檔案的 SHA-256 hash 報告。"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


def _hash_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def collect(paths: list[Path]) -> dict[str, dict[str, object]]:
    result: dict[str, dict[str, object]] = {}
    for raw_path in paths:
        path = raw_path.resolve()
        candidates = [path] if path.is_file() else sorted(p for p in path.rglob("*") if p.is_file())
        for item in candidates:
            key = str(item)
            result[key] = {"sha256": _hash_file(item), "size": item.stat().st_size}
    return result


def compare(before: dict, after: dict) -> dict[str, object]:
    before_files = before.get("files", {})
    after_files = after.get("files", {})
    changed = sorted(path for path in set(before_files) & set(after_files)
                     if before_files[path] != after_files[path])
    return {
        "unchanged": not changed and set(before_files) == set(after_files),
        "changed": changed,
        "added": sorted(set(after_files) - set(before_files)),
        "removed": sorted(set(before_files) - set(after_files)),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="產生或比對驗收來源檔案 hash 報告")
    sub = parser.add_subparsers(dest="command", required=True)
    snap = sub.add_parser("snapshot")
    snap.add_argument("--output", type=Path, required=True)
    snap.add_argument("paths", nargs="+", type=Path)
    diff = sub.add_parser("compare")
    diff.add_argument("before", type=Path)
    diff.add_argument("after", type=Path)
    args = parser.parse_args()
    if args.command == "snapshot":
        report = {"files": collect(args.paths)}
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"file_count": len(report["files"]), "output": str(args.output)}, ensure_ascii=False))
        return 0
    result = compare(json.loads(args.before.read_text(encoding="utf-8")), json.loads(args.after.read_text(encoding="utf-8")))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["unchanged"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
