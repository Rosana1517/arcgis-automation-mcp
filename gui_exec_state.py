# -*- coding: utf-8 -*-
"""執行監控的狀態機：把「節點計畫 → 逐列狀態轉移」這段邏輯與畫面拆開。

為什麼要拆：這一段是**唯一會算錯的地方**（耗時、前一列自動收尾、失敗被下一個
步驟覆蓋成完成），也是最該被單獨測試的地方。把它綁在建構 widget 的同一支檔案
裡，測試就得先開一個 Tk 視窗才能驗狀態轉移。

本模組只依賴呼叫端（GUI 主類別）身上的這些屬性，不自己建立任何元件：

    _exec_tree      ttk.Treeview，每一列＝一個節點
    _exec_rows      list[str]，Treeview iid，索引＝節點序號-1
    _exec_states    list[str]，與 _exec_rows 對齊的狀態
    _exec_started   list[float]，每列進入時間（time.monotonic）
    _exec_current   目前「執行中」的索引，None 表示沒有
    _exec_title_var / _exec_stat_var  標題與計數的文字變數

狀態值：pending／running／ok／fail／skip／preview／abort（見 `_STATE_TEXT`）。
`abort`＝「未回報」：流程結束時這一列從未收到任何事件（例如 batch_loop 的
下游子節點只回報彙總結果）。它跟 `skip`（節點停用或測試模式略過）不同——
skip 是「明確決定不跑」，abort 是「跑了但沒有回報」。
"""
from __future__ import annotations

import time

from gui_theme import ACCENT, MUTED, ST_FAIL, ST_OK, ST_PENDING, ST_RUNNING, ST_SKIP

# 狀態 -> (顯示文字, 顏色 tag)
_STATE_TEXT = {
    "pending": ("待執行", "pending"),
    "running": ("執行中", "running"),
    "ok": ("完成", "ok"),
    "fail": ("失敗", "fail"),
    "skip": ("略過", "skip"),
    "preview": ("待批准", "preview"),
    "abort": ("未回報", "abort"),
}
_TAG_COLOR = {
    "pending": ST_PENDING, "running": ST_RUNNING, "ok": ST_OK,
    "fail": ST_FAIL, "skip": ST_SKIP, "preview": ACCENT,
    "abort": MUTED,
}
_TERMINAL = ("ok", "fail", "skip", "preview", "abort")
_ABORT_DETAIL = "流程結束前未收到此節點結果"


def begin_plan(self, plan: list[dict], title: str = "") -> None:  # noqa: D401
    """開始新一輪：清空表格並填入計畫節點（全部標「待執行」）。"""
    tree = getattr(self, "_exec_tree", None)
    if tree is None:
        return
    for iid in tree.get_children():
        tree.delete(iid)
    self._exec_rows = []
    self._exec_states = []
    self._exec_started = []
    self._exec_current = None
    self._exec_begin_at = time.monotonic()
    self._exec_title_var.set(title or "執行中")
    for i, item in enumerate(plan):
        iid = tree.insert(
            "", "end",
            values=(i + 1, item.get("label", ""), item.get("type", ""),
                    _STATE_TEXT["pending"][0], "—", ""),
            tags=("pending",) + (("odd",) if i % 2 else ()))
        self._exec_rows.append(iid)
        self._exec_states.append("pending")
        self._exec_started.append(0.0)
    _refresh_stats(self)
    if plan:
        tree.see(self._exec_rows[0])


def enter(self, index: int) -> None:  # noqa: D401
    """第 index 列（0 起算）轉「執行中」；前一列若仍在執行則收成「完成」。"""
    if not getattr(self, "_exec_rows", None):
        return
    if index < 0 or index >= len(self._exec_rows):
        return
    now = time.monotonic()
    prev = self._exec_current
    if prev is not None and prev != index and prev < len(self._exec_states):
        if self._exec_states[prev] == "running":
            _close_row(self, prev, "ok", now)
    self._exec_current = index
    self._exec_states[index] = "running"
    self._exec_started[index] = now
    _paint(self, index)
    _refresh_stats(self)


def mark(self, index: int, state: str, detail: str = "") -> None:  # noqa: D401
    """明確指定某列狀態（fail／skip／preview／ok）。"""
    if not getattr(self, "_exec_rows", None):
        return
    if index < 0 or index >= len(self._exec_rows):
        return
    now = time.monotonic()
    if state in _TERMINAL:
        _close_row(self, index, state, now, detail)
    else:
        self._exec_states[index] = state
        _paint(self, index, detail)
    if self._exec_current == index and state != "running":
        self._exec_current = None
    _refresh_stats(self)


