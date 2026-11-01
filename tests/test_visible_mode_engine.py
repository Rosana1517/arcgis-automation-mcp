# -*- coding: utf-8 -*-
"""可見模式的引擎解析：**不需要 ArcGIS**。

真機事故（2026-11-01）：`run_workflow` 在開窗之前無條件呼叫
`engine_router.detect_environment()`，而它只找 arcpy。這台開發機沒有
ArcGIS → 拋 `AdapterNotFoundError` → GUI 勾了「顯示引擎視窗」按執行，
只得到「找不到任何可用的 ArcGIS Pro 或 ArcMap 安裝」，QGIS 視窗從頭到尾
沒出現。可見模式要的是 QGIS，不該被 ArcGIS 的存在與否綁住。

背景模式則相反：沒有引擎就該明確失敗，不能因為可見模式放寬而一起變寬。
"""
from __future__ import annotations

from unittest import mock

import pytest

from arcgis_automation.workflow import service
from arcgis_automation.workflow.models import Workflow


def _no_arcgis(monkeypatch):
    """模擬「這台機器沒裝 ArcGIS」——真機上 detect_environment() 就是拋這個。"""
    from arcgis_automation import composition_root

    def _boom(*_args, **_kwargs):
        raise composition_root.AdapterNotFoundError(
            "此機器找不到任何可用的 ArcGIS Pro 或 ArcMap 安裝。")

    monkeypatch.setattr(composition_root.engine_router, "detect_environment", _boom)
    return composition_root


def test_visible_mode_does_not_require_arcgis(monkeypatch):
    """可見模式回 env=None、adapter=qgis，且**不會**去碰偵測。"""
    composition_root = _no_arcgis(monkeypatch)
    env, adapter = composition_root.resolve_run_engine(visible=True)
    assert env is None
    assert adapter == composition_root.ADAPTER_QGIS


def test_background_mode_still_fails_without_any_engine(monkeypatch):
    """背景模式沒有引擎就該失敗——放寬只給可見模式。"""
    composition_root = _no_arcgis(monkeypatch)
    with pytest.raises(composition_root.AdapterNotFoundError):
        composition_root.resolve_run_engine(visible=False)


def test_visible_run_reaches_the_window_step_without_arcgis(monkeypatch):
    """端到端證明：沒 ArcGIS 時 `run_workflow(visible=True)` 仍會走到開窗。

    只測 `resolve_run_engine` 不夠——它不能保證 `run_workflow` 真的用了它。
    這裡讓開窗函式拋一個自訂例外：收到它，就代表流程已經越過環境偵測。
    """
    _no_arcgis(monkeypatch)
    store = mock.Mock()
    store.create_job.return_value = "job-1"
    monkeypatch.setattr(service.jobs_store, "open_or_restore",
                        lambda **_kwargs: store)
    reached = []

    def _fake_open(*_args, **_kwargs):
        reached.append(True)
        raise RuntimeError("到開窗這一步就夠了")

    monkeypatch.setattr(service, "_open_visible_session", _fake_open)
    wf = Workflow(id="wf-1", name="測試工作流")
    with pytest.raises(RuntimeError, match="到開窗這一步就夠了"):
        service.run_workflow(wf, "", real=True, visible=True)
    assert reached


def test_visible_run_records_the_qgis_adapter_in_the_job(monkeypatch):
    """job 記錄的 adapter 要是 qgis，不能是空的或 None。

    這筆記錄是事後追查「這個 job 到底用哪個引擎跑的」的唯一線索；寫錯會讓
    `mcp_tools._adapter_for` 查不到 adapter。
    """
    composition_root = _no_arcgis(monkeypatch)
    store = mock.Mock()
    store.create_job.return_value = "job-1"
    monkeypatch.setattr(service.jobs_store, "open_or_restore",
                        lambda **_kwargs: store)
    monkeypatch.setattr(service, "_open_visible_session",
                        lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError("停")))

    wf = Workflow(id="wf-1", name="測試工作流")
    with pytest.raises(RuntimeError):
        service.run_workflow(wf, "", real=True, visible=True)
    assert store.create_job.call_args[0][1] == composition_root.ADAPTER_QGIS
