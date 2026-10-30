# -*- coding: utf-8 -*-
"""GUI 主流程控制器：輸入驗證、背景執行、結果處理。被 real_flow_gui_main.py 導入。"""
from __future__ import annotations

import os
import queue
import tempfile

from arcgis_automation.gui_presets import RESULT_MESSAGES, STEP_LABELS, TASKS
from real_flow_core import FlowOutcome, _error_summary, run_flow


def demo_project_path() -> str:
    """示範用的暫存專案路徑，交給 adapter 的「自動建立空白專案」去生成。

    副檔名要跟本機實際偵測到的引擎一致（.mxd 給 ArcMap、.aprx 給 Pro）——
    偵測由服務層代理（GUI 不自行 probe，紅線 §3-5），偵測失敗退回 .mxd：
    這個專案的部署目標是 ArcMap 10.4.1。
    """
    from arcgis_automation.workflow import service as workflow_service
    extension = workflow_service.demo_project_extension()
    return os.path.join(tempfile.gettempdir(),
                        "arcgis_automation_demo", "demo_map" + extension)


def validate_inputs(root_gui) -> str | None:
    selected_tab = getattr(root_gui, "_current_tab", "task")
    project_path = root_gui._project_path_var.get().strip()
    image = root_gui._image_var.get().strip() or None
    output_dir = root_gui._output_var.get().strip() or None
    data_sources = root_gui._data_sources
    text = root_gui._desc_box.get("1.0", "end").strip() or None
    if selected_tab == "task":
        if not root_gui._selected_task_id:
            return "請先在上方選擇一個任務。"
        task = next(t for t in TASKS if t["id"] == root_gui._selected_task_id)
        if task["needs_project"] and not project_path:
            return "請填寫「專案地圖檔案」路徑。"
        if task["needs_project"] and project_path and not project_path.lower().endswith((".mxd", ".aprx")):
            return f"專案路徑必須是 .mxd 或 .aprx 檔案：{project_path}"
        if task["needs_image"] and not image:
            return "此任務需要「參考圖面影像」，請填寫或上傳一張圖片。"
        if image and not os.path.isfile(image):
            return f"找不到範例圖面檔案：{image}"
        if task["needs_sources"] and not data_sources:
            return "此任務需要至少一個「資料來源檔案」。"
        for src in data_sources:
            if not os.path.exists(src):
                return f"找不到資料來源：{src}"
        if not text and not data_sources:
            return "請填寫需求描述，或加入資料來源檔案（至少給一個）。"
    elif selected_tab == "handbook":
        if not getattr(root_gui, "_selected_workflow_id", None):
            return "請先在工作流卡片中選一個工作流。"
    if output_dir and not os.path.isdir(output_dir):
        return f"找不到輸出資料夾：{output_dir}"
    return None


def build_pre_run_text(root_gui) -> tuple[str, str | None, str | None]:
    project_path = root_gui._project_path_var.get().strip()
    text = root_gui._desc_box.get("1.0", "end").strip() or None
    image = root_gui._image_var.get().strip() or None
    data_sources = root_gui._data_sources
    output_dir = root_gui._output_var.get().strip() or None
    parts = []
    if data_sources and text:
        parts.append(text)
        parts.append("\n\n【資料來源檔案】已選好的匯入資料：\n" + "\n".join(f"  • {s}" for s in data_sources))
    elif data_sources:
        parts.append("請把以下資料來源匯入圖面：\n" + "\n".join(f"  • {s}" for s in data_sources))
    elif text:
        parts.append(text)
    text = "\n".join(parts) or None
    if output_dir:
        if text:
            text = text + f"\n\n【輸出資料夾】{output_dir}"
        else:
            text = f"請將輸出結果儲存至資料夾：{output_dir}"
    return project_path, text, image


def run_background(project_path: str, text: str | None, image: str | None, log_handler, log_queue) -> None:
    outcome = FlowOutcome.FAILED
    try:
        def _on_results(result_outcome: FlowOutcome, errors: list[dict]) -> None:
            log_queue.put(("errors", errors))

        outcome = run_flow(
            project_path, text, image,
            log=log_handler,
            skip_license_check=False,
            results_callback=_on_results,
        )
    except Exception as exc:  # noqa: BLE001
        log_queue.put(("error_line", f"[未預期的錯誤] {exc!r}"))
    finally:
        log_queue.put(("line", ""))
        log_queue.put(("done", outcome))