def fail_current(self, detail: str = "") -> None:  # noqa: D401
    """把目前「執行中」的列標成失敗。

    自然語言流程只有「進入第 N 步」事件、沒有逐步的成功回報，所以錯誤行
    （`[失敗] ...`）出現時必須主動把當前步驟轉紅——否則它會在下一個
    step_change 被自動收成「完成」，把失敗畫成成功。
    """
    idx = getattr(self, "_exec_current", None)
    if idx is None or not getattr(self, "_exec_rows", None):
        return
    if idx >= len(self._exec_rows):
        return
    _close_row(self, idx, "fail", time.monotonic(), detail)
    self._exec_current = None
    _refresh_stats(self)


def finish(self, all_ok: bool = True, detail: str = "") -> None:  # noqa: D401
    """收尾：殘留的「執行中」列轉成完成／失敗，並更新統計與標題。"""
    if not getattr(self, "_exec_rows", None):
        return
    now = time.monotonic()
    for i, state in enumerate(self._exec_states):
        if state == "running":
            _close_row(self, i, "ok" if all_ok else "fail", now, detail)
    self._exec_current = None
    # 執行已經結束，還停在「待執行」的列再也不會動——必須轉成「未回報」。
    # 這不是假想情況：batch_loop 節點的下游子節點只回報一次彙總結果，個別
    # 子節點永遠不會有事件（`batch_buffer_export` 預設集實測：4 列只有 2 列
    # 收到回呼）。留著「待執行」會讓標題寫「全部成功」而表格顯示沒跑完。
    for i, state in enumerate(self._exec_states):
        if state == "pending":
            self._exec_states[i] = "abort"
            _paint(self, i, _ABORT_DETAIL)
    total = len(self._exec_states)
    ok = sum(1 for s in self._exec_states if s in ("ok", "preview"))
    fail = sum(1 for s in self._exec_states if s == "fail")
    skip = sum(1 for s in self._exec_states if s == "skip")
    abort = sum(1 for s in self._exec_states if s == "abort")
    elapsed = time.monotonic() - self._exec_begin_at if self._exec_begin_at else 0
    if not (fail or skip or abort):
        head = "完成（%d / %d 全部成功）" % (ok, total)
    else:
        parts = ["%d 成功" % ok]
        if fail:
            parts.append("%d 失敗" % fail)
        if skip:
            parts.append("%d 略過" % skip)
        if abort:
            parts.append("%d 未回報" % abort)
        head = "完成（" + " / ".join(parts) + "）"
    self._exec_title_var.set(head + " · %.1fs" % elapsed)
    if self._exec_rows:
        self._exec_tree.see(self._exec_rows[-1])
    _refresh_stats(self)


# ── 內部 ────────────────────────────────────────────────────────────────────


def _close_row(self, index: int, state: str, now: float, detail: str = "") -> None:
    """把某列收成終態並計算耗時（若該列曾進入執行）。"""
    if not detail:
        detail = {"ok": "完成", "fail": "失敗", "skip": "略過",
                  "preview": "待人工批准"}.get(state, "")
    started = self._exec_started[index] if index < len(self._exec_started) else 0.0
    self._exec_states[index] = state
    elapsed = ""
    if started:
        elapsed = "%.1fs" % max(0.0, now - started)
        if now - started < 1.0:
            elapsed = "%dms" % int((now - started) * 1000)
    _paint(self, index, detail, elapsed)


def _paint(self, index: int, detail: str | None = None,
           elapsed: str | None = None) -> None:
    tree = self._exec_tree
    iid = self._exec_rows[index]
    cur = tree.item(iid, "values")
    state = self._exec_states[index]
    text, tag = _STATE_TEXT.get(state, ("?", "pending"))
    values = (cur[0], cur[1], cur[2], text,
              elapsed if elapsed is not None else (cur[4] if len(cur) > 4 else "—"),
              detail if detail is not None else (cur[5] if len(cur) > 5 else ""))
    tags = (tag,) + (("odd",) if index % 2 else ())
    tree.item(iid, values=values, tags=tags)
    if getattr(self, "_exec_current", None) == index:
        tree.see(iid)


def _refresh_stats(self) -> None:
    states = getattr(self, "_exec_states", [])
    var = getattr(self, "_exec_stat_var", None)
    if var is None:
        return
    if not states:
        var.set("")
        return
    done = sum(1 for s in states if s in _TERMINAL)
    var.set("%d / %d" % (done, len(states)))
