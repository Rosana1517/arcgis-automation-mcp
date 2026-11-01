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
    """勾選當下就要說明「專案怎麼來、變更會不會留下」——不能等改完才發現。"""
    source = (ROOT / "gui_widgets.py").read_text(encoding="utf-8")
    assert "不指定專案＝空白專案；變更不會存回" in source
    assert "執行後存回專案" in source


def test_visible_mode_check_has_opt_in_save():
    """存回是**明確勾選**才做的事：寫回會用當前 QGIS 版本重寫整份專案。"""
    source = (ROOT / "gui_widgets.py").read_text(encoding="utf-8")
    assert "save_var = tk.BooleanVar(value=False)" in source
    assert "原檔會先備份" in source


def test_visible_run_logs_blank_project_caveat(monkeypatch):
    """執行開始時再講一次：沒指定 .qgs 就是空白專案、變更不保存。

    可見模式關窗前要 setDirty(False) 才不會被 modal 擋，代價是視窗內的編輯
    不會保存。這句提示若消失，使用者會改了半天樣式後全部丟失——屬於
    「靜默資料遺失」，必須有測試釘住。
    """
    logs = _run_logs(monkeypatch, "")
    joined = "\n".join(logs)
    assert "空白專案" in joined
    assert "不會被保存" in joined


def test_visible_run_names_the_project_it_will_load(monkeypatch):
    """指定了 .qgs 就要講出是哪一個檔，並說明變更不會存回原檔。"""
    logs = _run_logs(monkeypatch, "P:/maps/我的專案.qgs")
    joined = "\n".join(logs)
    assert "P:/maps/我的專案.qgs" in joined
    assert "不會存回原檔" in joined


def test_visible_run_promises_backup_when_save_is_on(monkeypatch):
    """勾了「存回專案」就要在開窗前講清楚「會存、而且先備份」。"""
    logs = _run_logs(monkeypatch, "P:/maps/我的專案.qgs", save=True)
    joined = "\n".join(logs)
    assert "存回這個檔" in joined and "先備份" in joined


def test_visible_run_warns_before_arcgis_project_is_rejected(monkeypatch):
    """同一欄留著 .mxd 是最常見的誤用；要在開窗之前就講，不要等 20 秒後才報錯。"""
    logs = _run_logs(monkeypatch, "P:/maps/地圖.mxd")
    joined = "\n".join(logs)
    assert "不是 QGIS 專案" in joined
    assert "空白專案" not in joined  # 不能一邊說會載入、一邊說空白


def _run_logs(monkeypatch, project_path, save=False):
    """跑一次 `_run_workflow_bg` 的前置段，收集它寫出的日誌行。"""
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
        project_path, real=True, visible=True, save_project=save)
    return logs
