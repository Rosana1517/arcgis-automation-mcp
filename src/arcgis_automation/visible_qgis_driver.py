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

## `--code` 的三個實測陷阱（3.44.15 驗證；4.2.3 不支援，是 build-specific）

1. **不注入 `__file__`** → 路徑一律靠環境變數傳。
2. **`sys.argv == ['']`** → 不能從參數取東西。
3. **執行時主視窗還沒展開**（canvas 只有 100x30）→ 實質工作要用
   `QTimer.singleShot` 延遲到事件循環跑起來。

## 為什麼演算法一定要背景跑（實測，非推論）

主執行緒 `time.sleep(12)` 時 `IsHungAppWindow` 立刻轉 `True`、
`SendMessageTimeoutW(WM_NULL, SMTO_ABORTIFHUNG)` 連續 14 次逾時：
**主執行緒阻塞超過 5 秒，Windows 就標「沒有回應」**。改用
`QgsProcessingAlgRunnerTask`（不是手搓 `QgsTask.fromFunction`）——它是官方
「演算法當任務跑」API，`executed(bool, dict)` 在**主執行緒**發射，正好對上
「背景算、主執行緒載入」。陷阱：`processing.run(alg, params, task=task)` 的
`task` 會被 `**kwargs` 併進參數表（unknown parameter: task）。

## 為什麼 `context` / `feedback` 要存進 `_state["busy"]`

它們是 C++ 物件的 Python 包裝。只放區域變數 → 函式返回引用計數歸零 →
C++ 物件銷毀 → 背景執行緒讀已釋放記憶體 → **`0xC0000005`**（實測踩過）。

## ready 的語意：指定專案時＝「QGIS 起來了**而且**專案進來了」

實測 `--code` 在 `--project` 載入之後才執行，所以第一個 tick 通常就成立。
保留輪詢是為了另一種情況：專案損毀／版本不符時 QGIS 照樣起得來、只是沒有
專案——那時要能回報「開了但沒載入」，而不是讓 host 把圖層加進空白專案。

協定（檔案輪詢，不用 socket／stdout——exe 是 GUI 子系統，收不到 stdout）：
- host → `cmd.json`：`{"seq": N, "action": ...}`
- driver → `result.json`：`{"seq": N, "result": {...}}`
- driver → `heartbeat.json`：每個 tick 更新（host 靠它的 mtime 判斷「還活著」
  還是「已失聰」，見 `visible_qgis.QgisVisibleSession.call`）
- driver → `progress.json`：演算法執行期間的百分比
- driver → `ready.json`：握手完成（區分「QGIS 起來了」與「driver 活了」）

關窗流程（為何關窗前要 `setDirty(False)`、為何專案不寫回原檔）寫在 host 端
`arcgis_automation/visible_qgis.py` 的模組說明裡——那份文件不會被 exec，
比較好讀也比較好維護。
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
if not SESSION:
    # 本檔只能由 QGIS 的 `--code` 載入（那時 host 會設好 SESSION 並餵指令）。
    # 少了這道檢查，直接 `import visible_qgis_driver` 會把 result.json 寫進**目前
    # 工作目錄**、還回報「成功」——一個看起來完全正常的假產物，比報錯更難查。
    raise SystemExit("QGIS_VISIBLE_SESSION 未設定：本檔只能由 QGIS --code 載入。")
LABEL = os.environ.get("QGIS_VISIBLE_LABEL", "")
ACTIONS_PATH = os.environ.get("QGIS_VISIBLE_ACTIONS", "")
# 要 QGIS 開的專案檔（空字串＝維持空白專案）。是否寫回原檔由 host 明確指定。
PROJECT = os.environ.get("QGIS_VISIBLE_PROJECT", "")
SAVE_PROJECT = os.environ.get("QGIS_VISIBLE_SAVE", "") == "1"

_ASYNC = object()  # _dispatch 回傳此哨兵＝「已排進背景，先不要寫 result」

