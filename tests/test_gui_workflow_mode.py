"""手冊工作流的模式隔離契約。"""
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_handbook_requires_explicit_mode_and_real_project():
    source = (ROOT / "gui_workflow_tabs.py").read_text(encoding="utf-8")
    assert 'self._wf_mode_var = tk.StringVar(value="real")' in source
    assert 'self._wf_mode_var.get() == "real"' in source
    assert "請切換執行模式為「離線示範」才能不使用 ArcGIS。" in source


def test_handbook_demo_is_explicitly_labeled():
    source = (ROOT / "gui_workflow_tabs.py").read_text(encoding="utf-8")
    assert '(("real", "真實 ArcGIS"), ("demo", "離線示範"))' in source


def test_visible_mode_check_explains_blank_project():
    """勾選當下就要說明「空白專案、變更不保存」——不能等使用者改完才發現。"""
    source = (ROOT / "gui_widgets.py").read_text(encoding="utf-8")
    assert "空白專案；此視窗內的變更不會被保存" in source


def test_visible_run_logs_blank_project_caveat(monkeypatch):
    """執行開始時再講一次：可見模式不會載入使用者選的專案檔。

    可見模式刻意跑空白專案（關窗前要 setDirty(False) 才不會被 modal 擋），
    代價是視窗內的編輯不會保存。這句提示若消失，使用者會改了半天樣式後
    全部丟失——屬於「靜默資料遺失」，必須有測試釘住。
    """
    import gui_workflow
    from arcgis_automation.workflow import service
    from arcgis_automation.workflow.models import Workflow

    logs = []

    class _Stub:
        def exec_begin_plan(self, *_args, **_kwargs):
            pass

        def exec_enter(self, *_args, **_kwargs):
            pass

        def exec_log(self, text, kind="muted"):
            logs.append(text)

        def _poll_wf_queue(self):
            pass

    monkeypatch.setattr(gui_workflow, "run_workflow_in_background",
                        lambda *_args, **_kwargs: None)
    monkeypatch.setattr(service, "ordered_node_plan", lambda _wf: [])

    gui_workflow._run_workflow_bg(
        _Stub(), Workflow(id="wf-1", name="測試"),
        "P:/demo.mxd", real=True, visible=True)

    joined = "\n".join(logs)
    assert "空白專案" in joined
    assert "不會被保存" in joined
