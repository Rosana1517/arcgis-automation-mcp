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


def test_handbook_forwards_save_flag_to_background_run(monkeypatch):
    """分頁要把「存回」旗標讀出來交給背景執行。

    `gui_workflow_tabs` 在補這條之前**沒有任何測試載入過**——所以
    `visible_mode_check` 從 2-tuple 改成 3-tuple 時，舊解包只會在 GUI 啟動
    那一刻炸（EXE 煙霧只驗 CLI，抓不到）。這裡用假 self 直接跑分頁函式，
    不需要 Tk。

    契約：旗標照實傳（`save_project` 反映勾選，不管可見模式開沒開）；
    要不要真的寫檔由服務層決定——`service._open_visible_session` 只走可見
    路徑，且再收窄成 `bool(save_project and project)`（空白專案沒有檔可存）。
    """
    import gui_workflow_tabs as tabs

    seen = {}

    class _Var:
        def __init__(self, value):
            self._value = value

        def get(self):
            return self._value

    class _Self:
        _selected_workflow_id = "wf-1"
        _wf_project_path_var = _Var("P:/maps/我的專案.qgs")
        _wf_mode_var = _Var("real")
        _wf_visible_var = _Var(True)
        _wf_save_var = _Var(True)

        class _Button:
            def configure(self, **_kwargs):
                pass

        _btn_wf_run = _Button()

        def _run_workflow_bg(self, _wf, _path, **kwargs):
            seen.update(kwargs)

    monkeypatch.setattr(tabs, "get_workflow", lambda _self, _wf_id: object())
    tabs.run_selected_workflow(_Self())
    assert seen["visible"] is True
    assert seen["save_project"] is True


def test_handbook_rejects_arcgis_project_in_background_mode(monkeypatch):
    """背景模式餵 .qgs 要當場擋下，不能一路傳到執行層才報錯。

    可見模式與背景模式共用同一個「專案檔」欄位，最常見的誤用就是切回背景
    模式時欄位還留著 .qgs。這條同時證明被擋下時**不會**啟動執行。
    """
    import gui_workflow_tabs as tabs

    calls = []

    class _Var:
        def __init__(self, value):
            self._value = value

        def get(self):
            return self._value

    class _Self:
        _selected_workflow_id = "wf-1"
        _wf_project_path_var = _Var("P:/maps/我的專案.qgs")
        _wf_mode_var = _Var("real")
        _wf_visible_var = _Var(False)
        _wf_save_var = _Var(True)

        class _Button:
            def configure(self, **_kwargs):
                pass

        _btn_wf_run = _Button()

        def _run_workflow_bg(self, *_args, **_kwargs):
            calls.append(_args)

    monkeypatch.setattr(tabs.messagebox, "showwarning",
                        lambda title, message="", **_kw: None)
    tabs.run_selected_workflow(_Self())
    assert calls == []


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
