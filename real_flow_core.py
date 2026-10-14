"""可攜式核心流程：environment 偵測 → LLM 分析 → 規劃操作 → 依序執行。

CLI（real_flow_cli.py）跟 GUI（real_flow_gui.py）共用這支的 run_flow()，
差別只在輸出目的地（print 或 GUI 文字框）跟輸入來源（argparse 或對話框）。

⚠️ 定位：CLI/GUI 是人員入口，MCP stdio 是 AI client 入口；本模組共用兩者的核心流程，
放在專案根目錄、不算進 src/ 套件邊界。
"""
from __future__ import annotations

import os
import sys
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Optional

from arcgis_automation import composition_root, gp_health_check, jobs_store, licensing
from arcgis_automation.application_service import (
    ApplicationService,
    HumanApproval,
    ToolValidationError,
)
from arcgis_automation.contracts import CapabilityProfile, ToolRequest
from arcgis_automation.mcp_tools import MCPTools
from arcgis_automation.tool_registry import ToolRegistry
from arcgis_automation.adapters.arcpy_adapter_utils import MissingSeedProjectError
from arcgis_automation.errors import (
    AdapterError,
    GeoprocessingError,
    ImageReadError,
    LicensingError,
    LLMPlanningError,
    ProjectNotFoundError,
    retry_transient,
)
from arcgis_automation.licensing import (
    MachineIdUnavailableError,
    SecretUnavailableError,
    read_license_key,
    verify_license,
)

LogFn = Callable[[str], None]


def _record(collected: list, step: int, exc: Exception) -> None:
    """把單一錯誤收進 collected_errors 清單，供事後摘要使用。"""
    severity = getattr(exc, "severity", "SEV4")
    error_type = getattr(exc, "message_key", type(exc).__name__)
    hint = getattr(exc, "user_hint", "")
    collected.append({"step": step, "severity": severity, "error_type": error_type, "message": str(exc), "hint": hint})


def _error_summary(errors: list) -> str:
    """產出結構化錯誤摘要，按 severity 排序後輸出。"""
    if not errors:
        return ""
    _SEV_ORDER = {"SEV1": 1, "SEV2": 2, "SEV3": 3, "SEV4": 4}
    # SEV1 → SEV4 排序：數字越小越嚴重，升冪排列讓 SEV1 排最前面
    sorted_errors = sorted(errors, key=lambda e: _SEV_ORDER.get(e.get("severity", ""), 99))
    lines = ["=== 錯誤摘要 ==="]
    for e in sorted_errors:
        marker = {"SEV1": "🔴", "SEV2": "🟠", "SEV3": "🟡", "SEV4": "🔵"}.get(
            e.get("severity", ""), "⚪"
        )
        lines.append("%s %s [步驟 %d] %s" % (marker, e.get("severity", "UNKNOWN"), e["step"], e.get("error_type", "Unknown")))
        lines.append("   說明：%s" % e.get("message", ""))
        if e.get("hint"):
            lines.append("   建議：%s" % e["hint"])
    lines.append("共 %d 個步驟失敗" % len(errors))
    return "\n".join(lines)


class FlowOutcome(str, Enum):
    """run_flow 的三種結果：SUCCESS / PARTIAL（有步驟失敗）/ FAILED（開頭就掛）。
    繼承 str 讓既有的 log/序列化不受影響；覆寫 __bool__ 讓 `if success:` 仍算 True 只對 SUCCESS。
    """

    SUCCESS = "success"
    PARTIAL = "partial"
    FAILED = "failed"

    def __bool__(self) -> bool:
        return self is FlowOutcome.SUCCESS


# 在 FlowOutcome 定義之後才宣告，避免前向參考錯誤。
ResultsCallback = Callable[[FlowOutcome, list[dict]], None]
ApprovalCallback = Callable[[Any], Optional[HumanApproval]]


def _fail(log: LogFn, results_callback: "ResultsCallback | None", collected: list, msg: str) -> FlowOutcome:
    """記一筆失敗 log、觸發 callback、回傳 FAILED——收斂 run_flow 前段多處重複的早退樣板。"""
    log(msg)
    if results_callback is not None:
        results_callback(FlowOutcome.FAILED, collected)
    return FlowOutcome.FAILED


def _llm_error_msg(exc: Exception) -> str:
    """把 LLM 連線/額度/金鑰類錯誤轉成新手看得懂的指引，而不是丟原始 stack trace。"""
    return (f"[失敗] AI 服務呼叫失敗：{exc}\n  → 請確認 .env 的 LLM_API_KEY 是否正確、"
            "額度是否用完（HTTP 429 代表額度或頻率限制）、網路能否連到 LLM_BASE_URL。")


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


