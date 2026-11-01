# -*- coding: utf-8 -*-
"""driver 動作層的單元測試——用 exec 模擬它被 driver 載入的方式。

這一層原本零測試，代價是實測才抓到兩個真 bug：
1. `QgsProject.lastSaveVersion()` 回的是 **`QgsProjectVersion` 物件**，不是
   字串。塞進 `result` → `json.dump` 拋 TypeError → 例外從 QTimer 回呼冒出去
   → tick 鏈斷掉、心跳停止，host 只看到「失聰」，真正的原因一個字都沒有。
2. `_project_state()` 原本把整個函式包在 try 裡，於是「讀不到版本」變成
   「回傳空白 dict」→ 握手判定「專案沒載入」→ 報錯指向完全相反的方向。

所以這裡鎖三件事：狀態必須可 JSON 序列化、核心欄位不能被選配欄位的例外吞掉、
**備份失敗就不准寫檔**。
"""
from __future__ import annotations

import json
import os
import sys
import time
import traceback
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ACTIONS = ROOT / "src" / "arcgis_automation" / "visible_qgis_driver_actions.py"


class _FakeProject:
    """只實作動作層會碰到的那幾個成員。"""

    def __init__(self, path="P:/a.qgs", dirty=True, version=None, write_ok=True):
        self._path = path
        self._dirty = dirty
        self._version = version
        self._write_ok = write_ok
        self.write_calls = 0

    def fileName(self):
        return self._path

    def isDirty(self):
        return self._dirty

    def write(self):
        self.write_calls += 1
        return self._write_ok

    def lastSaveVersion(self):
        if isinstance(self._version, Exception):
            raise self._version
        return self._version

    def mapLayers(self):
        return {}


class _Version:
    """模仿 QgsProjectVersion：`str()` 只給物件位址，要 `.text()` 才有內容。"""

    def text(self):
        return "3.44.15-Solothurn"


def _load_actions(monkeypatch, project):
    """照 driver 的方式載入動作層：exec 進一份共用 globals。"""
    source = ACTIONS.read_text(encoding="utf-8")
    core = types.ModuleType("qgis.core")

    class _QgsProject:
        @staticmethod
        def instance():
            return project

    core.QgsProject = _QgsProject
    core.Qgis = types.SimpleNamespace(QGIS_VERSION="3.44.15-Solothurn")
    qgis = types.ModuleType("qgis")
    qgis.core = core
    monkeypatch.setitem(sys.modules, "qgis", qgis)
    monkeypatch.setitem(sys.modules, "qgis.core", core)

    namespace = {"os": os, "time": time, "traceback": traceback,
                 "_write": lambda *_a, **_k: None, "_ASYNC": object(),
                 "_state": {"seq": 1, "busy": None, "progress": -1.0}}
    exec(compile(source, str(ACTIONS), "exec"), namespace)  # noqa: S102
    return namespace


# ── _project_state ─────────────────────────────────────────────────────────


def test_project_state_is_json_serializable(monkeypatch):
    """回傳值會被 json.dump 寫成 result.json——序列化不了就等於打死司機。"""
    actions = _load_actions(monkeypatch, _FakeProject(version=_Version()))
    state = actions["_project_state"]()
    assert json.loads(json.dumps(state))["file"] == "P:/a.qgs"


def test_project_state_reads_version_text_not_object_repr(monkeypatch):
    actions = _load_actions(monkeypatch, _FakeProject(version=_Version()))
    assert actions["_project_state"]()["file_version"] == "3.44.15-Solothurn"


def test_project_state_keeps_core_fields_when_version_api_breaks(monkeypatch):
    """版本是選配：它壞掉不能把「專案路徑」一起吞成空字串。

    吞掉的後果是握手判定「專案沒載入」，錯誤訊息指向完全相反的方向。
    """
    broken = _FakeProject(version=AttributeError("no lastSaveVersion"))
    state = _load_actions(monkeypatch, broken)["_project_state"]()
    assert state["file"] == "P:/a.qgs"
    assert state["dirty"] is True
    assert "lastSaveVersion" in state["file_version_error"]


def test_version_text_falls_back_when_no_text_method(monkeypatch):
    actions = _load_actions(monkeypatch, _FakeProject())
    assert actions["_version_text"]("3.44.15") == "3.44.15"
    assert actions["_version_text"](None) == ""


# ── _save_project_if_requested ─────────────────────────────────────────────


def test_clean_project_is_not_written(monkeypatch):
    project = _FakeProject(dirty=False)
    out = _load_actions(monkeypatch, project)["_save_project_if_requested"]()
    assert out == {"saved": False, "save_reason": "clean"}
    assert project.write_calls == 0


def test_blank_project_is_not_written(monkeypatch):
    """空白專案沒有檔案可存，不能憑空生一個。"""
    project = _FakeProject(path="")
    out = _load_actions(monkeypatch, project)["_save_project_if_requested"]()
    assert out == {"saved": False, "save_reason": "no_file"}
    assert project.write_calls == 0


def test_backup_failure_blocks_the_write(monkeypatch, tmp_path):
    """備份失敗就不寫——沒有退路的寫入等於不可逆，寧可這次不存。"""
    missing = tmp_path / "not-there.qgs"
    project = _FakeProject(path=str(missing))
    out = _load_actions(monkeypatch, project)["_save_project_if_requested"]()
    assert out["saved"] is False
    assert out["save_reason"] == "backup_failed"
    assert project.write_calls == 0


def test_successful_save_leaves_a_backup_next_to_the_project(monkeypatch, tmp_path):
    original = tmp_path / "地圖.qgs"
    original.write_text("<qgis/>", encoding="utf-8")
    project = _FakeProject(path=str(original), version=_Version())

    out = _load_actions(monkeypatch, project)["_save_project_if_requested"]()

    assert out["saved"] is True
    assert project.write_calls == 1
    backup = Path(out["backup"])
    assert backup.parent == tmp_path, "備份必須同目錄，否則相對資料來源會斷"
    assert backup.read_text(encoding="utf-8") == "<qgis/>"
    assert out["file_version"] == "3.44.15-Solothurn"
    assert out["app_version"] == "3.44.15-Solothurn"


def test_write_failure_keeps_the_backup_path(monkeypatch, tmp_path):
    """寫失敗時備份仍要回報——那是使用者手上唯一的東西。"""
    original = tmp_path / "a.qgs"
    original.write_text("<qgis/>", encoding="utf-8")
    project = _FakeProject(path=str(original), write_ok=False)

    out = _load_actions(monkeypatch, project)["_save_project_if_requested"]()

    assert out["saved"] is False
    assert out["save_reason"] == "write_failed"
    assert Path(out["backup"]).is_file()
