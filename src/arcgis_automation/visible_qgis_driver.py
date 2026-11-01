# -*- coding: utf-8 -*-
"""在 QGIS 進程內執行的指令驅動器（由 `qgis-ltr-bin.exe --code` 載入）。

**這不是一般模組**，是被 `exec()` 執行的腳本，因此有三條硬約束：
① 不注入 `__file__`（路徑一律走環境變數）；② 任何未捕捉的例外都會讓 QGIS
彈 modal 錯誤框、把進程卡成「活著但沒反應」，所以每一層都 try/except；
③ 執行時主視窗還沒展開（canvas 只有 100x30），實質工作必須用
`QTimer.singleShot` 排到事件循環裡。

本檔只負責**輪詢／協定／生命週期**；動作處理（`ping` / `add_layer` /
`remove_layer` / `snapshot` / `run_algorithm` / `cancel`）在
`visible_qgis_driver_actions.py`，以 `exec(..., globals())` 注入同一個
命名空間——拆檔純粹是為了守住單檔 300 行的專案規則。

協定（檔案輪詢，不用 socket／stdout——exe 是 GUI 子系統，收不到 stdout）：
- host → `cmd.json`：`{"seq": N, "action": ...}`
- driver → `result.json`：`{"seq": N, "result": {...}}`
- driver → `heartbeat.json`：每個 tick 更新（host 靠它的 mtime 判斷「還活著」
  還是「已失聰」，見 `visible_qgis.QgisVisibleSession.call`）
- driver → `progress.json`：演算法執行期間的百分比
- driver → `ready.json`：握手完成（區分「QGIS 起來了」與「driver 活了」）

設計理由（為何要非同步、為何用 `QgsProcessingAlgRunnerTask`、為何 context
必須保持存活、為何關窗前要 `setDirty(False)`）全部寫在
`arcgis_automation/visible_qgis.py` 的模組說明裡——那份文件在 host 端，
不會被 exec，比較好讀也比較好維護。
"""
import json
import os
import time
import traceback

_RAW_POLL_MS = os.environ.get("QGIS_VISIBLE_POLL_MS", "400")
try:
    POLL_MS = int(_RAW_POLL_MS)
except (TypeError, ValueError):
    POLL_MS = 400

SESSION = os.environ.get("QGIS_VISIBLE_SESSION", "")
LABEL = os.environ.get("QGIS_VISIBLE_LABEL", "")
ACTIONS_PATH = os.environ.get("QGIS_VISIBLE_ACTIONS", "")

_ASYNC = object()  # _dispatch 回傳此哨兵＝「已排進背景，先不要寫 result」

_state = {"seq": 0, "stop": False, "busy": None, "progress": -1.0,
          "titled": False, "last_finished": None}


def _write(name, payload):
    """原子寫入（先寫 .tmp 再 replace），避免 host 讀到半個 JSON。"""
    tmp = os.path.join(SESSION, name + ".tmp")
    dst = os.path.join(SESSION, name)
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False)
    os.replace(tmp, dst)