_state = {"seq": 0, "stop": False, "busy": None, "progress": -1.0,
          "titled": False, "last_finished": None,
          # ready 的語意：有指定專案時＝「專案也載入了」。實測 --code 在專案
          # 載入之後才執行，所以這裡通常第一個 tick 就成立；保留輪詢是為了
          # 專案損毀／版本不符時能給出「開了但沒載入」而不是靜默空白專案。
          "ready": not PROJECT, "ready_deadline": time.monotonic() + 20.0}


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
        # 帶回專案狀態：host 要靠 dirty 判斷「使用者在視窗裡改的東西被丟掉了」，
        # 這件事不能只有我們知道。存回是明確要求才做的事，且一定先備份。
        state = _project_state()
        if SAVE_PROJECT:
            state.update(_save_project_if_requested())
        return {"ok": True, "shutdown": True, "project": state}
    handler = _ACTIONS.get(action)
    if handler is None:
        return {"ok": False, "error": "未知的 action：%r" % (action,)}
    return handler(cmd)


def _same_path(left, right):
    return (os.path.normcase(os.path.normpath(left or ""))
            == os.path.normcase(os.path.normpath(right or "")))


def _announce_ready():
    """握手訊號：有指定專案時，這裡才代表「QGIS 起來了**而且**專案進來了」。"""
    try:
        info = _project_state()
    except Exception:  # noqa: BLE001 — 絕不讓例外從 QTimer 的回呼冒出去
        info = {"file": ""}
    loaded = bool(info["file"]) and _same_path(info["file"], PROJECT)
    timed_out = time.monotonic() >= _state["ready_deadline"]
    if not loaded and not timed_out:
        return False
    _state["ready"] = True
    _write("ready.json", {"pid": os.getpid(), "poll_ms": POLL_MS,
                          "project_requested": PROJECT,
                          "project_loaded": loaded, "project_file": info["file"]})
    return True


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

    **開了使用者的專案時一律不改標題**：`setTitle` 會弄髒專案，關窗時就
    分不清「使用者真的改了東西」還是「只是被我們改了標題」，而那個判斷
    正是關窗報告「有未保存變更」的唯一依據。
    """
    if _state["titled"] or not LABEL or PROJECT:
        return
    try:
        from qgis.core import QgsProject
        was_dirty = QgsProject.instance().isDirty()
        QgsProject.instance().setTitle(LABEL)
        if not was_dirty:  # 只撤銷我們造成的 dirty；無條件清掉會把使用者真改的洗掉
            QgsProject.instance().setDirty(False)
        _state["titled"] = True
    except Exception:  # noqa: BLE001 — 標題只是輔助辨識，失敗不影響執行
        pass


def _tick():
    if _state["stop"]:
        return
    if not _state["ready"] and not _announce_ready():
        _schedule()  # 專案還沒進來：先不要接指令，否則會加到即將被取代的專案上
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
        _write_result(result)
        if result.get("shutdown"):
            _state["stop"] = True
            _close_window()
            return
    _schedule()


def _write_result(result):
    """結果一定要寫得出去；寫不出去就寫「寫不出去」，但**絕不能斷了 tick 鏈**。

    實測踩過：result 裡混進不可 JSON 序列化的 Qt 物件（`QgsProjectVersion`）→
    `json.dump` 拋 TypeError → 例外從 QTimer 回呼冒出去 → 之後不再排程 → 心跳
    停止、host 判「失聰」，真正的原因一個字都沒回報。指令失敗可以，司機不能死。
    """
    try:
        _write("result.json", {"seq": _state["seq"], "result": result})
        return
    except Exception as exc:  # noqa: BLE001
        reason = repr(exc)
    try:
        _write("result.json", {"seq": _state["seq"],
                               "result": {"ok": False,
                                          "error": "結果無法序列化：%s" % reason}})
    except Exception:  # noqa: BLE001
        pass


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
    if _state["ready"]:
        _write("ready.json", {"pid": os.getpid(), "poll_ms": POLL_MS,
                              "project_requested": "", "project_loaded": True,
                              "project_file": ""})
    else:
        _announce_ready()  # 專案已載入就直接寫；否則等 _tick 輪詢
    _schedule()
except Exception as _exc:  # noqa: BLE001
    try:
        _write("result.json", {"seq": 0,
                               "result": {"ok": False,
                                          "error": "driver 啟動失敗：%r" % (_exc,)}})
    except Exception:  # noqa: BLE001
        pass
