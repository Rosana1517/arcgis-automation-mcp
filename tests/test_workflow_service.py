# -*- coding: utf-8 -*-
"""方案 B 服務層測試：`arcgis_automation.workflow.service` 的編排接線。

FINDING-001（GUI 兼任 Orchestrator）的整治採方案 B（2026-10-30 主理人
拍板）：「組環境→開 store→組 adapter→跑 DAG」的編排職責收進服務層，
GUI 只呼叫 `run_workflow()`。本檔釘住三件事：

1. **真跑路徑的接線**——偵測環境→開 store→組 mcp→建 job，`execute_workflow`
   收到 `for_job(job_id)` 的 mcp、audit callback 要回寫到同一個 job；
2. **示範路徑的隔離**——不碰 jobs_store、不偵測環境，依賴全 mock；
3. **WorkflowStore 門面與 `demo_project_extension()` 的委派語意**。

GUI 側的隔離（不得 import executor／store／jobs_store）由
`tests/test_gui_redlines.py` 的掃描器把關，不在這裡重複。
"""
from __future__ import annotations

from types import SimpleNamespace
from unittest import mock


from arcgis_automation.workflow import service
from arcgis_automation.workflow.models import Workflow


def _wf() -> Workflow:
    return Workflow(id="wf-1", name="測試工作流")


# ── 真跑路徑：編排接線 ───────────────────────────────────────────────────────

def test_real_path_wires_job_store_and_audit(monkeypatch):
    """真跑：create_job(project, adapter, {}) → mcp.for_job(job_id) →
    execute_workflow 收到綁定 job 的 mcp；audit 事件回寫同一個 job。"""
    env = SimpleNamespace(adapter_used="legacy_arcmap")
    store = mock.Mock()
    store.create_job.return_value = "job-42"
    mcp = mock.Mock()
    mcp.for_job.return_value = "mcp-for-job-42"
    captured: dict = {}

    def fake_execute(workflow, mcp_tools, project_path, *, progress_callback=None,
                     audit_callback=None, **kwargs):
        captured.update(mcp=mcp_tools, audit=audit_callback,
                        path=project_path, progress=progress_callback)
        return "RESULT"

    monkeypatch.setattr(service.composition_root.engine_router, "detect_environment",
                        lambda: env)
    monkeypatch.setattr(service.jobs_store, "open_or_restore", lambda **kw: store)
    monkeypatch.setattr(service.composition_root, "build_mcp_tools", lambda **kw: mcp)
    monkeypatch.setattr(service, "execute_workflow", fake_execute)

    sentinel = object()
    result = service.run_workflow(_wf(), "P:/demo.mxd", real=True,
                                  progress_callback=sentinel)

    assert result == "RESULT"
    store.create_job.assert_called_once_with("P:/demo.mxd", "legacy_arcmap", {})
    mcp.for_job.assert_called_once_with("job-42")
    assert captured["mcp"] == "mcp-for-job-42"
    assert captured["path"] == "P:/demo.mxd"
    assert captured["progress"] is sentinel
    captured["audit"]({"step": 1})  # audit 事件要回寫到對應的 job
    store.record_agent_audit.assert_called_once_with("job-42", {"step": 1})


# ── 示範路徑：隔離（不碰 store、不偵測環境）────────────────────────────────