def _read_cmd():
    try:
        with open(os.path.join(SESSION, "cmd.json"), encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return None


def _iface():
    import qgis.utils
    iface = getattr(qgis.utils, "iface", None)
    if iface is None:
        raise RuntimeError("iface 尚未建立（QGIS GUI 未就緒）")
    return iface


def _load_actions():
    """把動作層注入本命名空間（與 `--code` 載入本檔是同一種機制）。"""
    if not ACTIONS_PATH:
        raise RuntimeError("沒有設定 QGIS_VISIBLE_ACTIONS")
    with open(ACTIONS_PATH, encoding="utf-8") as handle:
        exec(compile(handle.read(), ACTIONS_PATH, "exec"), globals())  # noqa: S102


def _close_window():
    """先標記專案乾淨再關窗——否則 `closeEvent` 會彈「是否儲存」modal，
    進程不結束，host 只能等 timeout 再 taskkill（實測固定多花 11 秒）。
    必須在圖層都載入**之後**才呼叫（這裡是 shutdown 階段，位置正確）。"""
    try:
        from qgis.core import QgsProject
        QgsProject.instance().setDirty(False)
    except Exception:  # noqa: BLE001
        pass
    try:
        _iface().mainWindow().close()
    except Exception:  # noqa: BLE001 — 關不掉就交給 host 的 taskkill
        pass


def _dispatch(cmd):
    action = cmd.get("action")
    if action == "shutdown":
        return {"ok": True, "shutdown": True}
    handler = _ACTIONS.get(action)
    if handler is None:
        return {"ok": False, "error": "未知的 action：%r" % (action,)}
    return handler(cmd)


def _beat():
    """心跳：host 靠它的 mtime 區分「還在算」與「已失聰」。"""
    try:
        _write("heartbeat.json", {"seq": _state["seq"],
                                  "busy": bool(_state["busy"]),
                                  "ts": time.time()})
    except Exception:  # noqa: BLE001
        pass


def _title_once():
    """標記「這是自動化開的視窗」。**必須設專案標題，不是視窗標題**。

    實測（架構師，2026-10-31）：`mainWindow().setWindowTitle(...)` 一載入
    圖層就被打回 `*無標題專案 — QGIS`——QGIS 的標題列是
    `<dirty 星號><專案標題> — QGIS` 重新組出來的。改設
    `QgsProject.instance().setTitle(...)` 才會存活（實測跨載入仍在）。

    副作用：`setTitle` 本身會把專案標成 dirty，所以它**不能**當成避免
    modal 的手段——`_close_window()` 的 `setDirty(False)` 仍然必要。
    """
    if _state["titled"] or not LABEL:
        return
    try:
        from qgis.core import QgsProject
        QgsProject.instance().setTitle(LABEL)
        _state["titled"] = True
    except Exception:  # noqa: BLE001 — 標題只是輔助辨識，失敗不影響執行
        pass


def _tick():
    if _state["stop"]:
        return
    _title_once()
    _beat()
    _reap_stuck_task()
    cmd = _read_cmd()
    fresh = isinstance(cmd, dict) and int(cmd.get("seq", 0)) > _state["seq"]
    if _state["busy"] is not None:
        # busy 期間仍要讀 cmd.json：否則取消只剩 kill 一條路，關閉時
        # shutdown 必定逾時，正常結束都變成 taskkill /F 從中間砍斷。
        if fresh and cmd.get("action") == "cancel":
            _state["seq"] = int(cmd["seq"])
            try:
                _action_cancel(cmd)
            except Exception:  # noqa: BLE001
                pass
        _schedule()
        return
    if fresh:
        _state["seq"] = int(cmd["seq"])
        try:
            result = _dispatch(cmd)
        except Exception as exc:  # noqa: BLE001 — 絕不讓例外冒到 exec 層
            _state["busy"] = None  # 半途失敗也要放掉，否則永久失聰
            result = {"ok": False, "error": str(exc),
                      "traceback": traceback.format_exc()}
        if result is _ASYNC:
            _schedule()
            return
        _write("result.json", {"seq": _state["seq"], "result": result})
        if result.get("shutdown"):
            _state["stop"] = True
            _close_window()
            return
    _schedule()


def _schedule():
    try:
        from qgis.PyQt.QtCore import QTimer
        QTimer.singleShot(POLL_MS, _tick)
    except Exception as exc:  # noqa: BLE001
        _write("result.json", {"seq": _state["seq"],
                               "result": {"ok": False,
                                          "error": "排程失敗：%r" % (exc,)}})


# ── 進入點 ──────────────────────────────────────────────────────────────────
# 先宣告 ready 再排程：host 靠 ready.json 判斷 --code 是否真的生效，
# 這是區分「QGIS 起來了」與「driver 活了」的唯一可靠訊號。
try:
    _load_actions()
    _write("ready.json", {"pid": os.getpid(), "poll_ms": POLL_MS})
    _schedule()
except Exception as _exc:  # noqa: BLE001
    try:
        _write("result.json", {"seq": 0,
                               "result": {"ok": False,
                                          "error": "driver 啟動失敗：%r" % (_exc,)}})
    except Exception:  # noqa: BLE001
        pass
