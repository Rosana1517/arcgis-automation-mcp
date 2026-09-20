"""本專案的錯誤類別層次。

基底 ArcGISAutomationError 讓 all-catch 在 real_flow_core.py 裡都能區分是哪一
層的問題，從而不只回傳 generic 「Unknown error」，而是傳 error_type + error_msg
兩個欄位給 CLI/GUI 顯示具體原因。

每個錯誤類別都附有 severity（SEV1–SEV4），對應 agency-agents Incident Response
Commander 的嚴重性分級：
- SEV1（🔴 Critical）：立即中斷，必須人工介入（授權問題）
- SEV2（🟠 High）：工具失敗，可修正參數重試（GP 錯誤）
- SEV3（🟡 Medium）：組態/相容性問題（LLM、Adapter）
- SEV4（🔵 Low）：資料缺失，易修正（檔案不存在）

⚠️ 串接現況（2026-09-18 修正前曾經整批斷開，見 project_state.md）：這五個類別
不是各個 adapter/LLM client 直接 raise 的目標——既有的具體例外類別（BridgeError、
LayerNotFoundError、LLMRequestError……）改成繼承對應的分類基底，讓
`except AdapterError` / `except LLMPlanningError` 這類分類 except 真的抓得到，
同時不改動任何既有 raise 語句與既有測試斷言（isinstance 關係只會變寬，不會收窄）。
唯一例外是 ProjectNotFoundError：它同時繼承 ArcGISAutomationError 與內建
`FileNotFoundError`，讓 `arcpy_legacy_data_sources.py`（拋 IOError）/
`arcpy_pro_data_sources.py`（拋內建 FileNotFoundError）可以直接改拋這個類別，
`pytest.raises(IOError)` / `pytest.raises(FileNotFoundError)` 這些既有契約測試
依然通過（因為新類別是它們的子類別）。刻意不叫這個類別「FileNotFoundError」——
跟 Python 內建同名但繼承鏈不同的類別，會讓任何在這個模組命名空間裡裸寫
`except FileNotFoundError` 的人意外只抓到其中一種，改名消除這個混淆源頭。

GeoprocessingError 的生產路徑已由 legacy_bridge_worker.py 接上：worker 端
檢測 arcpy.ExecuteError 並回傳 error_type="GeoprocessingError"，bridge 端
透過 KNOWN_ERRORS 映射成 SEV2，run_flow 的 except 分支可正確印出 user_hint。
"""
from __future__ import annotations

import builtins

_SEV1 = "SEV1"
_SEV2 = "SEV2"
_SEV3 = "SEV3"
_SEV4 = "SEV4"


class ArcGISAutomationError(Exception):
    """所有本專案自訂錯誤的基底類別。"""

    def __init__(self, message: str = "") -> None:
        self.message_key = self.__class__.__name__
        self.severity = self._severity()
        self.user_hint = self._user_hint()
        super().__init__(message)

    def _severity(self) -> str:
        return _SEV4

    def _user_hint(self) -> str:
        return ""


class ProjectNotFoundError(ArcGISAutomationError, builtins.FileNotFoundError):
    """專案檔案或資料來源不存在。

    刻意雙重繼承內建 FileNotFoundError（OSError 子類）而不是直接叫這個名字：
    adapter 層 raise 這個類別時，既有的 `pytest.raises(IOError)` /
    `pytest.raises(FileNotFoundError)` 契約測試不會被打破（isinstance 關係涵蓋
    兩者），同時 real_flow_core.py 的 `except ProjectNotFoundError` 也能正確
    分派 severity/user_hint，且不會跟內建 `FileNotFoundError` 同名造成任何在
    這個模組命名空間下裸寫 `except FileNotFoundError` 的人搞混兩種例外。
    """

    def _severity(self) -> str:
        return _SEV4

    def _user_hint(self) -> str:
        return "請確認 .mxd / .aprx 路徑正確，或檢查 ARCGIS_BLANK_MXD_SEED / ARCGIS_BLANK_APRX_SEED 環境變數指向的種子檔案。"


class LicensingError(ArcGISAutomationError):
    """授權不足或找不到 license file。"""

    def _severity(self) -> str:
        return _SEV1

    def _user_hint(self) -> str:
        return "請向開發者申請授權碼並放在與 exe 同目錄，或聯絡 IT 確認 ArcGIS 授權。"


class GeoprocessingError(ArcGISAutomationError):
    """arcpy GP 工具執行失敗（ERROR 000xxx）。"""

    def _severity(self) -> str:
        return _SEV2

    def _user_hint(self) -> str:
        return " arcpy 工具回報執行錯誤，請檢查輸入參數（如座標系統、資料集路徑）是否正確。"


class LLMPlanningError(ArcGISAutomationError):
    """LLM 規劃失敗（API 錯誤或回應格式錯誤）。"""

    def _severity(self) -> str:
        return _SEV3

    def _user_hint(self) -> str:
        return "LLM API 回應異常，請檢查 .env 中的 LLM_BASE_URL / LLM_API_KEY，或稍後重試。"


class AdapterError(ArcGISAutomationError):
    """Adapter 內部錯誤（arcpy.mapping / arcpy.mp 層級）。"""

    def _severity(self) -> str:
        return _SEV3

    def _user_hint(self) -> str:
        return "arcpy adapter 回報錯誤，請確認 ArcMap / ArcGIS Pro 安裝正常且版本相容。"


def retry_transient(callable_fn, *args, **kwargs):
    """对 SEV3（LLM 瞬態錯誤）重試最多 3 次，每次等待前一次 2 倍。

    agency-agents SRE 紀律：network timeout、HTTP 5xx、rate limit 一律視為
    瞬態，不直接報告給使用者；只有連續重試全失敗才讓上層處理。
    """
    from time import sleep

    max_attempts = 3
    delay = 1.0
    last_exc = None
    # 取出內部參數，避免傳給 callable_fn
    log_retry = kwargs.pop("_log_retry_fn", print)
    for attempt in range(1, max_attempts + 1):
        try:
            return callable_fn(*args, **kwargs)
        except LLMPlanningError as exc:
            last_exc = exc
            if attempt < max_attempts:
                log_retry(f"[重試 {attempt}/{max_attempts}] {exc}（{delay:.0f}s 後重試）")
                sleep(delay)
                delay *= 2
    raise last_exc  # noqa: WAE002
