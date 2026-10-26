# -*- coding: utf-8 -*-
"""MCP server 的環境變數組裝（從 runner.py／server.py 拆出以維持 300 行上限）。

- build_arcmap_subprocess_env：給 ArcMap Python 子行程用的乾淨環境（濾掉
  TRAE/venv 污染與認證金鑰）。
- apply_workspace_root_fallback：啟動時行程內自備 ARCGIS_WORKSPACE_ROOT。
"""
from __future__ import annotations

import os
from pathlib import Path


def build_arcmap_subprocess_env(workspace: str | None = None) -> dict[str, str]:
    """建立乾淨的 subprocess 環境變數，避免 TRAE sandbox / 虛擬環境污染，
    並移除認證相關變數防止洩漏至 ArcMap Python 子進程。"""
    drop_keys = {
        "PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV", "__PYVENV_LAUNCHER__",
        # 認證與金鑰（與 _worker_env 黑名單一致，防止 ArcMap subprocess 讀取）
        "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN",
        "AZURE_CLIENT_SECRET", "AZURE_TENANT_ID", "AZURE_CLIENT_ID",
        "AZURE_OPENAI_KEY", "AZURE_OPENAI_ENDPOINT",
        "GITHUB_TOKEN", "GH_TOKEN", "GITLAB_TOKEN",
        "npm_config_token", "NPM_TOKEN",
        "AUTH_PASSWORD", "password",
        "MYSQL_ROOT_PASSWORD", "POSTGRES_PASSWORD", "MONGO_INITDB_ROOT_PASSWORD",
        "SECRET_KEY", "DJANGO_SECRET_KEY",
        "JWT_SECRET", "SIGNING_KEY", "ENCRYPTION_KEY",
        "SLACK_BOT_TOKEN", "SLACK_USER_TOKEN",
        "DISCORD_TOKEN", "DISCORD_BOT_TOKEN",
        "TWITTER_API_KEY", "TWITTER_API_SECRET",
        "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GOOGLE_API_KEY",
        "LLM_API_KEY", "LLM_BASE_URL", "OPENAI_BASE_URL",
    }
    # KF-023/M-1b：專案自己的授權 secret 路徑（licensing.py 的
    # ARCGIS_LICENSE_SECRET_PATH 等）不在上方逐條名單裡，改以樣式攔截——
    # 任何含 SECRET / TOKEN / LICENSE 的金鑰類變數一律不傳給 ArcMap
    # 子進程，避免逐條名單再次漏掉未來新增的變數。
    drop_fragments = ("SECRET", "TOKEN", "LICENSE")
    drop_prefixes = ("TRAE_", "UV_",)
    env = dict(os.environ)
    for key in list(env):
        upper = key.upper()
        if (key in drop_keys
                or any(key.startswith(p) for p in drop_prefixes)
                or any(fragment in upper for fragment in drop_fragments)):
            env.pop(key, None)
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env["ARCGIS_MCP_SUBPROCESS"] = "1"
    arcgis_paths = [
        r"C:\Program Files (x86)\ArcGIS\Desktop10.4\bin",
        r"C:\Python27\ArcGIS10.4",
    ]
    existing_paths = [path for path in arcgis_paths if os.path.isdir(path)]
    if existing_paths:
        env["PATH"] = os.pathsep.join(existing_paths + [env.get("PATH", "")])
    if workspace:
        env["ARCGIS_MCP_WORKSPACE"] = workspace
    return env


def _apply_root_file_fallback(project_root: Path, filename: str, env_var: str) -> None:
    """行程內自備某環境變數：既有值優先，否則讀專案根 <filename> 的首個非空非註解行。

    2026-10-26 實證：本機 Claude 桌面 app 既不把 .mcp.json 的 env 傳給 stdio 子行程，
    崩潰重生時又用快取的舊啟動命令、不重讀 .mcp.json；任何靠 app 傳遞 env 或切換啟動
    腳本的做法都不可靠。故把路徑放設定檔（UTF-8）而非寫死程式碼，啟動時由此補上。
    """
    if os.environ.get(env_var, "").strip():
        return
    try:
        lines = (project_root / filename).read_text(encoding="utf-8").splitlines()
    except OSError:
        return
    for raw in lines:
        value = raw.strip()
        if value and not value.startswith("#"):
            os.environ[env_var] = value
            return


def apply_workspace_root_fallback(project_root: Path) -> None:
    """工作區根（ARCGIS_WORKSPACE_ROOT）行程內備援：讀專案根 workspace_root.txt。"""
    _apply_root_file_fallback(project_root, "workspace_root.txt", "ARCGIS_WORKSPACE_ROOT")


def apply_qgis_root_fallback(project_root: Path) -> None:
    """QGIS 安裝根（ARCGIS_QGIS_ROOT）行程內備援：讀專案根 qgis_root.txt。

    讓 detect_qgis 在 app 不傳 env 的情況下仍能認得非標準安裝根（如 D:\\安裝位置），
    MCP server 的 .qgs 分流才連得上 QgisAdapter。"""
    _apply_root_file_fallback(project_root, "qgis_root.txt", "ARCGIS_QGIS_ROOT")