def test_demo_path_isolates_store_and_environment(monkeypatch):
    """示範：零 ArcGIS／零 LLM／零 store——碰到 jobs_store 或
    detect_environment 立刻炸，證明隔離是結構性的，不是剛好沒踩到。"""

    def _bomb(*args, **kwargs):
        raise AssertionError("示範路徑不得碰 jobs_store / detect_environment")

    monkeypatch.setattr(service.jobs_store, "open_or_restore", _bomb)
    monkeypatch.setattr(service.composition_root.engine_router,
                        "detect_environment", _bomb)
    captured: dict = {}

    def fake_execute(workflow, mcp_tools, project_path, *, progress_callback=None,
                     **kwargs):
        captured.update(mcp=mcp_tools, path=project_path)
        return "DEMO"

    monkeypatch.setattr(service, "execute_workflow", fake_execute)
    result = service.run_workflow(_wf(), "P:/demo.mxd", real=False)

    assert result == "DEMO"
    mcp = captured["mcp"]
    assert mcp._is_mock is True
    assert mcp.read_state.return_value == {"layers": [], "supported_actions": []}
    assert mcp.propose_change.return_value["change_token"] == "test-token"
    assert mcp.confirm_commit.return_value == {"success": True, "revision_id": 1}
    assert mcp.llm_client.chat_json.return_value == {"issues": [], "findings": []}


# ── WorkflowStore 門面 ──────────────────────────────────────────────────────

def test_store_facade_delegates(monkeypatch):
    """門面函式逐一委派到 WorkflowStore 對應方法，不改語意。"""
    calls: list = []

    class _FakeStore:
        def save(self, wf):
            calls.append(("save", wf))
            return wf

        def load(self, wf_id):
            calls.append(("load", wf_id))
            return None

        def delete(self, wf_id):
            calls.append(("delete", wf_id))
            return True

        def list_all(self):
            calls.append(("list_all",))
            return []

    monkeypatch.setattr(service, "WorkflowStore", _FakeStore)
    wf = _wf()
    assert service.save_user_workflow(wf) is wf
    assert service.load_user_workflow("x") is None
    assert service.delete_user_workflow("x") is True
    assert service.list_user_workflows() == []
    assert calls == [("save", wf), ("load", "x"), ("delete", "x"), ("list_all",)]


# ── demo_project_extension ──────────────────────────────────────────────────

def test_demo_project_extension_follows_engine(monkeypatch):
    """副檔名跟本機引擎一致：legacy→.mxd、Pro→.aprx。"""
    router = service.composition_root.engine_router
    monkeypatch.setattr(router, "detect_environment",
                        lambda: SimpleNamespace(adapter_used="arcpy_legacy_bridge"))
    assert service.demo_project_extension() == ".mxd"
    monkeypatch.setattr(router, "detect_environment",
                        lambda: SimpleNamespace(adapter_used="ArcGISPro"))
    assert service.demo_project_extension() == ".aprx"


def test_demo_project_extension_falls_back_to_mxd(monkeypatch):
    """偵測失敗（如授權層 NotInitialized）退回 .mxd，不擋示範按鈕。"""

    def _boom():
        raise RuntimeError("NotInitialized")

    monkeypatch.setattr(service.composition_root.engine_router,
                        "detect_environment", _boom)
    assert service.demo_project_extension() == ".mxd"


# ── 可見模式：握手期間的即時提示（14–21 秒沒有提示＝看起來像當掉）──────────


def test_notify_is_noop_without_callback_and_swallows_errors():
    """提示是「順便告訴使用者」：沒有回呼就跳過，回呼拋錯不得中斷啟動。"""
    service._notify(None, "x")  # 不拋

    def _boom(_message):
        raise RuntimeError("UI 掛了")

    service._notify(_boom, "x")  # 必須被吞掉，否則開窗會因為提示失敗而失敗


def test_tick_wait_emits_until_stop():
    """握手心跳：stop 設起來就停，不會無限噴訊息。"""
    messages = []

    class _Stop:
        def __init__(self):
            self.calls = 0

        def wait(self, _timeout):
            self.calls += 1
            return self.calls > 1  # 第一次 False（發一則），第二次 True（收工）

    service._tick_wait(messages.append, _Stop())
    assert len(messages) == 1
    assert "仍在啟動" in messages[0]