def run_demo_background(project_path: str, text: str | None, image: str | None, log_handler, log_queue) -> None:
    """離線示範：把 run_flow 的外部依賴（環境偵測 / jobs store / LLM intake / MCP）
    全換成 mock，真正跑一遍流程碼但不碰 ArcGIS、不呼叫 LLM、不消耗 API token。
    讓沒有 ArcGIS 或還沒設好金鑰的新手，也能看到「輸入→分析→規劃→執行」每一步。"""
    from unittest import mock
    from arcgis_automation import composition_root, jobs_store

    outcome = FlowOutcome.FAILED
    try:
        env = mock.Mock()
        env.adapter_used = "demo_offline"  # 非 legacy → run_flow 跳過 GP bridge 健康檢查
        env.python_exe = "python"
        intake = mock.Mock()
        intake.analyze_requirement.return_value = {"layers_needed": ["demo_layer"], "scale": "1:10000"}
        intake.start_new_job.return_value = "demo-job"
        intake.plan_operations.return_value = [{"action": "add_layer", "layer": "demo_layer"}]
        mcp = mock.Mock()
        mcp.read_state.return_value = {"layers": [], "supported_actions": ["add_layer"]}
        mcp.propose_change.return_value = {"change_token": "demo", "preview_path": None, "diff_summary": "demo"}
        mcp.confirm_commit.return_value = {"success": True, "revision_id": 1}

        def _on_results(result_outcome: FlowOutcome, errors: list[dict]) -> None:
            log_queue.put(("errors", errors))

        log_handler("（離線示範模式：以下步驟全部使用測試資料，不會操作真實地圖、不消耗 API）")
        with mock.patch.object(composition_root.engine_router, "detect_environment", return_value=env), \
                mock.patch.object(jobs_store, "open_or_restore", return_value=mock.Mock()), \
                mock.patch.object(composition_root, "build_requirement_intake", return_value=intake), \
                mock.patch.object(composition_root, "build_mcp_tools", return_value=mcp):
            outcome = run_flow(project_path, text, image, log=log_handler,
                               skip_license_check=True, results_callback=_on_results)
    except Exception as exc:  # noqa: BLE001
        log_queue.put(("error_line", f"[未預期的錯誤] {exc!r}"))
    finally:
        log_queue.put(("line", ""))
        log_queue.put(("done", outcome))


def poll_log_queue(root_gui) -> None:
    q = root_gui._log_queue
    total = root_gui._total_steps
    try:
        while True:
            event_type, value = q.get_nowait()
            if event_type == "step_change":
                _set_step(root_gui, value, STEP_LABELS[value])
                root_gui.exec_enter(value)
            elif event_type == "step_line":
                _append_log(root_gui, value, "step")
            elif event_type == "error_line":
                _append_log(root_gui, value, "error")
            elif event_type == "line" and value:
                _append_log(root_gui, value)
            elif event_type == "errors":
                # 結構化錯誤清單；GUI 存下來，等 done 事件觸發時一併顯示在對話框。
                root_gui._pending_errors = value  # type: ignore[attr-defined]
            elif event_type == "done":
                _set_running(root_gui, False)
                _set_step(root_gui, total, STEP_LABELS[total])
                ok = str(getattr(value, "value", value)) == "success"
                root_gui.exec_finish(ok)
                root_gui.exec_log(
                    "流程完成。" if ok else "流程結束，但有步驟未成功——請看上方節點表。",
                    "ok" if ok else "fail")
                _show_result(root_gui, value)
    except queue.Empty:
        pass
    root_gui._root.after(100, lambda: poll_log_queue(root_gui))


