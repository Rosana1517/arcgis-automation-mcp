# -*- coding: utf-8 -*-
"""可見模式單元測試：不需安裝 QGIS，用替身驗證協定與路由。

三層各有鎖點：
- `visible_qgis._decode_console`：cp950 位元組不可被靜默替換（環境變數要拿去
  啟動 QGIS，猜錯就變成「找不到程式」的假象）。
- `QgisVisibleSession.call`：seq 對齊、取消、失敗、逾時四條路徑。
- `QgisAdapter(visible=...)`：可見模式必須走 session，**絕不**退回 CLI。
"""
from __future__ import annotations

import codecs
import json
import locale
import os
from unittest import mock

import pytest

from arcgis_automation.adapters.qgis_adapter import QgisAdapter
from arcgis_automation.visible_qgis import (
    QgisVisibleSession,
    VisibleQgisCancelled,
    VisibleQgisError,
    find_gui_exe,
)
from arcgis_automation.visible_qgis_env import _decode_console


class _FakeProc:
    """只實作 call() 會碰到的那幾個成員。"""

    def __init__(self, returncode=None):
        self.pid = 4242
        self.returncode = returncode

    def poll(self):
        return self.returncode


def _session(tmp_path, result=None, seq=1):
    """組出一個「driver 已回覆 seq」的 session，不啟動任何進程。"""
    session = QgisVisibleSession(qgis_root=r"C:\QGIS")
    session.session_dir = str(tmp_path)
    session._proc = _FakeProc()
    session._seq = seq - 1
    if result is not None:
        (tmp_path / "result.json").write_text(
            json.dumps({"seq": seq, "result": result}), encoding="utf-8")
    return session


# ── find_gui_exe ────────────────────────────────────────────────────────────


def test_find_gui_exe_prefers_ltr_binary():
    """LTR 的實際檔名是 qgis-ltr-bin.exe，漏了它會誤報「找不到」。"""
    existing = {os.path.join(r"C:\QGIS", "bin", "qgis-ltr-bin.exe")}
    assert find_gui_exe(r"C:\QGIS", isfile=lambda p: p in existing) == \
        os.path.join(r"C:\QGIS", "bin", "qgis-ltr-bin.exe")


def test_find_gui_exe_raises_when_no_executable():
    with pytest.raises(VisibleQgisError) as excinfo:
        find_gui_exe(r"C:\QGIS", isfile=lambda _p: False)
    assert "找不到 QGIS 桌面主程式" in str(excinfo.value)


# ── _decode_console ─────────────────────────────────────────────────────────


def _ansi_codepage_is_cp950() -> bool:
    """系統 ANSI 碼頁是否為 cp950（即 `mbcs` 會等於 cp950）。"""
    try:
        return codecs.lookup(locale.getpreferredencoding(False)).name == codecs.lookup("cp950").name
    except (LookupError, TypeError):
        return False


def test_decode_console_keeps_cp950_chinese():
    """2026-10-31 實測的失敗形態：UTF-8 嚴格解碼炸在 0xa6，錯誤訊息全消失。

    環境前置：`_decode_console` 依序試 utf-8 → mbcs → cp950。繁中 Windows 的
    mbcs==cp950，這串能還原；但在系統 ANSI 碼頁非 cp950 的機器（例如 CI 的美式
    Windows，mbcs==cp1252），cp1252 對任意位元組都「解得出來」→ 得到合法但錯的
    mojibake，永遠到不了 cp950 階段。因此這是「系統碼頁＝cp950」的環境相依驗收：
    前置不成立就 skip（比照 KF-009 的環境可用性 skip），開發機（繁中 Windows）照常斷言。
    """
    if not _ansi_codepage_is_cp950():
        pytest.skip("系統 ANSI 碼頁非 cp950（此機器 mbcs≠cp950），_decode_console 的 mbcs 階段會先攔截")
    raw = "自動化操控".encode("cp950")
    with pytest.raises(UnicodeDecodeError):
        raw.decode("utf-8")  # 先確認這串真的不是合法 UTF-8
    assert _decode_console(raw) == "自動化操控"


