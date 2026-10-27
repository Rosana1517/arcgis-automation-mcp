# -*- coding: utf-8 -*-
"""啟動閘門：未通過授權驗證就不起橋接（商業化 A1：收費載體）。

背景（commercialization-readiness-gap-2026-10-20.md 🔴-1）：橋接鏈原先完全沒有
授權檢查——`gui-redesign/bridge/service.py` 全檔 0 處 `licens` 命中，授權碼只存在
已拆走的 real_flow_core.py（現已不存在）。複製整包即得完整功能，等於收費沒有載體。
本模組把既有的 `arcgis_automation.licensing`（verify_license／read_license_key）
掛到唯一的啟動 choke point：`http_api.main()`。GUI 控制台（run_console_gui.py 以
子行程啟動同一入口）與 start_bridge.bat 都經過它，因此一條閘門覆蓋整條橋接鏈。

設計決策：
- **預設強制（fail closed）**：`ARCGIS_LICENSE_REQUIRED` 未設定即視為必須驗證。
  本專案沒有任何 .env 載入器（.env 只是給人看的文件），所以開關不能只寫在 .env
  裡；預設值必須是安全的那一個，否則打包出去的 EXE 一樣沒有授權。
- 明確設定 `ARCGIS_LICENSE_REQUIRED=0` 才跳過（本機開發／CI 用），並在啟動輸出
  印出顯眼警告，避免「忘了開」被誤讀成「有授權」。
- 授權檔搜尋順序：`ARCGIS_LICENSE_PATH` → 本模組同目錄 → repo 根 → CWD。
- 驗證失敗或找不到授權檔 → 印出可照做的補救步驟，以退出碼 2 結束（與一般錯誤
  區隔，讓 .bat 與 CI 能分辨「沒授權」與「程式當掉」）。

授權碼與機器綁定（licensing.verify_license 對 MachineGuid 做 HMAC），因此授權檔
可以放心放在客戶機上：搬到別台機器驗不過。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

BRIDGE_DIR = Path(__file__).resolve().parent
REPO_ROOT = BRIDGE_DIR.parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

ENV_REQUIRED = "ARCGIS_LICENSE_REQUIRED"
ENV_LICENSE_PATH = "ARCGIS_LICENSE_PATH"
DEFAULT_LICENSE_FILE = "license.key"
EXIT_NO_LICENSE = 2

_REMEDY = (
    "補救方式（三選一）：\n"
    "  1. 取得授權檔：由開發商核發本機專用的 license.key，放到任一下列位置——\n"
    "       {paths}\n"
    "  2. 自行指定路徑：設定環境變數 {env_path} 指向授權檔。\n"
    "  3. 本機開發／CI 暫時跳過：設定 {env_required}=0（會印出警告，不可用於交付）。"
)


def _is_disabled(value: str | None) -> bool:
    """只有明確的否定值才算關閉；未設定或任意其他值都視為啟用。"""
    return (value or "").strip().lower() in {"0", "false", "no", "off"}


def license_required(env: dict | None = None) -> bool:
    """本次啟動是否強制驗證授權。預設 True（fail closed）。"""
    env = os.environ if env is None else env
    return not _is_disabled(env.get(ENV_REQUIRED))


def candidate_paths() -> list[Path]:
    """授權檔的候選位置（依優先順序，已去重——CWD 常等同 repo 根）。"""
    explicit = os.environ.get(ENV_LICENSE_PATH, "").strip()
    paths: list[Path] = []
    if explicit:
        paths.append(Path(explicit))
    paths.append(BRIDGE_DIR / DEFAULT_LICENSE_FILE)
    paths.append(REPO_ROOT / DEFAULT_LICENSE_FILE)
    paths.append(Path.cwd() / DEFAULT_LICENSE_FILE)

    unique: list[Path] = []
    seen: set[str] = set()
    for path in paths:
        key = str(path)
        if key not in seen:
            seen.add(key)
            unique.append(path)
    return unique


def _find_license_file(paths: list[Path]) -> Path | None:
    for path in paths:
        try:
            if path.is_file():
                return path
        except OSError:
            continue
    return None


def check_license(paths: list[Path] | None = None) -> str | None:
    """驗證授權。通過回傳 None；否則回傳一則可直接給使用者看的錯誤訊息。

    不在找不到授權檔或驗證失敗時抛例外——呼叫端（main）要的是一句人話加退出碼，
    不是 traceback。授權模組的例外已在這裡收斂成訊息。
    """
    from arcgis_automation import licensing

    paths = candidate_paths() if paths is None else paths
    found = _find_license_file(paths)
    if found is None:
        return (
            "找不到授權檔 %s。已搜尋：%s"
            % (DEFAULT_LICENSE_FILE, "、".join(str(p) for p in paths))
        )

    try:
        key = licensing.read_license_key(found)
        licensing.verify_license(key)
    except licensing.LicenseInvalidError as exc:
        return "授權驗證失敗（%s）：%s" % (found, exc)
    except licensing.SecretUnavailableError as exc:
        return "授權密鑰來源不可用：%s" % exc
    except licensing.MachineIdUnavailableError as exc:
        return "無法讀取本機機器碼，故無法驗證授權：%s" % exc
    except OSError as exc:
        return "讀取授權檔時發生系統錯誤（%s）：%s" % (found, exc)
    return None


def enforce(exit_fn=None, out=None) -> bool:
    """啟動時呼叫：必須通過才繼續。回傳 True 表示可以啟動。

    exit_fn 預設 sys.exit；測試可注入以攔截退出碼。out 預設 print。
    """
    exit_fn = sys.exit if exit_fn is None else exit_fn
    out = print if out is None else out

    if not license_required():
        out(
            "[license] 警告：%s 已設為關閉，本次啟動「未驗證授權」。"
            "此設定僅供本機開發／CI，交付客戶時必須移除。" % ENV_REQUIRED
        )
        return True

    problem = check_license()
    if problem is not None:
        out("=" * 60)
        out("[license] 拒絕啟動：本產品需要有效授權。")
        out("[license] %s" % problem)
        out(
            _REMEDY.format(
                paths="\n       ".join(str(p) for p in candidate_paths()),
                env_path=ENV_LICENSE_PATH,
                env_required=ENV_REQUIRED,
            )
        )
        out("=" * 60)
        exit_fn(EXIT_NO_LICENSE)
        return False

    out("[license] 授權已驗證（%s）。" % _find_license_file(candidate_paths()))
    return True


if __name__ == "__main__":
    # 本機自檢：python license_gate.py → 印出結果並以退出碼表達。
    ok = enforce()
    sys.exit(0 if ok else EXIT_NO_LICENSE)
