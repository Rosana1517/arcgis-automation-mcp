"""以複製方式建立／還原本機部署快照；預設不刪除、不覆寫。"""
from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

EXCLUDES = {".git", ".venv-mcp", "build", "dist", "__pycache__"}


def _copy_tree(source: Path, target: Path, overwrite: bool) -> int:
    count = 0
    for item in source.rglob("*"):
        if any(part in EXCLUDES for part in item.relative_to(source).parts):
            continue
        relative = item.relative_to(source)
        destination = target / relative
        if item.is_dir():
            destination.mkdir(parents=True, exist_ok=True)
        elif overwrite or not destination.exists():
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(item, destination)
            count += 1
    return count


def create_snapshot(source: Path, snapshot: Path, version: str) -> dict:
    if snapshot.exists() and any(snapshot.iterdir()):
        raise FileExistsError("snapshot 目錄非空，拒絕覆寫")
    snapshot.mkdir(parents=True, exist_ok=True)
    count = _copy_tree(source.resolve(), snapshot, overwrite=False)
    metadata = {"version": version, "file_count": count}
    (snapshot / "snapshot.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return metadata


def restore_snapshot(snapshot: Path, target: Path, force: bool = False) -> dict:
    metadata = json.loads((snapshot / "snapshot.json").read_text(encoding="utf-8"))
    target.mkdir(parents=True, exist_ok=True)
    count = _copy_tree(snapshot, target, overwrite=force)
    return {"version": metadata["version"], "restored_file_count": count, "overwrite": force}


def main() -> int:
    parser = argparse.ArgumentParser(description="建立或還原 ArcGIS 自動化部署快照")
    sub = parser.add_subparsers(dest="command", required=True)
    create = sub.add_parser("create")
    create.add_argument("source", type=Path)
    create.add_argument("snapshot", type=Path)
    create.add_argument("--version", required=True)
    restore = sub.add_parser("restore")
    restore.add_argument("snapshot", type=Path)
    restore.add_argument("target", type=Path)
    restore.add_argument("--force", action="store_true")
    args = parser.parse_args()
    if args.command == "create":
        result = create_snapshot(args.source, args.snapshot, args.version)
    else:
        result = restore_snapshot(args.snapshot, args.target, args.force)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
