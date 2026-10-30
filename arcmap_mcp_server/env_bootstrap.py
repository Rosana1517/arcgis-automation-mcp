# -*- coding: utf-8 -*-
"""MCP server 的環境變數組裝（從 runner.py／server.py 拆出以維持 300 行上限）。

- build_arcmap_subprocess_env：給 ArcMap Python 子行程用的乾淨環境（濾掉
  TRAE/venv 污染與認證金鑰）。
- apply_workspace_root_fallback：啟動時行程內自備 ARCGIS_WORKSPACE_ROOT。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

_WORKSPACE_PURPOSE = (
    "ARCGIS_WORKSPACE_ROOT 未設定，所有專案讀寫都會被工作區邊界政策拒絕"
    "（D-018 fail closed）"
)
_QGIS_PURPOSE = (
    "ARCGIS_QGIS_ROOT 未設定，QGIS（.qgs）專案不可用；ArcGIS（.mxd）路徑不受影響"
)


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


def _report_missing_config(path: Path, filename: str, purpose: str,
                           empty: bool = False) -> None:
    """缺檔／空檔時在 stderr 給出可採取行動的明確錯誤（P0-3）。

    刻意不 raise：MCP client 只會把伺服器崩潰顯示成「連線中斷」，反而看不到
    原因；留在 stderr 既讓營運者看得到，也保住 health_check／doctor 可診斷。
    """
    reason = "內容沒有任何非註解路徑" if empty else "檔案不存在"
    sys.stderr.write(
        "[arcmap_mcp_server] 設定錯誤：%s（%s）。%s。\n"
        "  → 請複製 %s.example 為 %s，並在第一個非註解行填入實際路徑"
        "（見 快速開始.md「部署設定」）。\n"
        % (reason, path, purpose, filename, filename)
    )
    sys.stderr.flush()


def _apply_root_file_fallback(project_root: Path, filename: str, env_var: str,
                              purpose: str = "") -> str:
    """行程內自備某環境變數：既有值優先，否則讀專案根 <filename> 的首個非空非註解行。

    2026-10-26 實證：本機 Claude 桌面 app 既不把 .mcp.json 的 env 傳給 stdio 子行程，
    崩潰重生時又用快取的舊啟動命令、不重讀 .mcp.json；任何靠 app 傳遞 env 或切換啟動
    腳本的做法都不可靠。故把路徑放設定檔（UTF-8）而非寫死程式碼，啟動時由此補上。

    回傳 "env"（環境變數已設定）、"file"（由檔案補上）、"missing"（無 env 且無檔）、
    "empty"（有檔但沒有可用路徑）——供測試與啟動診斷判別，不再默默失敗。
    """
    if os.environ.get(env_var, "").strip():
        return "env"
    # 解析本體在 `arcgis_automation.config.read_first_value()`（P1-10 收斂）；
    # 這裡延後匯入，因為本模組也被 standalone 匯入（sys.path 未必含 src/）。
    from arcgis_automation.config import read_first_value

    path = project_root / filename
    status, value = read_first_value(path)
    if status == "missing":
        _report_missing_config(path, filename, purpose or env_var)
        return "missing"
    if status == "empty" or not value:
        _report_missing_config(path, filename, purpose or env_var, empty=True)
        return "empty"
    os.environ[env_var] = value
    return "file"


def apply_workspace_root_fallback(project_root: Path) -> str:
    """工作區根（ARCGIS_WORKSPACE_ROOT）行程內備援：讀專案根 workspace_root.txt。"""
    return _apply_root_file_fallback(
        project_root, "workspace_root.txt", "ARCGIS_WORKSPACE_ROOT", _WORKSPACE_PURPOSE)


def apply_qgis_root_fallback(project_root: Path) -> str:
    """QGIS 安裝根（ARCGIS_QGIS_ROOT）行程內備援：讀專案根 qgis_root.txt。

    讓 detect_qgis 在 app 不傳 env 的情況下仍能認得非標準安裝根（如 D:\\安裝位置），
    MCP server 的 .qgs 分流才連得上 QgisAdapter。"""
    return _apply_root_file_fallback(
        project_root, "qgis_root.txt", "ARCGIS_QGIS_ROOT", _QGIS_PURPOSE)
