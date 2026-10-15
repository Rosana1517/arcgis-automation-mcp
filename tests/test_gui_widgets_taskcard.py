# -*- coding: utf-8 -*-
"""_TaskCard 的 canvas 寬度同步測試（gui_widgets.py 先前零元件測試覆蓋）。

2026-09-21 code review 抓到：canvas 的 width 只在第一次建立時用當下的
winfo_width() 寫死，之後每次卡片被 resize（例如視窗大小改變、grid 欄寬
重新分配）只呼叫 _redraw() 卻沒有同步更新 canvas 本身的 width——若第一次
<Configure> 觸發時抓到的是佈局尚未收斂的過渡寬度，這個錯誤值會被永久
烙印，導致卡片內容跟父容器實際寬度對不上、被裁在邊界內看不到。這是
使用者回報「頁面位移、功能無法使用」的其中一個真實成因。

用 headless（withdraw）Tk root 測試，不需要真的顯示視窗。
"""
from __future__ import annotations

import tkinter as tk

import pytest

from gui_widgets import _TaskCard

_TASK = {"id": "t1", "icon": "◆", "label": "測試任務", "desc": "描述文字"}


@pytest.fixture(scope="session")
def _tk_available():
    """Session 級 Tk 可用性探測（KF-009 根因 2）。

    舊寫法每個測試各自 try tk.Tk()→skip：負載高時 Tk 初始化偶發失敗，
    使 skipped 數在 3↔4 之間浮動、套件結果不可復現。改為每個 session
    只探測一次——不可用時全部 GUI 元件測試一致地 skip（-rs 可查原因），
    不會再出現「同一次執行中部分測試跳、部分不跳」的非確定性。

    殘留機制（KF-009 機制 4，2026-10-15 全套件實測發現）：探針成功後，
    負載下 `tk.Tk()` 仍可能瞬時失敗（TclError: tk.tcl couldn't read
    ttk/scale.tcl）——探針假設 session 內 Tk 可用性穩定，此假設在高負載
    Windows 下不成立。由 `_create_root()` 把這種瞬時失敗轉成 skip。
    """
    try:
        probe = tk.Tk()
    except tk.TclError:
        return False
    probe.destroy()
    return True


def _create_root():
    """建立 headless Tk root；瞬時 TclError 轉 skip（KF-009 機制 4）。

    這是測試設施對環境負載的穩健性處理，不是產品碼缺陷：檔案存在
    （20/20 重試皆成功），僅偶发讀取失敗。為保持一致的可觀測性，skip
    原因固定帶 KF-009 機制 4 標記，`-rs` 可查。
    """
    try:
        r = tk.Tk()
    except tk.TclError:
        pytest.skip("Tk 初始化瞬時失敗（KF-009 機制 4：負載下 ttk 腳本讀取失敗），略過 GUI 元件測試")
    r.withdraw()
    return r


@pytest.fixture
def root(_tk_available):
    if not _tk_available:
        pytest.skip("此環境沒有可用的 Tk 顯示，略過 GUI 元件測試")
    r = _create_root()
    yield r
    r.destroy()


def test_create_root_skips_on_transient_tclerror(monkeypatch):
    """KF-009 機制 4 迴歸：瞬時 TclError 必須轉 skip，不得成為 setup ERROR。

    2026-10-15 全套件第三次執行實測：探針通過後 `root` fixture 的
    `tk.Tk()` 拋 TclError（ttk/scale.tcl 讀不到）→ setup ERROR（0 failed
    但 1 error）。修復後此類環境抖動只能表現為帶原因的 skip。
    """
    import tkinter as tk

    def _raise(*_args, **_kwargs):
        raise tk.TclError("transient: couldn't read ttk/scale.tcl")

    monkeypatch.setattr(tk, "Tk", _raise)
    # 注意：pytest.raises 攔不到 outcome 例外（Skipped 會被 pytest 直接吃掉），
    # 必須手動 try/except（2026-10-15 實測：用 pytest.raises 寫法會讓本測試
    # 本身被記為 skipped）。
    try:
        _create_root()
    except pytest.skip.Exception:
        return
    raise AssertionError("transient TclError 必須轉為 skip（KF-009 機制 4）")


def test_canvas_width_updates_on_resize(root):
    """第一次建立時寬度可能不是最終值；resize 後 canvas width 必須跟著更新，
    不能停留在第一次的過渡值。"""
    parent = tk.Frame(root)
    card = _TaskCard(parent, _TASK, on_select=lambda _id: None)
    card.pack()

    # 模擬第一次 <Configure>：grid 佈局尚未收斂，抓到一個過渡性的寬度。
    card.winfo_width = lambda: 200  # type: ignore[method-assign]
    card.on_configure()
    first_canvas = card._canvas
    assert first_canvas is not None
    assert int(first_canvas["width"]) == 200

    # 模擬視窗變寬後的第二次 <Configure>：寬度應該同步更新，不能停在 200。
    card.winfo_width = lambda: 400  # type: ignore[method-assign]
    card.on_configure()

    assert card._canvas is first_canvas  # 沿用同一個 canvas，不重建
    assert int(card._canvas["width"]) == 400


def test_canvas_not_recreated_when_width_unchanged(root):
    """寬度沒變時不該重建 canvas（避免每次 resize 都重新配置造成閃爍）。"""
    parent = tk.Frame(root)
    card = _TaskCard(parent, _TASK, on_select=lambda _id: None)
    card.pack()

    card.winfo_width = lambda: 200  # type: ignore[method-assign]
    card.on_configure()
    canvas_first = card._canvas
    card.on_configure()
    assert card._canvas is canvas_first
