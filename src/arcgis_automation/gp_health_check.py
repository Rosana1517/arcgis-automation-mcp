# -*- coding: utf-8 -*-
"""GP 引擎健康檢查模組。

在正式流程（read_state / propose_change / confirm_commit）之前先跑一輪極輕量的
GP 探針，確認 Python 2.7 worker 真的能在逾時內回應，避免使用者在走完 LLM 分析
與規劃步驟、花了數秒等 product_info 回傳之後，才在第 N 步遇到
BridgeTimeoutError 而一無所獲。

根因：這台機器的 ArcGIS 授權子系統顯示「Authorized: No」。
read_state（走 arcpy.mapping.MapDocument()）不觸發授權 checkout，永遠秒回；
propose_change（走 MakeXYEventLayer_management 等 GP 工具）需要 ArcInfo license，
直接卡死在授權握手層級，只能靠 bridge adapter 的 60s timeout 強制終止。
本模組讓這種狀態在步驟 0 之後、步驟 1 之前就暴露，並給出明確的操作指引。
"""
from __future__ import annotations

from arcgis_automation.adapters.arcpy_legacy_bridge_adapter import (
    ArcMapLegacyBridgeAdapter,
    BridgeTimeoutError,
)
from arcgis_automation.engine_router import _resolve_bridge_timeout_seconds

# 健康檢查用的 timeout：要比正式流程短，讓有問題的機器儘快暴露，
# 不要跟 propose_change 一樣等滿 60 秒才中斷。
_GP_PROBE_TIMEOUT_SECONDS = 15


class GPHealthCheckError(Exception):
    """GP 健康檢查失敗。

    這表示這台機器的 ArcGIS 授權子系統有問題（典型訊號：lmgrd 在跑但
    Authorized: No）。程式碼層面沒有可修復的 bug；解決方式是用合法管道
    取得有效授權，或換一台授權正常的機器。
    """


def probe_gp_health(python27_exe: str) -> None:
    """用輕量 GP 探針驗證 bridge adapter 可以正常回應。

    探針方法：呼叫 Python 2.7 worker 的 `product_info`，這只是調用
    `arcpy.ProductInfo()` 然後回傳字串——在授權正常的機器上毫秒級完成；
    在授權未啟用的機器上會卡死在 FlexNet 授權握手層級。

    Raises:
        GPHealthCheckError: worker 完全無法回應（timeout 或非預期的錯誤訊息）。
    """
    timeout_seconds = _resolve_bridge_timeout_seconds() or _GP_PROBE_TIMEOUT_SECONDS
    adapter = ArcMapLegacyBridgeAdapter(python27_exe=python27_exe, timeout_seconds=timeout_seconds)
    try:
        result = adapter.product_info()
    except BridgeTimeoutError as exc:
        raise GPHealthCheckError(
            "GP 引擎無回應（probe 在 {} 秒內超時）。\n"
            "這台機器的 ArcGIS 授權子系統可能未正確啟用（ArcGIS Administrator 檢查「Authorized」狀態）。\n"
            "解決方式：透過合法管道取得有效授權，或換一台授權正常的機器。".format(timeout_seconds)
        ) from exc
    if not result or "ArcMap" not in result and "ArcInfo" not in result:
        raise GPHealthCheckError(
            "GP probe 回傳了無意義的結果：%r。可能是授權未啟用。" % result
        )
