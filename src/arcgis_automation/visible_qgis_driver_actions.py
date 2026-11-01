# -*- coding: utf-8 -*-
"""driver 的動作層：被 `visible_qgis_driver.py` 以 `exec(..., globals())` 載入。

**這不是獨立模組**——它與 driver 共用同一個 globals，因此可以直接用
`_write` / `_state` / `_iface` / `traceback` 等 driver 已定義的名字。
拆出來只是為了守住「單檔 300 行」的專案規則：這裡全是「跟 QGIS 物件打交道」
的邏輯，與 driver 的「輪詢／協定／生命週期」是不同的關注點。
"""
_RASTER_EXT = (".tif", ".tiff", ".img", ".asc", ".vrt", ".jp2", ".png", ".jpg")


def _project_layer_names():
    from qgis.core import QgsProject
    return [layer.name() for layer in QgsProject.instance().mapLayers().values()]


def _project_state():
    """專案現況：檔案路徑、是否 dirty、圖層數。

    `dirty` 是「關窗時有沒有東西被丟掉」的唯一依據。我們**刻意不寫回原檔**：
    QGIS 存檔會用當前版本把整份專案重寫一遍，之後用舊版 QGIS 可能就打不開
    ——自動化工具不該替使用者做這種不可逆的格式升級。代價是「有變更被丟棄」
    必須誠實回報，不能靜默。
    """
    try:
        from qgis.core import QgsProject
        project = QgsProject.instance()
        return {"file": project.fileName() or "",
                "dirty": bool(project.isDirty()),
                "layers": len(project.mapLayers())}
    except Exception as exc:  # noqa: BLE001
        return {"file": "", "dirty": False, "layers": 0, "error": str(exc)}


def _zoom_if_outside(layer):
    """新圖層不在當前視野才縮放。

    每步都無條件 `zoomToFullExtent()` 會把使用者的 pan/zoom 清掉——「可以
    互動地看」就變成假的，V4（pan 後 extent 改變）也永遠測不出來。
    """
    try:
        canvas = _iface().mapCanvas()
        if layer is not None and not canvas.extent().contains(layer.extent()):
            canvas.setExtent(layer.extent())
            canvas.refresh()
    except Exception:  # noqa: BLE001 — 縮放失敗不該讓整個指令失敗
        pass


def _action_ping(_payload):
    from qgis.core import Qgis
    canvas = _iface().mapCanvas()
    return {"ok": True, "qgis_version": Qgis.QGIS_VERSION,
            "canvas_size": [canvas.width(), canvas.height()],
            "async_algorithm": True, "supports_cancel": True,
            "project": _project_state(),
            "project_layers": _project_layer_names()}


def _action_add_layer(payload):
    iface = _iface()
    path = payload["path"]
    layer = iface.addVectorLayer(path, payload.get("name") or "", "ogr")
    if layer is None or not layer.isValid():
        raise RuntimeError("圖層載入失敗或無效：%s" % path)
    _zoom_if_outside(layer)
    return {"ok": True, "layer": layer.name(),
            "feature_count": layer.featureCount(),
            "project_layers": _project_layer_names()}


def _action_remove_layer(payload):
    """卸載圖層、釋放 OGR handle。

    清理輸出檔前必須先做——viewer 還持有 handle 時 `os.remove` 會回
    WinError 32（檔案被佔用），那是「刪不掉」而不是「不該刪」。
    `name` 留空＝卸載全部。
    """
    from qgis.core import QgsProject
    wanted = payload.get("name") or ""
    project = QgsProject.instance()
    removed = []
    for layer in list(project.mapLayers().values()):
        if not wanted or layer.name() == wanted:
            removed.append(layer.name())
            project.removeMapLayer(layer.id())
    return {"ok": True, "removed": removed,
            "project_layers": _project_layer_names()}


def _action_snapshot(payload):
    """把畫布存成 PNG——「引擎自己渲染」的機械證據（V2）。

    `saveAsImage` 是 void（回 `None`），**不能用回傳值判斷成敗**；判準是
    檔案存在且 size > 0（架構師實測：真的畫出來的圖是 31172 bytes）。
    """
    path = payload["path"]
    canvas = _iface().mapCanvas()
    canvas.refreshAllLayers()
    canvas.saveAsImage(path)
    exists = os.path.isfile(path)
    return {"ok": bool(exists and os.path.getsize(path) > 0),
            "path": path,
            "size": os.path.getsize(path) if exists else 0}


def _load_output_layer(path):
    """把演算法輸出檔載進專案（**必須在主執行緒**），回傳圖層物件。"""
    from qgis.core import QgsProject, QgsRasterLayer, QgsVectorLayer
    name = os.path.splitext(os.path.basename(path))[0]
    if path.lower().endswith(_RASTER_EXT):
        layer = QgsRasterLayer(path, name)
    else:
        layer = QgsVectorLayer(path, name, "ogr")
    if not layer.isValid():
        return None
    QgsProject.instance().addMapLayer(layer)
    return layer