def _analyze_with_image_fallback(
    intake: object, text: str | None, image: str | None, log: LogFn
) -> dict[str, Any]:
    """呼叫 analyze_requirement，圖片讀取失敗時優雅降級為純文字分析。"""
    try:
        return retry_transient(
            intake.analyze_requirement,
            text_input=text,
            reference_image_path=image,
            _log_retry_fn=log,
        )
    except ImageReadError as exc:
        log(f"[下降級] 圖片分析跳過（{exc}），改用純文字模式。")
        return retry_transient(
            intake.analyze_requirement,
            text_input=text,
            reference_image_path=None,
            _log_retry_fn=log,
        )


def run_flow(
    project_path: str,
    text: str | None,
    image: str | None,
    log: LogFn = print,
    *,
    skip_license_check: bool = False,
    results_callback: ResultsCallback | None = None,
    approval_callback: ApprovalCallback | None = None,
) -> FlowOutcome:
    """跑一次完整流程，回傳 FlowOutcome（成功／部分成功／失敗）。

    results_callback(outcome, errors) 會在流程結束時被呼叫，讓呼叫端（GUI）
    能拿到結構化錯誤清單，而不只能靠解析 log 文字來判斷。
    """
    load_dotenv(executable_dir() / ".env")

    # 結構化錯誤清單：在函式開頭初始化。早期的失敗回傳（授權／環境／健康檢查／
    # 種子）都會透過 results_callback 讀取它；若在執行步驟那一段才宣告，前面
    # 任何一步一失敗就會拋 UnboundLocalError（2026-09-21 種子缺失時重現）。
    collected_errors: list[dict] = []

    # ── 步驟 0：授權驗證（PRD 用戶流程第 0 步）──
    # skip_license_check 只由離線示範／測試程式內部傳入；環境變數不得成為授權旁路。
    if not skip_license_check:
        license_path = executable_dir() / licensing.DEFAULT_LICENSE_FILE_NAME
        try:
            key = read_license_key(license_path)
        except licensing.LicenseInvalidError as exc:
            return _fail(log, results_callback, collected_errors, f"[失敗] {exc}")
        try:
            verify_license(key)
        except MachineIdUnavailableError as exc:
            return _fail(log, results_callback, collected_errors, f"[失敗] {exc}（請向開發者回報此機器的機器碼）")
        except licensing.LicenseInvalidError as exc:
            return _fail(log, results_callback, collected_errors, f"[失敗] {exc}（請向開發者重新申請授權碼）")
        except SecretUnavailableError as exc:
            return _fail(log, results_callback, collected_errors, f"[失敗] {exc}（部署缺少 license-secret.key，請聯絡開發者確認部署流程）")
        log(f"授權驗證通過：{license_path.name}")
    else:
        # 開頭要有 "授權驗證" 這四個字，GUI 才認得出這是第 0 步
        # （見 gui_presets.STEP_MARKERS）。
        log("授權驗證：測試模式，略過 license.key 檢查")

    log("=== 0. 環境偵測 ===")
    try:
        env = composition_root.engine_router.detect_environment()
    except composition_root.engine_router.AdapterNotFoundError as exc:
        return _fail(log, results_callback, collected_errors, f"[失敗] {exc}")
    log(f"adapter_used={env.adapter_used}, python_exe={Path(env.python_exe).name}")

    log("\n=== 1. GP 引擎健康檢查 ===")
    if env.adapter_used == composition_root.engine_router.ADAPTER_ARCPY_LEGACY:
        try:
            gp_health_check.probe_gp_health(env.python_exe)
        except gp_health_check.GPHealthCheckError as exc:
            return _fail(log, results_callback, collected_errors, f"[失敗] {exc}")
    else:
        log("Pro adapter：不走 bridge，跳過 GP 健康檢查")
    log("GP 健康檢查通過")
    try:
        store = jobs_store.open_or_restore(log=log)
    except jobs_store.JobsStoreCorruptionError as exc:
        return _fail(log, results_callback, collected_errors, f"[失敗] {exc}")
    try:
        intake = composition_root.build_requirement_intake(store=store, detect_environment=lambda: env)
    except composition_root.LLMConfigMissingError as exc:
        return _fail(log, results_callback, collected_errors, f"[失敗] {exc}（檢查 exe 同目錄下的 .env）")
    mcp_tools = composition_root.build_mcp_tools(store=store, detect_environment=lambda: env)
    application_service = None
    if isinstance(mcp_tools, MCPTools):
        backend = "arcmap" if env.adapter_used == "arcpy_legacy" else "arcgis_pro"
        application_service = ApplicationService(
            mcp_tools,
            ToolRegistry(),
            CapabilityProfile(
                backend=backend,
                product="ArcGIS Desktop" if backend == "arcmap" else "ArcGIS Pro",
                version="unknown",
                runtime_type=backend,
                python_executable=env.python_exe,
                status="ready",
                arcpy_available=True,
                evidence_level="real_machine",
            ),
        )

    log("\n=== 1. LLM 分析需求 ===")
    try:
        spec = _analyze_with_image_fallback(intake, text, image, log)
    except LLMPlanningError as exc:
        return _fail(log, results_callback, collected_errors, _llm_error_msg(exc))
    log(f"spec: {spec}")

    log("\n=== 2. 建立 job ===")
    job_id = intake.start_new_job(spec, target_project_path=project_path)
    log(f"job_id: {job_id}")

    log("\n=== 3. read_state ===")
    try:
        log(str(mcp_tools.read_state(job_id)))
    except MissingSeedProjectError as exc:
        # 訊息含完整操作指引（見 arcpy_adapter_utils.build_missing_seed_message），
        # 不能用通用的 "[步驟 N 失敗，跳過]" 包裝蓋掉——那是三行指引，混在 log 裡易漏看。
        return _fail(log, results_callback, collected_errors, f"[失敗] {exc}")

    log("\n=== 4. LLM 依需求規劃操作步驟（plan_operations）===")
    try:
        operations = retry_transient(intake.plan_operations, job_id, spec, _log_retry_fn=log)
    except LLMPlanningError as exc:
        return _fail(log, results_callback, collected_errors, _llm_error_msg(exc))
    log(f"規劃出 {len(operations)} 個步驟：{operations}")

    log("\n=== 5. 依序執行每個步驟（propose_change → confirm_commit）===")
    # 依序執行每個步驟（propose_change → confirm_commit）。collected_errors 已在
    # 函式開頭初始化（見上），這裡只標記「有無步驟失敗」；單一步驟失敗不該中止整條
    # 流程，同步收集結構化錯誤（step/severity/type/message/hint），事後一次輸出
    # 按 severity 排序的摘要，CLI/GUI 可優先處理嚴重錯誤。
    any_step_failed = False
    for i, change_spec in enumerate(operations, start=1):
        log(f"-- 步驟 {i}/{len(operations)}：{change_spec} --")
        output_path = change_spec.get("output_path")
        if output_path:
            # LLM 規劃出的輸出路徑目錄不一定存在（它不知道使用者機器的實際目錄結構），
            # arcpy 對不存在的目錄會直接丟 AttributeError('Invalid destination path')。
            Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        try:
            if application_service is not None:
                request = ToolRequest(
                    change_spec["action"],
                    {key: value for key, value in change_spec.items() if key != "action"},
                    f"flow-{job_id}-{i}",
                )
                preview = application_service.preview_tool(job_id, request)
                log(f"預覽完成，等待人工批准：{preview.to_dict()}")
                approval = approval_callback(preview) if approval_callback is not None else None
                if approval is None:
                    log("[阻擋] 未取得人工批准；本步驟未提交。")
                    _record(collected_errors, i, ToolValidationError(
                        "preview ready; human approval required before commit"))
                    any_step_failed = True
                    continue
                result = application_service.commit_tool(request, preview, approval)
                log(f"人工批准後提交完成：{result}")
                continue

            proposed = mcp_tools.propose_change(job_id, change_spec)
            log(f"propose：{proposed}")
            result = mcp_tools.confirm_commit(job_id, proposed["change_token"])
            log(f"confirm：{result}")
        except LicensingError as exc:
            _record(collected_errors, i, exc)
            log(f"[步驟 {i} 失敗，跳過（授權相關）]：{exc}")
            log(f"  → {exc.user_hint}")
            any_step_failed = True
        except ProjectNotFoundError as exc:
            _record(collected_errors, i, exc)
            log(f"[步驟 {i} 失敗，跳過（檔案不存在）]：{exc}")
            log(f"  → {exc.user_hint}")
            any_step_failed = True
        except GeoprocessingError as exc:
            _record(collected_errors, i, exc)
            log(f"[步驟 {i} 失敗，跳過（arcpy GP）]：{exc}")
            log(f"  → {exc.user_hint}")
            any_step_failed = True
        except LLMPlanningError as exc:
            _record(collected_errors, i, exc)
            log(f"[步驟 {i} 失敗，跳過（LLM 規劃）]：{exc}")
            log(f"  → {exc.user_hint}")
            any_step_failed = True
        except AdapterError as exc:
            _record(collected_errors, i, exc)
            log(f"[步驟 {i} 失敗，跳過（adapter）]：{exc}")
            log(f"  → {exc.user_hint}")
            any_step_failed = True
        except Exception as exc:  # noqa: BLE001 — 冒煙測試要看到每一步結果，不能整支中斷
            _record(collected_errors, i, exc)
            log(f"[步驟 {i} 失敗，跳過]：{exc}")
            any_step_failed = True
        except (KeyboardInterrupt, SystemExit):
            if results_callback is not None:
                results_callback(FlowOutcome.FAILED, collected_errors)
            raise

    if any_step_failed:
        summary = _error_summary(collected_errors)
        log(summary)
        log("\n[警告] 部分步驟失敗，請檢視上方錯誤摘要")
        if results_callback is not None:
            results_callback(FlowOutcome.PARTIAL, collected_errors)
        return FlowOutcome.PARTIAL

    log("\n=== ALL GREEN：最後一步的預覽 PNG 見上方 propose 結果的 preview_path ===")
    return FlowOutcome.SUCCESS