def reset_progress(root_gui) -> None:
    """把進度條與步驟標籤歸零。清除／重新開跑時用，否則會殘留上一輪的進度。

    2026-09-20 code review 抓到：_pending_errors 只在上一輪 PARTIAL 時被寫入，
    從沒被清除過——連續跑兩次，第一次 PARTIAL 第二次 SUCCESS，第二次的成功
    對話框會錯誤地附上第一次殘留的錯誤摘要。這裡一併歸零。
    """
    root_gui._step_label.configure(text="")
    root_gui._progress_bar.coords(root_gui._progress_fill, 2, 2, 2, 14)
    root_gui._step_counter.configure(text="")
    root_gui._pending_errors = None


def _set_progress(root_gui, done: int, total: int) -> None:
    """更新狀態列進度條與「done / total」計數（自然語言與工作流共用）。"""
    bar = root_gui._progress_bar
    width = bar.winfo_width()
    if width <= 1:  # 尚未 map 到畫面時 winfo_width() 回傳 1
        width = bar.winfo_reqwidth()
    ratio = max(0.0, min(1.0, done / max(1, total)))
    bar.coords(root_gui._progress_fill, 2, 2, 2 + (width - 4) * ratio, 14)
    root_gui._step_counter.configure(text="%d / %d" % (done, total))


def _set_step(root_gui, index: int, label: str) -> None:
    root_gui._step_label.configure(text=label.replace("⚐ ", "").replace("…", ""))
    _set_progress(root_gui, index, root_gui._total_steps)


def _append_log(root_gui, line: str, tag: str = "normal") -> None:
    """寫一行：原始日誌分頁保留完整文字，訊息分頁只留語意化的重點。"""
    root_gui.exec_raw(line, "" if tag == "normal" else tag)
    if tag == "error":
        root_gui.exec_log(line, "fail")
        # 自然語言流程沒有逐步成功回報，錯誤行是唯一線索——把當前步驟轉紅，
        # 否則下一個 step_change 會把它自動收成「完成」，失敗被畫成成功。
        root_gui.exec_fail_current(line[:120])
    elif tag == "step":
        root_gui.exec_log(line, "step")
    else:
        root_gui.exec_log(line, "muted")


def _set_running(root_gui, running: bool) -> None:
    root_gui._running = running
    if root_gui._btn_run:
        state = "disabled" if running else "normal"
        root_gui._btn_run.configure(state=state, text="執行中…請稍候" if running else "▶  開始執行")
        root_gui._btn_demo.configure(state=state)
        root_gui._btn_clear.configure(state=state)
    root_gui._status_var.set("執行中…請不要關閉視窗" if running else "就緒 — 可以執行下一個任務")
    # 執行結束時清掉「測試模式」橫幅，避免離線示範跑完後殘留到下一次真實執行造成誤導。
    if not running and getattr(root_gui, "_mode_banner_var", None) is not None:
        root_gui._mode_banner_var.set("")


def _show_result(root_gui, outcome) -> None:
    """跳出結果對話框。outcome 是 FlowOutcome，其值剛好等於 RESULT_MESSAGES 的 key。
    PARTIAL 時附加結構化錯誤摘要，讓使用者不必翻滾 log 文字就能直覺看出哪幾步失敗。
    """
    from tkinter import messagebox

    # 離線示範成功：給專屬訊息，不要沿用「請開啟你的地圖檔案查看結果」——示範
    # 用的是測試資料的假路徑，根本沒有檔案可開（2026-09-28 走查發現的誤導）。
    if getattr(root_gui, "_is_demo_run", False) and str(getattr(outcome, "value", outcome)) == "success":
        root_gui._pending_errors = None
        messagebox.showinfo(
            "離線示範完成！",
            "這是用測試資料跑的流程演示，沒有真實檔案產出（不需 ArcGIS、不消耗 API）。\n"
            "要實際操作你的地圖，請切到「自然語言」分頁，填入專案與需求後再執行。")
        return
    msg = RESULT_MESSAGES.get(str(getattr(outcome, "value", outcome)),
                              RESULT_MESSAGES["failed"])
    body = msg["body"]
    # 讀取 poll_log_queue 暫存的結構化錯誤清單；None 表示沒有（SUCCESS 或 FAILED）
    errors = getattr(root_gui, "_pending_errors", None)
    if errors:
        body = body + "\n\n" + _error_summary(errors)
    root_gui._pending_errors = None  # 顯示過就清掉，不留到下一輪誤判
    messagebox.showinfo(msg["title"], body)