def _finish(seq, result):
    """唯一的終點。必須冪等：`executed` 與 `taskTerminated` 可能都發。"""
    if _state["last_finished"] == seq:
        return
    _state["last_finished"] = seq
    _state["busy"] = None
    _state["progress"] = -1.0
    _write("result.json", {"seq": seq, "result": result})


def _on_progress(seq, value):
    """節流寫入：進度變化 <2% 不落盤，避免每要素一次 IO。"""
    try:
        percent = round(float(value), 1)
        if percent - _state["progress"] < 2.0:
            return
        _state["progress"] = percent
        _write("progress.json", {"seq": seq, "percent": percent})
    except Exception:  # noqa: BLE001
        pass


def _on_executed(seq, successful, results):
    """主執行緒：載入輸出圖層、刷新畫布、回報結果。"""
    try:
        busy = _state["busy"] or {}
        task = busy.get("task")
        cancelled = bool(task is not None and task.isCanceled())
        if not successful:
            _finish(seq, {"ok": False, "cancelled": cancelled,
                          "error": ("演算法已取消" if cancelled
                                    else "演算法未成功完成（參數無效或資料無法讀取）")})
            return
        loaded = []
        for value in (results or {}).values():
            if isinstance(value, str) and os.path.exists(value):
                layer = _load_output_layer(value)
                if layer is not None:
                    loaded.append(layer.name())
                    _zoom_if_outside(layer)
        _iface().mapCanvas().refreshAllLayers()
        _finish(seq, {"ok": True, "cancelled": False, "loaded_layers": loaded,
                      "outputs": sorted(results or {}),
                      "project_layers": _project_layer_names()})
    except Exception as exc:  # noqa: BLE001 — 絕不讓例外冒到 exec 層
        _finish(seq, {"ok": False, "cancelled": False, "error": str(exc),
                      "traceback": traceback.format_exc()})


def _on_terminated(seq):
    """任務被終止（取消／管理器丟棄）：`executed` 可能永遠不來，這裡是保險。"""
    _finish(seq, {"ok": False, "cancelled": True, "error": "背景任務被終止"})


def _action_run_algorithm(payload):
    from qgis.core import (QgsApplication, QgsProcessingAlgRunnerTask,
                           QgsProcessingContext, QgsProcessingFeedback)
    algorithm = payload["algorithm"]
    params = payload.get("params", {})
    alg = QgsApplication.processingRegistry().algorithmById(algorithm)
    if alg is None:
        raise RuntimeError("找不到演算法：%s" % algorithm)

    seq = _state["seq"]
    # 刻意不 setProject：context 會被背景執行緒使用，不得觸碰專案狀態。
    # 因此 params 只接受「檔案路徑／純量」——與 CLI 路徑的參數形態一致。
    context = QgsProcessingContext()
    feedback = QgsProcessingFeedback()
    task = QgsProcessingAlgRunnerTask(alg, params, context, feedback)
    task.executed.connect(lambda ok, res: _on_executed(seq, ok, res))
    task.taskTerminated.connect(lambda: _on_terminated(seq))
    task.progressChanged.connect(lambda value: _on_progress(seq, value))
    # context / feedback / task **必須**存活到 executed 發射：它們是 Python
    # 包裝的 C++ 物件，只放區域變數的話函式一返回引用計數歸零 → 物件被銷毀
    # → 背景執行緒讀已釋放記憶體 → 0xC0000005（實測在第一個進度訊號前就崩）。
    _state["busy"] = {"seq": seq, "task": task, "started": time.monotonic(),
                      "context": context, "feedback": feedback}
    QgsApplication.taskManager().addTask(task)
    return _ASYNC


def _reap_stuck_task():
    """任務已結束卻沒回報 → 主動補寫結果。

    沒有這一段，`busy` 會永遠非 None，`_tick` 之後每個指令都提早返回，
    整個 session 變成聾子：連 shutdown 都收不到，`close()` 只能強殺。
    """
    busy = _state["busy"]
    if not busy:
        return
    try:
        from qgis.core import QgsTask
        status = busy["task"].status()
    except Exception:  # noqa: BLE001
        return
    if status in (QgsTask.Complete, QgsTask.Terminated):
        _finish(busy["seq"], {"ok": False,
                              "cancelled": status == QgsTask.Terminated,
                              "error": "背景任務已結束但沒有回報結果（訊號遺失）"})


def _action_cancel(_payload):
    """合作取消：不等待結果，取消的結論由 `_on_executed` 回報。"""
    busy = _state["busy"]
    if not busy:
        return {"ok": True, "cancelled": False, "note": "沒有進行中的演算法"}
    busy["task"].cancel()
    return {"ok": True, "cancelled": True, "seq": busy["seq"]}


_ACTIONS = {"ping": _action_ping, "add_layer": _action_add_layer,
            "remove_layer": _action_remove_layer,
            "snapshot": _action_snapshot,
            "run_algorithm": _action_run_algorithm, "cancel": _action_cancel}