def test_decode_console_passes_str_and_empty_through():
    """注入的 runner 可能直接回 str；None 要變成空字串而不是 "None"。"""
    assert _decode_console("already text") == "already text"
    assert _decode_console(None) == ""
    assert _decode_console(b"") == ""


# ── QgisVisibleSession.call ────────────────────────────────────────────────


def test_call_returns_result_when_seq_matches(tmp_path):
    session = _session(tmp_path, {"ok": True, "project_layers": ["a"]})
    out = session.call("ping", timeout=5.0)
    assert out["project_layers"] == ["a"]
    # 指令確實落到 cmd.json，且 seq 由 host 遞增
    sent = json.loads((tmp_path / "cmd.json").read_text(encoding="utf-8"))
    assert sent["seq"] == 1 and sent["action"] == "ping"


def test_call_raises_cancelled_for_cancelled_result(tmp_path):
    """取消不是失敗——分開成不同例外，呼叫端才能決定要不要記成錯誤。"""
    session = _session(tmp_path, {"ok": False, "cancelled": True})
    with pytest.raises(VisibleQgisCancelled):
        session.call("run_algorithm", timeout=5.0)


def test_call_raises_error_with_driver_message(tmp_path):
    session = _session(tmp_path, {"ok": False, "error": "找不到演算法：x"})
    with pytest.raises(VisibleQgisError) as excinfo:
        session.call("run_algorithm", timeout=5.0)
    assert "找不到演算法：x" in str(excinfo.value)


def test_call_times_out_when_driver_never_answers(tmp_path):
    session = _session(tmp_path, None)
    with pytest.raises(VisibleQgisError) as excinfo:
        session.call("ping", timeout=0.4)
    assert "逾時" in str(excinfo.value)


def test_call_reports_process_death(tmp_path):
    """QGIS 中途崩掉時要講「進程結束」，不能讓呼叫端等到逾時。"""
    session = _session(tmp_path, None)
    session._proc = _FakeProc(returncode=3221225477)
    with pytest.raises(VisibleQgisError) as excinfo:
        session.call("ping", timeout=5.0)
    assert "3221225477" in str(excinfo.value)


# ── 專案載入的握手判定 ─────────────────────────────────────────────────────


def test_blank_project_never_requires_loading():
    """沒指定專案時，`project_loaded` 根本不該被看——空白專案本來就沒有檔案。"""
    QgisVisibleSession(qgis_root=r"C:\QGIS")._require_project_loaded(
        {"project_loaded": False, "project_file": ""})


def test_requested_project_that_did_not_load_fails_loudly():
    """最危險的形態是「QGIS 開起來了但專案沒進來」：視窗看起來正常，
    所有圖層卻加在空白專案上，而使用者以為在看自己的地圖。"""
    session = QgisVisibleSession(qgis_root=r"C:\QGIS", project_path=r"P:\a.qgs")
    with pytest.raises(VisibleQgisError) as excinfo:
        session._require_project_loaded({"project_loaded": False})
    assert "載入不了專案" in str(excinfo.value)
    assert r"P:\a.qgs" in str(excinfo.value)


def test_requested_project_loaded_passes():
    session = QgisVisibleSession(qgis_root=r"C:\QGIS", project_path=r"P:\a.qgs")
    session._require_project_loaded({"project_loaded": True,
                                     "project_file": r"P:\a.qgs"})


def test_close_reports_nothing_closed_when_never_started():
    """close() 必須能分辨「沒開過」與「關了但沒收到存檔回報」。

    回 `{}` 會讓上層無從判斷——那正是「視窗被 taskkill、存檔結果不明」被
    靜默吞掉的原因（上層看到空字典，`shutdown_notice` 就回空字串）。
    """
    assert QgisVisibleSession(qgis_root=r"C:\QGIS").close() == {"closed_by": "not_started"}


# ── QgisAdapter 路由 ───────────────────────────────────────────────────────


