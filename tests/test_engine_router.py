"""spec: arcgis-automation-v1-spec.md Child Issue #2.

2026-08-20 在真實 ArcMap 10.3 機器上發現：原本用「目前這個 Python 進程裡 import arcpy」
的偵測法，在純 ArcMap 機器上必然誤判成「沒有 ArcGIS」——因為 ArcMap 的 arcpy 只存在於它
自帶的 Python 2.7，跟本專案主體的 Python 3 是不同進程，Python 3 進程天生 import 不到。
改成用 subprocess 探測候選直譯器，不假設自己正跑在對的直譯器裡。
"""
from __future__ import annotations

import os
import subprocess
from unittest import mock

import pytest

from arcgis_automation import engine_router
from arcgis_automation.engine_router import AdapterNotFoundError
from arcgis_automation.jobs_store import ADAPTER_ARCPY_LEGACY, ADAPTER_ARCPY_PRO


def _fake_run(output_by_exe: dict[str, str]):
    def run(cmd, **kwargs):
        python_exe = cmd[0]
        output = output_by_exe.get(python_exe, "")
        return subprocess.CompletedProcess(cmd, 0, stdout=output, stderr="")

    return run


def test_returns_pro_when_a_pro_python_candidate_reports_pro():
    candidates = ["C:\\fake\\arcgispro-py3\\python.exe", "C:\\fake\\ArcGIS10.3\\python.exe"]
    with mock.patch(
        "arcgis_automation.engine_router.subprocess.run",
        side_effect=_fake_run({candidates[0]: "PRO\n"}),
    ):
        assert engine_router.detect_adapter(python_candidates=candidates) == ADAPTER_ARCPY_PRO


def test_returns_legacy_when_only_a_legacy_python_candidate_reports_legacy():
    """對應真實 ArcMap 10.3 機器上會發生的情況：只有 Legacy 候選探測得到東西。"""
    candidates = ["C:\\fake\\ArcGIS10.3\\python.exe"]
    with mock.patch(
        "arcgis_automation.engine_router.subprocess.run",
        side_effect=_fake_run({candidates[0]: "LEGACY\n"}),
    ):
        assert engine_router.detect_adapter(python_candidates=candidates) == ADAPTER_ARCPY_LEGACY


def test_raises_when_no_candidate_python_exists_or_reports_anything():
    with mock.patch(
        "arcgis_automation.engine_router.subprocess.run",
        side_effect=_fake_run({}),
    ):
        with pytest.raises(AdapterNotFoundError):
            engine_router.detect_adapter(python_candidates=["C:\\nope\\python.exe"])


def test_raises_when_candidate_python_is_missing_entirely():
    """候選路徑對應的 python.exe 根本不存在（FileNotFoundError）時不能整個崩潰。"""

    def run(cmd, **kwargs):
        raise FileNotFoundError(cmd[0])

    with mock.patch("arcgis_automation.engine_router.subprocess.run", side_effect=run):
        with pytest.raises(AdapterNotFoundError):
            engine_router.detect_adapter(python_candidates=["C:\\nope\\python.exe"])


def test_unlicensed_candidate_is_treated_as_legacy():
    """ProductInfo 回傳 NotLicensed 時，預設行為繼續當 LEGACY 使用（已在真機證實
    這樣做不會出錯）；若想恢復原版明確拒絕的行為，可設 ARCGIS_ALLOW_UNLICENSED=0。"""
    candidates = ["C:\\fake\\ArcGIS10.3\\python.exe"]
    with mock.patch(
        "arcgis_automation.engine_router.subprocess.run",
        side_effect=_fake_run({candidates[0]: "UNLICENSED\n"}),
    ):
        env = engine_router.detect_environment(python_candidates=candidates)

    assert env.adapter_used == ADAPTER_ARCPY_LEGACY
    assert env.python_exe == candidates[0]


def test_unlicensed_rejected_when_env_var_disallows():
    """ARCGIS_ALLOW_UNLICENSED=0 時，UNLICENSED 會恢復拋 AdapterNotFoundError。"""
    candidates = ["C:\\fake\\ArcGIS10.3\\python.exe"]
    with mock.patch(
        "arcgis_automation.engine_router.subprocess.run",
        side_effect=_fake_run({candidates[0]: "UNLICENSED\n"}),
    ), mock.patch.dict(os.environ, {"ARCGIS_ALLOW_UNLICENSED": "0"}):
        with pytest.raises(AdapterNotFoundError):
            engine_router.detect_environment(python_candidates=candidates)


def test_detect_environment_returns_matched_python_exe_alongside_adapter_type():
    """組裝根（composition_root）需要知道『是哪一個候選直譯器』才能組出 Legacy
    橋接 Adapter，不能只有 adapter_used 字串——這是 detect_environment() 存在的理由。"""
    candidates = ["C:\\fake\\arcgispro-py3\\python.exe", "C:\\fake\\ArcGIS10.3\\python.exe"]
    with mock.patch(
        "arcgis_automation.engine_router.subprocess.run",
        side_effect=_fake_run({candidates[1]: "LEGACY\n"}),
    ):
        env = engine_router.detect_environment(python_candidates=candidates)

    assert env.adapter_used == ADAPTER_ARCPY_LEGACY
    assert env.python_exe == candidates[1]


def test_detect_adapter_stays_a_thin_wrapper_over_detect_environment():
    candidates = ["C:\\fake\\ArcGIS10.3\\python.exe"]
    with mock.patch(
        "arcgis_automation.engine_router.subprocess.run",
        side_effect=_fake_run({candidates[0]: "PRO\n"}),
    ):
        assert engine_router.detect_adapter(python_candidates=candidates) == ADAPTER_ARCPY_PRO


def test_default_candidates_are_discovered_without_explicit_argument():
    """不傳 python_candidates 時,要自己去找候選路徑,不是硬性要求呼叫端知道路徑在哪。"""
    with mock.patch(
        "arcgis_automation.engine_router._discover_python_candidates",
        return_value=["C:\\fake\\python.exe"],
    ), mock.patch(
        "arcgis_automation.engine_router.subprocess.run",
        side_effect=_fake_run({"C:\\fake\\python.exe": "PRO\n"}),
    ):
        assert engine_router.detect_adapter() == ADAPTER_ARCPY_PRO


def test_probe_does_not_inherit_mcp_stdio_stdin():
    """ArcGIS Python 探測不得繼承 MCP 的長連線 stdin，否則會一直等待輸入。"""
    candidate = "C:\\fake\\ArcGIS10.4\\python.exe"
    calls = []

    def run(cmd, **kwargs):
        calls.append(kwargs)
        return subprocess.CompletedProcess(cmd, 0, stdout="LEGACY\n", stderr="")

    with mock.patch("arcgis_automation.engine_router.subprocess.run", side_effect=run):
        assert engine_router.detect_adapter(python_candidates=[candidate]) == ADAPTER_ARCPY_LEGACY

    assert calls[0]["stdin"] is subprocess.DEVNULL
