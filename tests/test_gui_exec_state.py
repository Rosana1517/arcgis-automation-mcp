# -*- coding: utf-8 -*-
"""執行監控狀態機（`gui_exec_state`）的契約測試——純邏輯，不需要 Tk。

這一輪重設計最關鍵的風險都在這段狀態機裡，而它被刻意寫成不碰任何 widget，
所以能在沒有顯示環境的機器上驗：

- **失敗不得被下一個步驟蓋成完成**。自然語言流程只有「進入第 N 步」事件、
  沒有逐步成功回報，漏了 `fail_current` 就會把失敗畫成成功。
- **流程結束不得留下「待執行」的列**。batch_loop 的下游子節點只回報一次
  彙總結果，個別子節點永遠沒有事件；留著「待執行」會讓標題寫「全部成功」
  而表格顯示沒跑完。

元件層的契約（`card()`、分頁切換、節點計畫）在
`test_gui_redesign_contracts.py`。
"""
from __future__ import annotations

from gui_exec_state import (
    begin_plan, enter, fail_current, finish, mark,
)


class _Var:
    """假 StringVar：狀態機只用到 set／get。"""

    def __init__(self, value: str = "") -> None:
        self._value = value

    def set(self, value: str) -> None:
        self._value = value

    def get(self) -> str:
        return self._value


class _FakeTree:
    """假的 ttk.Treeview：只實作狀態機用到的幾個方法。"""

    def __init__(self) -> None:
        self.rows: dict[str, dict] = {}
        self.order: list[str] = []
        self._seq = 0

    def get_children(self) -> list[str]:
        return list(self.order)

    def delete(self, iid: str) -> None:
        self.rows.pop(iid, None)
        if iid in self.order:
            self.order.remove(iid)

    def insert(self, _parent: str, _index: str, values=(), tags=()) -> str:
        self._seq += 1
        iid = "I%03d" % self._seq
        self.rows[iid] = {"values": tuple(values), "tags": tuple(tags)}
        self.order.append(iid)
        return iid

    def item(self, iid: str, option: str | None = None, **kwargs):
        if kwargs:
            self.rows[iid].update(kwargs)
            return None
        if option == "values":
            return self.rows[iid]["values"]
        if option == "tags":
            return self.rows[iid]["tags"]
        return None

    def see(self, _iid: str) -> None:
        return None

    def tag_configure(self, *_args, **_kwargs) -> None:
        return None

    def state_of(self, index: int) -> str:
        return self.item(self.order[index], "values")[3]

    def detail_of(self, index: int) -> str:
        return self.item(self.order[index], "values")[5]

    def elapsed_of(self, index: int) -> str:
        return self.item(self.order[index], "values")[4]


class _Host:
    """狀態機的宿主：只帶狀態機需要的屬性（真 GUI 類別是它的超集）。"""

    def __init__(self, size: int = 3) -> None:
        self._exec_tree = _FakeTree()
        self._exec_rows: list[str] = []
        self._exec_states: list[str] = []
        self._exec_started: list[float] = []
        self._exec_current = None
        self._exec_begin_at = 0.0
        self._exec_title_var = _Var()
        self._exec_stat_var = _Var()
        self._plan = [{"label": "步驟%d" % (i + 1), "type": ""} for i in range(size)]


def _host(size: int = 3) -> _Host:
    host = _Host(size)
    begin_plan(host, host._plan, "測試流程")
    return host


def test_begin_plan_marks_every_row_pending():
    host = _host(4)
    assert host._exec_states == ["pending"] * 4
    assert [host._exec_tree.state_of(i) for i in range(4)] == ["待執行"] * 4
    assert host._exec_stat_var.get() == "0 / 4"


def test_enter_turns_row_running_and_closes_previous():
    host = _host(3)
    enter(host, 0)
    assert host._exec_tree.state_of(0) == "執行中"
    assert host._exec_states[0] == "running"

    enter(host, 1)
    # 上一列自動收成「完成」，且量到耗時（不是空字串也不是預設的「—」）
    assert host._exec_tree.state_of(0) == "完成"
    assert host._exec_tree.elapsed_of(0) not in ("", "—")
    assert host._exec_tree.state_of(1) == "執行中"
    assert host._exec_stat_var.get() == "1 / 3"


def test_fail_is_not_overwritten_by_next_enter():
    """核心紅線：第 2 步失敗後，第 3 步的 enter 不得把它畫成「完成」。"""
    host = _host(3)
    enter(host, 0)
    enter(host, 1)
    mark(host, 1, "fail", "找不到圖層 roads")
    assert host._exec_tree.state_of(1) == "失敗"

    enter(host, 2)
    assert host._exec_tree.state_of(1) == "失敗", "失敗的列被下一個步驟覆蓋成完成了"
    assert host._exec_tree.detail_of(1) == "找不到圖層 roads"


def test_fail_current_marks_the_running_row_failed():
    """自然語言流程沒有逐步成功回報，只能靠錯誤行主動把當前步驟轉紅。"""
    host = _host(7)
    enter(host, 2)
    fail_current(host, "[失敗] 專案檔不存在")
    assert host._exec_tree.state_of(2) == "失敗"
    assert host._exec_current is None

    enter(host, 3)
    assert host._exec_tree.state_of(2) == "失敗"


def test_finish_leaves_no_row_pending():
    """流程結束時，沒收到事件的列必須轉「未回報」而不是留在「待執行」。"""
    host = _host(4)
    enter(host, 0)
    finish(host, False)
    states = [host._exec_states[i] for i in range(4)]
    assert "pending" not in states
    assert states[0] == "fail"
    assert states[1:] == ["abort", "abort", "abort"]
    assert host._exec_tree.state_of(3) == "未回報"
    assert "未回報" in host._exec_title_var.get()


def test_finish_title_reports_counts():
    host = _host(3)
    enter(host, 0)
    enter(host, 1)
    mark(host, 1, "skip", "節點已停用")
    finish(host, True)
    title = host._exec_title_var.get()
    assert "1 成功" in title and "1 略過" in title

    ok_host = _host(2)
    enter(ok_host, 0)
    enter(ok_host, 1)
    finish(ok_host, True)
    assert "全部成功" in ok_host._exec_title_var.get()


def test_preview_state_is_counted_as_done():
    host = _host(2)
    mark(host, 0, "preview", "待人工批准")
    assert host._exec_tree.state_of(0) == "待批准"
    assert host._exec_stat_var.get() == "1 / 2"


def test_out_of_range_index_is_ignored():
    """索引越界不得拋例外——worker 事件與計畫列數不同步時不能炸掉主執行緒。"""
    host = _host(2)
    enter(host, 9)
    mark(host, -1, "fail", "")
    finish(host, True)
    assert len(host._exec_states) == 2