def test_visible_path_forwards_status_callback(monkeypatch):
    """run_workflow(visible=True) 必須把 status_callback 交給開窗那一步；
    漏了它，GUI 在握手期間就收不到任何提示。"""
    env = SimpleNamespace(adapter_used="qgis")
    store = mock.Mock()
    store.create_job.return_value = "job-7"
    mcp = mock.Mock()
    mcp.for_job.return_value = "mcp-7"
    seen: dict = {}

    def fake_open(on_status=None, project_path="", save_project=False):
        seen["status"] = on_status
        seen["project"] = project_path
        seen["save"] = save_project
        session = mock.Mock()
        session.close.return_value = {}
        return session

    monkeypatch.setattr(service.composition_root.engine_router,
                        "detect_environment", lambda: env)
    monkeypatch.setattr(service.jobs_store, "open_or_restore", lambda **kw: store)
    monkeypatch.setattr(service.composition_root, "build_mcp_tools", lambda **kw: mcp)
    monkeypatch.setattr(service, "execute_workflow", lambda *a, **k: "RESULT")
    monkeypatch.setattr(service, "_open_visible_session", fake_open)

    sentinel = object()
    service.run_workflow(_wf(), "P:/demo.qgs", real=True, visible=True,
                         status_callback=sentinel, save_project=True)
    assert seen["status"] is sentinel
    # 專案路徑與存回旗標都要原樣交給開窗那一步——否則「載入／存回專案」只是說法。
    assert seen["project"] == "P:/demo.qgs"
    assert seen["save"] is True


def test_visible_path_labels_blank_project_in_job(monkeypatch):
    """沒指定專案時，job 記錄要如實寫成空白專案，不能留一個空字串假裝有專案。"""
    env = SimpleNamespace(adapter_used="qgis")
    store = mock.Mock()
    store.create_job.return_value = "job-8"
    mcp = mock.Mock()
    mcp.for_job.return_value = "mcp-8"

    monkeypatch.setattr(service.composition_root.engine_router,
                        "detect_environment", lambda: env)
    monkeypatch.setattr(service.jobs_store, "open_or_restore", lambda **kw: store)
    monkeypatch.setattr(service.composition_root, "build_mcp_tools", lambda **kw: mcp)
    monkeypatch.setattr(service, "execute_workflow", lambda *a, **k: "RESULT")
    monkeypatch.setattr(service, "_open_visible_session",
                        lambda on_status=None, project_path="", save_project=False:
                        mock.Mock())

    service.run_workflow(_wf(), "", real=True, visible=True)
    assert store.create_job.call_args[0][0] == "<可見模式：QGIS 空白專案>"


def test_close_visible_session_reports_discarded_changes():
    """關窗時若有未保存變更，必須回報——沒勾「存回專案」就不能連講都不講。"""
    messages = []
    session = mock.Mock()
    session.close.return_value = {"project": {"dirty": True, "file": "P:/a.qgs"}}

    service._close_visible_session(session, messages.append)
    assert len(messages) == 1
    assert "P:/a.qgs" in messages[0] and "沒有存回" in messages[0]


def test_close_visible_session_reports_saved_with_backup():
    """存回去了也要回報——使用者需要知道備份在哪裡。"""
    messages = []
    session = mock.Mock()
    session.close.return_value = {"project": {
        "dirty": True, "file": "P:/a.qgs", "saved": True,
        "backup": "P:/a.backup-1.qgs",
        "file_version": "3.44.15-Solothurn", "app_version": "3.44.15-Solothurn"}}

    service._close_visible_session(session, messages.append)
    assert "已把變更存回" in messages[0]
    assert "a.backup-1.qgs" in messages[0]


def test_close_visible_session_survives_close_failure():
    """關不掉視窗不該讓執行結果消失，也不該把例外往上丟——但**不能靜默**。

    走這條路代表視窗可能還開著、變更可能沒存回，使用者必須看到；靜默 swallow
    等於讓一次資料遺失長得跟「什麼都沒發生」一模一樣。
    """
    session = mock.Mock()
    session.close.side_effect = RuntimeError("taskkill 失敗")
    messages = []
    service._close_visible_session(session, messages.append)
    assert any("關不掉" in message for message in messages), messages
