# -*- coding: utf-8 -*-
"""專案配置的唯一載入入口（`.env` / `workspace_root.txt` / OS 環境變數）。

三軌並存是既有事實；本模組不新增第四軌，只把三個各自為政的解析器收斂到一處：

  1. **OS 環境變數永遠最高優先**——檔案只能用 `setdefault` 語義補位，不得覆寫
     使用者／部署環境已經設定的值。
  2. `.env`（專案根或 exe 同目錄）：`LLM_*`、`ARCGIS_*` 等鍵值。
  3. `workspace_root.txt` / `qgis_root.txt`（專案根）：單行路徑。

改動前：`.env` 只有 `real_flow_core` 讀、`workspace_root.txt` 只有
`arcmap_mcp_server.env_bootstrap` 讀、橋接兩者都不讀——同一台機器上三個入口
看到三套配置，而且解析規則（註解怎麼剝、空行怎麼算）也各寫一遍。

**政策留給呼叫端，不寫死在載入器裡**：`deny_keys` 由呼叫端決定。橋接傳
`SECURITY_KEYS`，因為它的授權閘門是 fail-closed 的（`license_gate`），而 `.env`
是隨產品一起發的檔案——若它能寫 `ARCGIS_LICENSE_REQUIRED=0`，那道閘門就等於
可以從產品內部關掉。CLI/EXE 端維持既有語義（不擋），避免改變已交付的部署行為。
"""
from __future__ import annotations

import os
import sys
from collections.abc import MutableMapping
from pathlib import Path

# 只能來自真正 OS 環境、不得由 .env 設定的鍵。橋接啟動時用這組當 deny_keys。
SECURITY_KEYS = frozenset({
    "ARCGIS_LICENSE_REQUIRED",
    "ARCGIS_LICENSE_PATH",
    "ARCGIS_LICENSE_SECRET_PATH",
})

ENV_FILE_NAME = ".env"
WORKSPACE_ROOT_FILE = "workspace_root.txt"
QGIS_ROOT_FILE = "qgis_root.txt"


def dotenv_dir() -> Path:
    """`.env` 所在目錄——frozen 與開發機共用一條規則（FINDING-002）。

    - frozen：exe 同目錄（使用者實際看到的資料夾）。
    - 開發機：repo 根。本檔位於 `src/arcgis_automation`，往上兩層才是專案根。

    與 `licensing.executable_dir()` 的差別**只在開發機**：licensing 那個指的是
    **模組**所在目錄（`src/arcgis_automation`），本函式指的是 **repo 根**——
    `.env` 與 `workspace_root.txt` 都在 repo 根。兩個不同概念，名字也分開，
    免得下一個人拿錯（審查 FINDING-002 的成因就是兩個同名函式指著不同目錄）。
    """
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


def read_first_value(path: Path) -> tuple[str, str | None]:
    """讀「單行設定檔」的第一個非空非註解行。

    回傳 `(status, value)`，status ∈ {"ok", "missing", "empty"}。三態而不是
    `str | None`：呼叫端要能分辨「檔案不存在」與「檔案在但沒有可用路徑」，
    這兩種情況給使用者的補救指示完全不同（複製範例檔 vs. 把範例內容改掉）。
    """
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return "missing", None
    for raw in lines:
        value = raw.strip()
        if value and not value.startswith("#"):
            return "ok", value
    return "empty", None


def load_env_file(path: Path, deny_keys: frozenset[str] = frozenset(),
                  allow_prefixes: tuple[str, ...] | None = None,
                  env: MutableMapping[str, str] | None = None) -> dict:
    """載入 `.env`（`setdefault` 語義：既有環境變數不會被覆寫）。

    - `deny_keys`：永遠不套用的鍵（安全開關）。
    - `allow_prefixes`：只套用這些前綴的鍵；`None` 表示不限制。**橋接用它把 `.env`
      限制在 `LLM_`**——橋接自己擁有工作區／預覽目錄佈局（`stage_workspace()` 會
      反向覆寫 `ARCGIS_WORKSPACE_ROOT`），若它同時吃 `.env` 的 `ARCGIS_PREVIEW_DIR`，
      那個路徑幾乎必然落在橋接政策根之外，組裝階段就拋
      `PreviewDirOutsideWorkspaceError`——等於「照文件填 `.env` 反而起不來」。

    回傳 `{"path", "applied", "denied"}` 供呼叫端記錄——「載了哪些鍵」比
    「有沒有載」有用得多，出事時可以直接看出某個開關是不是被檔案設定的。
    """
    target: MutableMapping[str, str] = os.environ if env is None else env
    result: dict = {"path": str(path), "applied": [], "denied": []}
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return result
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        if key in deny_keys:
            result["denied"].append(key)
            continue
        if allow_prefixes is not None and not key.startswith(allow_prefixes):
            continue
        if key not in target:
            target[key] = value.strip()
            result["applied"].append(key)
    return result


def apply_project_config(project_root: Path, deny_keys: frozenset[str] = frozenset(),
                         allow_prefixes: tuple[str, ...] | None = None,
                         root_files: bool = True,
                         env: MutableMapping[str, str] | None = None) -> dict:
    """一次套用 `.env` ＋ `workspace_root.txt` ＋ `qgis_root.txt`。

    `root_files=False` 讓呼叫端跳過兩個單行設定檔——橋接就是這樣用的：它自己
    決定工作區與預覽目錄（`stage_workspace()`），再從 `qgis_root.txt` 補一個
    `ARCGIS_QGIS_ROOT` 會改變它的引擎偵測結果，屬於它不該繼承的設定。

    回傳可直接寫進啟動日誌的摘要。**不拋例外**：配置缺失不該讓進程死在
    載入階段（呼叫端才有能力給出可行動的錯誤訊息）。
    """
    target: MutableMapping[str, str] = os.environ if env is None else env
    root = Path(project_root)
    report = load_env_file(root / ENV_FILE_NAME, deny_keys=deny_keys,
                           allow_prefixes=allow_prefixes, env=target)
    if not root_files:
        return report
    for filename, env_var in ((WORKSPACE_ROOT_FILE, "ARCGIS_WORKSPACE_ROOT"),
                              (QGIS_ROOT_FILE, "ARCGIS_QGIS_ROOT")):
        if target.get(env_var, "").strip():
            report[env_var] = "env"
            continue
        status, value = read_first_value(root / filename)
        if status == "ok" and value:
            target[env_var] = value
            report[env_var] = "file"
        else:
            report[env_var] = status
    return report
