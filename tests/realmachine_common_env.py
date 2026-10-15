"""真機驗收腳本共用的子行程 env 建構（安全官 M-2 修復，2026-10-15）。

背景：矩陣腳本與 MCP stdio/csv 驗收腳本原本把 `os.environ` 全量（或只濾
`LLM_` 前綴）傳給 ArcMap/MCP server 子行程——主機上的
`*_LICENSE_KEY_PATH` / `*_LICENSE_SECRET_PATH` / token 等敏感變數會隨之
洩漏給第三方 worker（安全官 2026-10-15 審查，中危 M-2）。

修復方向：與產品碼 `worker_protocol.sanitized_worker_environment()` 同源的
最小放行集；此處另加 `PATH`（子行程啟動所需）與 `PYTHONPATH`（本 repo 的
src 布局，讓子行程能 import arcgis_automation / arcmap_mcp_server）。
"""
from __future__ import annotations

import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

# 與 worker_protocol.sanitized_worker_environment 的 allowed 保持一致
# （ARCGIS_WORKSPACE_ROOT 必須放行：worker 端邊界政策靠它，未設即拒絕）；
# 另加 PATH（子行程啟動所需）、PYTHONPATH（src 布局）、APPDATA/LOCALAPPDATA
# （Python 的 user site-packages 靠它解析——缺了會 "No module named pytest"，
# 2026-10-15 矩陣實測教訓）。
_ALLOWED_ENV = ("SYSTEMROOT", "WINDIR", "COMSPEC", "TEMP", "TMP", "USERPROFILE",
                "APPDATA", "LOCALAPPDATA", "PATH", "ARCGIS_WORKSPACE_ROOT")


def child_env(extra: dict | None = None, *, with_src_path: bool = True) -> dict:
    """回傳最小放行 env；extra 的鍵值最後蓋上（呼叫端自設的 root/db 等）。"""
    env = {key: os.environ[key] for key in _ALLOWED_ENV if os.environ.get(key)}
    if with_src_path:
        env["PYTHONPATH"] = str(REPO_ROOT / "src") + os.pathsep + str(REPO_ROOT)
    if extra:
        env.update(extra)
    return env
