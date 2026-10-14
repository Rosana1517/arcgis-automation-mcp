"""儲存媒體特定 output promotion 的第一版：一般檔案。"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from arcgis_automation.workspace_paths import ensure_path_within_workspace, resolve_workspace_root


class OutputCommitError(RuntimeError):
    pass


@dataclass(frozen=True)
class CommitResult:
    status: str
    output_path: str
    temporary_path: str


class FileCommitStrategy:
    """同一 volume 內以 os.replace promotion；不允許覆寫既有 persistent output。

    SA-01/KF-015：output_path 必須位於 ARCGIS_WORKSPACE_ROOT 政策根內
    （建構時可注入 root，未注入則讀環境變數；未設定即預設拒絕）。
    temporary_path 是應用程式內部暫存路徑，不做邊界檢查。
    """

    def __init__(self, workspace_root: str | None = None) -> None:
        self._workspace_root = (
            workspace_root if workspace_root is not None else resolve_workspace_root()
        )

    def promote(self, temporary_path: Path | str, output_path: Path | str) -> CommitResult:
        ensure_path_within_workspace(output_path, root=self._workspace_root, role="output_path")
        temporary, output = Path(temporary_path), Path(output_path)
        if not temporary.is_file():
            raise OutputCommitError("temporary output is missing")
        if output.exists():
            raise OutputCommitError("persistent output already exists")
        if temporary.drive.lower() != output.drive.lower():
            raise OutputCommitError("cross-volume promotion is not atomic")
        output.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.replace(temporary, output)
        except OSError as exc:
            raise OutputCommitError("output promotion failed") from exc
        return CommitResult("promoted", str(output), str(temporary))
