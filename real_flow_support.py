"""real_flow_core 的流程結果型別與錯誤彙總支援（從 real_flow_core.py 拆出）。

這裡只放型別跟輔助函式：FlowOutcome、callback 型別、_record/_error_summary、
_fail 早退樣板、_llm_error_msg——run_flow() 本體跟環境/.env 工具留在
real_flow_core.py，並從本模組 re-export 這些名字（既有 importer 與測試
都仍從 real_flow_core 取用，零修改）。
"""
from __future__ import annotations

from enum import Enum
from typing import Callable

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
