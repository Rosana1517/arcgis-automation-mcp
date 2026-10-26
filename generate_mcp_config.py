"""產生與安裝位置無關的本機 MCP 設定。

此工具只寫入使用者明確指定的輸出檔，預設拒絕覆寫既有檔案。

安全（商業化 A2）：產出的 MCP 設定裡「永遠不出現任何憑證」。
- 只有 `ARCMAP_ALLOW_RAW_ARCPY` 一個固定安全旗標會進 env；
- `build_config(extra_env=...)` 允許帶入額外環境變數，但會被
  `safe_env()` 以「白名單 + 敏感鍵樣式」雙重過濾——將來若有人想把 .env 的
  值一起帶進 MCP 設定，LLM_API_KEY 之類也會被擋下，不會因為忘記檢查而把
  明文金鑰寫進客戶機的設定檔。
- 啟動時若偵測到專案根有含憑證的 .env，印出警告：不要把它複製到目標機器
  （build_exe.ps1 同樣的指示已移除）。
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

# 只允許這些「功能旗標」進入 MCP 設定；其餘一律不帶。
ENV_ALLOWLIST = ("ARCMAP_ALLOW_RAW_ARCPY",)

# 鍵名只要含這些樣式就視為憑證，無論值長什麼樣都不允許通過。
SENSITIVE_KEY_MARKERS = (
    "key", "token", "secret", "password", "passwd", "credential", "auth", "api_key",
)
_SENSITIVE_RE = re.compile("|".join(re.escape(m) for m in SENSITIVE_KEY_MARKERS), re.I)


def is_sensitive_key(name: str) -> bool:
    """鍵名看起來像憑證就回傳 True（大小寫不敏感）。"""
    return bool(_SENSITIVE_RE.search(name or ""))


def safe_env(extra_env: dict | None = None) -> dict:
    """把傳入的環境變數收斂成「可安全外洩」的那幾個。

    雙重條件：鍵必須在白名單內，且不得命中敏感鍵樣式。寧可少給，也不要
    把金鑰寫進會發給客戶的檔案。
    """
    env = {"ARCMAP_ALLOW_RAW_ARCPY": "0"}
    for name, value in (extra_env or {}).items():
        if name in ENV_ALLOWLIST and not is_sensitive_key(name):
            env[name] = str(value)
    return env


def read_dotenv_sensitive_keys(dotenv_path: Path) -> list[str]:
    """列出 .env 裡「看起來像憑證」的鍵名（只回傳鍵名，不回傳值）。"""
    try:
        lines = dotenv_path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    keys = []
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        name = stripped.split("=", 1)[0].strip()
        if name and is_sensitive_key(name):
            keys.append(name)
    return keys


def warn_if_dotenv_has_secrets(project_root: Path) -> list[str]:
    """根目錄有含憑證的 .env 時印出警告，回傳被點名的鍵名。"""
    dotenv = project_root.resolve() / ".env"
    keys = read_dotenv_sensitive_keys(dotenv)
    if keys:
        print(
            "警告：偵測到 %s 含憑證類鍵（%s）。\n"
            "      請勿將此檔案複製到目標機器——請在客戶機上手動建立自己的 .env，"
            "或透過 ARCGIS_LICENSE_SECRET_PATH 等安全管道交付。" % (dotenv, ", ".join(keys))
        )
    return keys


def build_config(project_root: Path, python_path: Path | None = None,
                 extra_env: dict | None = None) -> dict:
    root = project_root.resolve()
    python = (python_path or (root / ".venv-mcp" / "Scripts" / "python.exe")).resolve()
    server = (root / "arcmap_mcp_server" / "server.py").resolve()
    return {
        "mcpServers": {
            "arcmap": {
                "command": str(python),
                "args": [str(server)],
                "env": safe_env(extra_env),
            }
        }
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="產生 ArcMap MCP 本機設定檔")
    parser.add_argument("project_root", type=Path, help="專案安裝根目錄")
    parser.add_argument("--python", type=Path, help="覆寫 MCP Python 直譯器路徑")
    parser.add_argument("--output", type=Path, required=True, help="輸出 JSON 路徑")
    parser.add_argument("--force", action="store_true", help="允許覆寫既有輸出檔")
    args = parser.parse_args()
    output = args.output.resolve()
    if output.exists() and not args.force:
        parser.error("輸出檔已存在；請改用其他路徑或明確指定 --force")
    output.parent.mkdir(parents=True, exist_ok=True)
    warn_if_dotenv_has_secrets(args.project_root)
    output.write_text(
        json.dumps(build_config(args.project_root, args.python),
                   ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