class _RecordingSession:
    def __init__(self):
        self.calls = []

    def run_algorithm(self, algorithm, params, **_kwargs):
        self.calls.append((algorithm, params))
        return {"ok": True, "loaded_layers": []}


def _ws(tmp_path):
    return mock.patch.dict(os.environ, {"ARCGIS_WORKSPACE_ROOT": str(tmp_path)})


def test_visible_adapter_runs_through_session_not_cli(tmp_path):
    """可見模式的核心契約：同一個 QgisAdapter，換掉執行核心，參數一字不改。"""
    recorder = _RecordingSession()

    def _must_not_run_cli(argv):
        pytest.fail("可見模式不該呼叫 qgis_process CLI：%r" % (argv,))

    adapter = QgisAdapter(
        qgis_root=r"C:\QGIS",
        resolve_exe=lambda *a, **k: r"C:\QGIS\bin\qgis_process.bat",
        run_algo=_must_not_run_cli,
        visible=recorder,
    )
    spec = {
        "action": "buffer",
        "input_layer": str(tmp_path / "mrt.shp"),
        "output_path": str(tmp_path / "mrt_300m.shp"),
        "distance": "300 Meters",
    }
    with _ws(tmp_path):
        out = adapter.confirm_commit(str(tmp_path / "p.qgs"), spec)

    assert out["success"] is True
    assert len(recorder.calls) == 1
    algorithm, params = recorder.calls[0]
    assert algorithm == "native:buffer"
    assert params["DISTANCE"] == 300
    assert params["OUTPUT"] == str(tmp_path / "mrt_300m.shp")


def test_cli_adapter_still_uses_cli_when_visible_is_none(tmp_path):
    """反向鎖點：沒給 visible 就必須走原本的 CLI 路徑，不能靜默改道。"""
    calls = []
    adapter = QgisAdapter(
        qgis_root=r"C:\QGIS",
        resolve_exe=lambda *a, **k: r"C:\QGIS\bin\qgis_process.bat",
        run_algo=lambda argv: calls.append(argv) or {"success": True},
    )
    spec = {
        "action": "buffer",
        "input_layer": str(tmp_path / "a.shp"),
        "output_path": str(tmp_path / "a_buf.shp"),
        "distance": "10 Meters",
    }
    with _ws(tmp_path):
        adapter.confirm_commit(str(tmp_path / "p.qgs"), spec)
    assert len(calls) == 1 and "native:buffer" in calls[0]


# ── visible_engine_status ──────────────────────────────────────────────────


def test_visible_status_unavailable_without_qgis(monkeypatch):
    from arcgis_automation.workflow import service

    monkeypatch.setattr("arcgis_automation.engine_selection.detect_qgis",
                        lambda *a, **k: None)
    status = service.visible_engine_status()
    assert status["available"] is False
    assert "QGIS" in status["reason"]


def test_visible_status_unavailable_without_osgeo_env(tmp_path, monkeypatch):
    """有 exe 但沒有 o4w_env.bat ＝ Python 支援不載入，--code 會靜默失效。"""
    from arcgis_automation.workflow import service

    (tmp_path / "bin").mkdir()
    (tmp_path / "bin" / "qgis-ltr-bin.exe").write_text("stub")
    monkeypatch.setattr("arcgis_automation.engine_selection.detect_qgis",
                        lambda *a, **k: str(tmp_path))
    status = service.visible_engine_status()
    assert status["available"] is False
    assert "o4w_env.bat" in status["reason"]


def test_visible_status_available_when_binary_and_env_present(tmp_path, monkeypatch):
    from arcgis_automation.workflow import service

    (tmp_path / "bin").mkdir()
    (tmp_path / "bin" / "qgis-ltr-bin.exe").write_text("stub")
    (tmp_path / "bin" / "o4w_env.bat").write_text("@echo off")
    monkeypatch.setattr("arcgis_automation.engine_selection.detect_qgis",
                        lambda *a, **k: str(tmp_path))
    status = service.visible_engine_status()
    assert status["available"] is True
    assert status["qgis_root"] == str(tmp_path)
    assert status["reason"] == ""
