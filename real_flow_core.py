"""可攜式核心流程：environment 偵測 → LLM 分析 → 規劃操作 → 依序執行。

CLI（real_flow_cli.py）跟 GUI（real_flow_gui.py）共用這支的 run_flow()，
差別只在輸出目的地（print 或 GUI 文字框）跟輸入來源（argparse 或對話框）。

⚠️ 定位：跟 real_flow_cli.py 一樣，不是 v1 正式對外介面（正式介面是 MCP stdio，
見 ARCH.md 第 2 節），只服務「把核心流程搬到另一台機器上手動驗證」這個具體需求，
放在專案根目錄、不算進 src/ 套件邊界。
"""
from __future__ import annotations

import os
import sys
from enum import Enum
from pathlib import Path
from typing import Callable

from arcgis_automation import composition_root, gp_health_check, jobs_store, licensing
from arcgis_automation.adapters.arcpy_adapter_utils import MissingSeedProjectError
from arcgis_automation.licensing import (
    MachineIdUnavailableError,
    read_license_key,
    verify_license,
)

LogFn = Callable[[str], None]


class FlowOutcome(str, Enum):
    """run_flow 的三種結果。

    原本回傳 bool，「全部成功」以外的兩種情況（開頭就失敗 vs. 步驟跑完但有幾步
    失敗）都變成 False，GUI 只能一律顯示「執行失敗」，使用者分不出到底是完全沒
    跑還是大部分做完了。繼承 str 讓既有的 log/序列化用法不受影響，同時覆寫
    __bool__ 保留 `if success:` / `0 if success else 1` 這類舊寫法的語意。
    """

    SUCCESS = "success"
    PARTIAL = "partial"
    FAILED = "failed"

    def __bool__(self) -> bool:
        return self is FlowOutcome.SUCCESS


def load_dotenv(env_path: Path) -> None:
    """極簡 .env 讀取，不新增 python-dotenv 依賴——這個專案目前零第三方套件。"""
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip())


