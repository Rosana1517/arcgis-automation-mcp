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
