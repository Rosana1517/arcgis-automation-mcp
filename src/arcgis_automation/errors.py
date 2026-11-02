# -*- coding: utf-8 -*-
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
import sys

if sys.version_info[0] >= 3:
    import builtins
    _FILE_NOT_FOUND = builtins.FileNotFoundError
else:
    _FILE_NOT_FOUND = IOError  # Python 2 無 FileNotFoundError，用其父類 IOError 代替

_SEV1 = "SEV1"
_SEV2 = "SEV2"
_SEV3 = "SEV3"
_SEV4 = "SEV4"


class ArcGISAutomationError(Exception):
    """所有本專案自訂錯誤的基底類別。"""

    def __init__(self, message=""):
        self.message_key = self.__class__.__name__
        self.severity = self._severity()
        self.user_hint = self._user_hint()
        super(ArcGISAutomationError, self).__init__(message)

    def _severity(self):
        return _SEV4

    def _user_hint(self):
        return ""


_ProjectNotFoundErrorBases = (ArcGISAutomationError, _FILE_NOT_FOUND)
ProjectNotFoundError = type('ProjectNotFoundError', _ProjectNotFoundErrorBases, {
    '__doc__': (
        "專案檔案或資料來源不存在。\n\n"
        "刻意雙重繼承內建 FileNotFoundError（OSError 子類）而不是直接叫這個名字："
        "adapter 層 raise 這個類別時，既有的 `pytest.raises(IOError)` /\n"
        "`pytest.raises(FileNotFoundError)` 契約測試不會被打破（isinstance 關係涵蓋\n"
        "兩者），同時 real_flow_core.py 的 `except ProjectNotFoundError` 也能正確\n"
        "分派 severity/user_hint，且不會跟內建 `FileNotFoundError` 同名造成任何在\n"
        "這個模組命名空間下裸寫 `except FileNotFoundError` 的人搞混兩種例外。"
    ),
    '_severity': lambda self: _SEV4,
    '_user_hint': lambda self: (
        "請確認 .mxd / .aprx 路徑正確，或檢查 ARCGIS_BLANK_MXD_SEED / "
        "ARCGIS_BLANK_APRX_SEED 環境變數指向的種子檔案。"
    ),
})
del _ProjectNotFoundErrorBases


class LicensingError(ArcGISAutomationError):
    """授權不足或找不到 license file。"""

    def _severity(self):
        return _SEV1

    def _user_hint(self):
        return "請向開發者申請授權碼並放在與 exe 同目錄，或聯絡 IT 確認 ArcGIS 授權。"


class GeoprocessingError(ArcGISAutomationError):
    """arcpy GP 工具執行失敗（ERROR 000xxx）。"""

    def _severity(self):
        return _SEV2

    def _user_hint(self):
        return " arcpy 工具回報執行錯誤，請檢查輸入參數（如座標系統、資料集路徑）是否正確。"


class LLMPlanningError(ArcGISAutomationError):
    """LLM 規劃失敗（API 錯誤或回應格式錯誤）。"""

    def _severity(self):
        return _SEV3

    def _user_hint(self):
        return "LLM API 回應異常，請檢查 .env 中的 LLM_BASE_URL / LLM_API_KEY，或稍後重試。"


class AdapterError(ArcGISAutomationError):
    """Adapter 內部錯誤（arcpy.mapping / arcpy.mp 層級）。"""

    def _severity(self):
        return _SEV3

    def _user_hint(self):
        return "arcpy adapter 回報錯誤，請確認 ArcMap / ArcGIS Pro 安裝正常且版本相容。"


class ImageReadError(ArcGISAutomationError):
    """參考圖面影像檔案無法讀取（不存在、被佔用、無權限）。"""

    def _severity(self):
        return _SEV4

    def _user_hint(self):
        return "參考圖面檔案無法讀取，請確認檔案存在且未被其他程式鎖定，或改用手動上傳圖片。"


class WorkspaceBusyError(ArcGISAutomationError):
    """同一個專案檔已經有另一個執行在寫它（SPEC v2.5 §24 WorkspaceLock）。

    這不是設定錯誤，也不是「重試就會好」的瞬態錯誤——是**正確的互斥行為**：
    兩個執行同時寫同一個 .mxd／.aprx 會撞 ArcGIS schema lock 或直接把檔案寫壞。
    訊息由 workspace_lock 組好（含專案檔名、開始時間、來源工作流），GUI 原樣
    顯示 str(exc)，所以這裡不再加英文類名前綴。
    """

    def _severity(self):
        return _SEV3

    def _user_hint(self):
        return "請等另一個執行結束後再執行同一個專案；不同專案可以同時執行。"


class RuntimeLaneTimeout(ArcGISAutomationError):
    """等不到 per-runtime 序列化車道（SPEC v2.5 §24 RuntimeLane）。

    與 WorkspaceBusyError 不同：那是「同一專案不准並存」的立即錯誤，這是
    「同一引擎一次只跑一個、你排隊等太久」的逾時——引擎層（arcpy／QGIS）一次
    只應有一個 GP 作業在跑，除非有實機證據證明並行安全。
    """

    def _severity(self):
        return _SEV3

    def _user_hint(self):
        return "同一個 GIS 引擎正在執行另一個作業；請等它完成，或稍後重試。"


class RuntimeLaneCancelled(ArcGISAutomationError):
    """排隊等待 RuntimeLane 期間被取消（SPEC v2.5 §24 Cancellation）。"""

    def _severity(self):
        return _SEV4

    def _user_hint(self):
        return "執行在排隊階段被取消，未進入引擎，無任何副作用。"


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
    log_retry = kwargs.pop("_log_retry_fn", None) or (lambda *a, **kw: None)
    for attempt in range(1, max_attempts + 1):
        try:
            return callable_fn(*args, **kwargs)
        except LLMPlanningError as exc:
            last_exc = exc
            if attempt < max_attempts:
                log_retry("[重試 {0}/{1}] {2}（{3:.0f}s 後重試）".format(attempt, max_attempts, exc, delay))
                sleep(delay)
                delay *= 2
    raise last_exc  # noqa: WAE002