def executable_dir() -> Path:
    # PyInstaller 打包後 sys.frozen 為 True，這時可執行檔本身的路徑才是使用者
    # 實際放 .env 的地方；開發機直接跑 .py 則用這支檔案自己的路徑。
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def run_flow(
    project_path: str,
    text: str | None,
    image: str | None,
    log: LogFn = print,
    *,
    skip_license_check: bool = False,
) -> FlowOutcome:
    """跑一次完整流程，回傳 FlowOutcome（成功／部分成功／失敗）。"""
    load_dotenv(executable_dir() / ".env")

    # ── 步驟 0：授權驗證（PRD 用戶流程第 0 步）──
    # 不靠環境變數，直接看同目錄下有沒有 license.key——有就驗證，沒有就直接失敗，
    # 讓客戶明確知道要去找開發者申請，而不是等到後面才莫名其妙卡住。
    # skip_license_check 參數只供測試用，正式入口不傳這參數。
    test_mode = os.environ.get("ARCGIS_TEST_MODE", "").strip() == "1"
    if not skip_license_check and not test_mode:
        license_path = executable_dir() / licensing.DEFAULT_LICENSE_FILE_NAME
        try:
            key = read_license_key(license_path)
        except licensing.LicenseInvalidError as exc:
            log(f"[失敗] {exc}")
            return FlowOutcome.FAILED
        try:
            verify_license(key)
        except MachineIdUnavailableError as exc:
            log(f"[失敗] {exc}（請向開發者回報此機器的機器碼）")
            return FlowOutcome.FAILED
        except licensing.LicenseInvalidError as exc:
            log(f"[失敗] {exc}（請向開發者重新申請授權碼）")
            return FlowOutcome.FAILED
        log(f"授權驗證通過：{license_path}")
    elif test_mode:
        # 開頭要有 "授權驗證" 這四個字，GUI 才認得出這是第 0 步
        # （見 gui_presets.STEP_MARKERS）。
        log("授權驗證：測試模式，略過 license.key 檢查")

    log("=== 0. 環境偵測 ===")
    try:
        env = composition_root.engine_router.detect_environment()
    except composition_root.engine_router.AdapterNotFoundError as exc:
        log(f"[失敗] {exc}")
        return FlowOutcome.FAILED
    log(f"adapter_used={env.adapter_used}, python_exe={env.python_exe}")

    log("\n=== 1. GP 引擎健康檢查 ===")
    if env.adapter_used == composition_root.engine_router.ADAPTER_ARCPY_LEGACY:
        try:
            gp_health_check.probe_gp_health(env.python_exe)
        except gp_health_check.GPHealthCheckError as exc:
            log(f"[失敗] {exc}")
            return FlowOutcome.FAILED
    else:
        log("Pro adapter：不走 bridge，跳過 GP 健康檢查")
    log("GP 健康檢查通過")

    # jobs.db 若損毀，先嘗試從 .bak 自動還原；備份也壞掉（不可回復）就明確中止，
    # 不靜默用空白 db 蓋過去讓使用者以為資料還在（PRD 錯誤復原機制）。
    try:
        store = jobs_store.open_or_restore(log=log)
    except jobs_store.JobsStoreCorruptionError as exc:
        log(f"[失敗] {exc}")
        return FlowOutcome.FAILED
    try:
        intake = composition_root.build_requirement_intake(store=store, detect_environment=lambda: env)
    except composition_root.LLMConfigMissingError as exc:
        log(f"[失敗] {exc}（檢查 exe 同目錄下的 .env）")
        return FlowOutcome.FAILED
    mcp_tools = composition_root.build_mcp_tools(store=store, detect_environment=lambda: env)

    log("\n=== 1. LLM 分析需求 ===")
    spec = intake.analyze_requirement(text_input=text, reference_image_path=image)
    log(f"spec: {spec}")

    log("\n=== 2. 建立 job ===")
    job_id = intake.start_new_job(spec, target_project_path=project_path)
    log(f"job_id: {job_id}")

    log("\n=== 3. read_state ===")
    try:
        log(str(mcp_tools.read_state(job_id)))
    except MissingSeedProjectError as exc:
        # 指定的 .mxd 專案檔不存在，而且沒有種子檔案可以自動建立一份。這裡的
        # 訊息本身就是完整的操作指引（見 arcpy_adapter_utils.py 的
        # build_missing_seed_message），不能被步驟 5 那種通用的
        # "[步驟 N 失敗，跳過]" 包裝蓋掉——那個包裝只印一行摘要，這個訊息是
        # 三行分步驟指引，混在別的 log 裡使用者容易漏看。
        log(f"[失敗] {exc}")
        return FlowOutcome.FAILED

    log("\n=== 4. LLM 依需求規劃操作步驟（plan_operations）===")
    operations = intake.plan_operations(job_id, spec)
    log(f"規劃出 {len(operations)} 個步驟：{operations}")

    log("\n=== 5. 依序執行每個步驟（propose_change → confirm_commit）===")
    # ⚠️ 已知限制：plan_operations 不知道使用者磁碟上實際有哪些 .lyr/.lyrx 檔案，
    # 可能規劃出指向不存在檔案的 add_layer 步驟（LLM 幻覺）。單一步驟失敗不該讓
    # 整條冒煙測試中止看不到後面步驟的結果，這裡印出錯誤、跳過該步驟、繼續跑下一步。
    any_step_failed = False
    for i, change_spec in enumerate(operations, start=1):
        log(f"-- 步驟 {i}/{len(operations)}：{change_spec} --")
        output_path = change_spec.get("output_path")
        if output_path:
            # LLM 規劃出的輸出路徑目錄不一定存在（它不知道使用者機器的實際目錄結構），
            # arcpy 對不存在的目錄會直接丟 AttributeError('Invalid destination path')。
            Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        try:
            proposed = mcp_tools.propose_change(job_id, change_spec)
            log(f"propose：{proposed}")
            result = mcp_tools.confirm_commit(job_id, proposed["change_token"])
            log(f"confirm：{result}")
        except Exception as exc:  # noqa: BLE001 — 冒煙測試要看到每一步結果，不能整支中斷
            log(f"[步驟 {i} 失敗，跳過]：{exc}")
            any_step_failed = True

    if any_step_failed:
        log("\n[警告] 部分步驟失敗，請檢視上方錯誤訊息")
        return FlowOutcome.PARTIAL

    log("\n=== ALL GREEN：最後一步的預覽 PNG 見上方 propose 結果的 preview_path ===")
    return FlowOutcome.SUCCESS
