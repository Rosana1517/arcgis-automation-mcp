# -*- coding: utf-8 -*-
"""GUI 雙引擎路由與護欄（P1-1）。

驗的是「橋接服務這一層」：引擎怎麼決定、pending 怎麼落在對的編排器、以及
risk／digest／核准三道護欄對 QGIS 是否**同樣**生效。

刻意不打真機：QGIS 編排器用真的 registry／service／runtime／run store，只把
worker 的 adapter 換成替身（qgis_process 不是這層的事）。真機證據在
tests/realmachine_gui_qgis_e2e.py。
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
BRIDGE_DIR = REPO / "gui-redesign" / "bridge"
sys.path.insert(0, str(BRIDGE_DIR))
sys.path.insert(0, str(REPO / "src"))

import service  # noqa: E402
from arcgis_automation import qgis_orchestration  # noqa: E402
from arcgis_automation.qgis_worker import QgisWorker  # noqa: E402

_FAKE_QGIS = {"available": True, "root": r"D:\fake-qgis", "exe": "qgis_process.bat",
              "version": "QGIS 4.2.3-fake", "sampled_at": None, "evidence": "real_machine"}


class _FakeAdapter:
    """QGIS 運算核的替身：不寫檔，只回成功摘要。"""

    def __init__(self) -> None:
        self.calls: list[dict] = []

    def confirm_commit(self, project_path, change_spec):
        self.calls.append(change_spec)
        return {"success": True, "diff_summary": "buffer -> %s" % change_spec["output_path"]}


@pytest.fixture()
def bridge_factory(tmp_path, monkeypatch):
    """回傳 make(**kwargs) → Bridge；每個 Bridge 用獨立的 run store。"""
    from arcgis_automation import composition_root
    from arcgis_automation.engine_router import DetectedEnvironment
    from arcgis_automation.jobs_store import ADAPTER_ARCPY_LEGACY

    real_build = composition_root.build_buffer_orchestrator
    adapter = _FakeAdapter()
    saved = {k: os.environ.get(k) for k in ("ARCGIS_RUN_STORE", "ARCGIS_WORKSPACE_ROOT")}

    class _NoMapState:
        def __init__(self, *a, **k):
            pass

        def facts_if_cached(self):
            return {}

    monkeypatch.setattr(service, "MapStateProbe", _NoMapState)
    monkeypatch.setattr(service, "probe_environment",
                        lambda profile: {"status": "ready", "arcpy_version": "10.4.1",
                                         "product": "ArcInfo", "python_executable": "py27"})
    monkeypatch.setattr(
        composition_root, "build_buffer_orchestrator",
        lambda **kw: real_build(
            detect_environment=lambda: DetectedEnvironment(
                ADAPTER_ARCPY_LEGACY, r"C:\Python27\ArcGIS10.4\python.exe"), **kw))
    # QGIS 編排器用真的鏈，只把 worker 的 adapter 換成替身
    monkeypatch.setattr(qgis_orchestration, "QgisWorker",
                        lambda: QgisWorker(adapter=adapter))
    counter = {"n": 0}

    def make(qgis_available: bool = True) -> service.Bridge:
        counter["n"] += 1
        monkeypatch.setattr(service, "probe_qgis",
                            lambda *a, **k: dict(_FAKE_QGIS, available=qgis_available))
        monkeypatch.setattr(service, "RUN_STORE_PATH",
                            tmp_path / ("runs%d.db" % counter["n"]))
        return service.Bridge()

    yield make, adapter
    for key, value in saved.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value


def _ws(bridge) -> Path:
    """在橋接工作區內開一個臨時子目錄。

    路徑必須落在 ARCGIS_WORKSPACE_ROOT 之內：邊界政策會把界外輸出路徑判成
    danger，那會讓「digest／核准」等護欄測試被風險閘提前攔下、測不到目標行為。
    """
    import tempfile

    return Path(tempfile.mkdtemp(prefix="qgis-eng-", dir=str(bridge.workspace)))


def _args(root, **overrides) -> dict:
    (root / "in.shp").write_text("x", encoding="utf-8")   # 輸入存在 → 風險留在 info
    arguments = {
        "input_layer": str(root / "in.shp"),
        "output_path": str(root / "out.shp"),
        "distance": {"value": 300, "unit": "meter"},
    }
    arguments.update(overrides)
    return arguments


def _wait_terminal(bridge, run_id, timeout=5.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        run = bridge.orchestrator._run_store.get_run(run_id)
        if run and run["status"] not in ("accepted", "running"):
            return run
        time.sleep(0.02)
    raise AssertionError("run 未在 %.1fs 內收尾" % timeout)


# ── 引擎決定 ────────────────────────────────────────────────────────────
def test_qgs_project_routes_to_qgis(bridge_factory, tmp_path):
    make, _ = bridge_factory
    bridge = make()
    planned = bridge.plan(arguments=_args(_ws(bridge), project_path=str(_ws(bridge) / "p.qgs")))
    assert planned["engine"] == "qgis"
    assert planned["tool"] == "buffer"


def test_mxd_project_routes_to_arcmap(bridge_factory, tmp_path):
    make, _ = bridge_factory
    bridge = make()
    planned = bridge.plan(arguments=_args(_ws(bridge), project_path=str(_ws(bridge) / "p.mxd")))
    assert planned["engine"] == "arcmap"


def test_default_without_project_keeps_arcmap(bridge_factory, tmp_path):
    make, _ = bridge_factory
    bridge = make()
    assert bridge.plan(arguments=_args(_ws(bridge)))["engine"] == "arcmap"


def test_explicit_engine_overrides_inference(bridge_factory, tmp_path):
    make, _ = bridge_factory
    bridge = make()
    planned = bridge.plan(arguments=_args(_ws(bridge), project_path=str(_ws(bridge) / "p.mxd")),
                          engine="qgis")
    assert planned["engine"] == "qgis"


def test_unknown_engine_value_is_rejected(bridge_factory, tmp_path):
    make, _ = bridge_factory
    bridge = make()
    with pytest.raises(ValueError, match="arcmap／qgis／auto"):
        bridge.plan(arguments=_args(_ws(bridge)), engine="postgis")


def test_qgis_unavailable_fails_loudly(bridge_factory, tmp_path):
    """指定／推得 qgis 但沒安裝 → 明確報錯，不靜默換引擎。"""
    make, _ = bridge_factory
    bridge = make(qgis_available=False)
    with pytest.raises(ValueError, match="QGIS"):
        bridge.plan(arguments=_args(_ws(bridge), project_path=str(_ws(bridge) / "p.qgs")))


# ── 護欄對 QGIS 同樣生效 ────────────────────────────────────────────────
def test_digest_guard_applies_to_qgis(bridge_factory, tmp_path):
    make, _ = bridge_factory
    bridge = make()
    args = _args(_ws(bridge), project_path=str(_ws(bridge) / "p.qgs"))
    bridge.plan(arguments=args)
    with pytest.raises(Exception, match="preview_digest"):
        bridge.execute_async(args, preview_digest="0" * 64, approved_by="Tong", label="x")


def test_empty_approver_is_rejected_for_qgis(bridge_factory, tmp_path):
    make, _ = bridge_factory
    bridge = make()
    args = _args(_ws(bridge), project_path=str(_ws(bridge) / "p.qgs"))
    digest = bridge.plan(arguments=args)["digest"]
    with pytest.raises(ValueError, match="approved_by"):
        bridge.execute_async(args, preview_digest=digest, approved_by="   ", label="x")


def test_danger_needs_typed_confirmation_on_qgis(bridge_factory, tmp_path):
    make, _ = bridge_factory
    bridge = make()
    root = _ws(bridge)
    (root / "out.shp").write_text("x", encoding="utf-8")   # 輸出已存在 → danger
    args = _args(root, project_path=str(root / "p.qgs"))
    planned = bridge.plan(arguments=args)
    assert planned["risk"]["level"] == "danger"
    with pytest.raises(service.RiskNotAcknowledged):
        bridge.execute_async(args, preview_digest=planned["digest"],
                             approved_by="Tong", label="x")
    accepted = bridge.execute_async(args, preview_digest=planned["digest"],
                                    approved_by="Tong", label="x",
                                    approve_text=service.DANGER_CONFIRM_TEXT)
    assert accepted["engine"] == "qgis" and accepted["run_id"]


def test_pending_lives_on_the_chosen_engine(bridge_factory, tmp_path):
    """plan 在 qgis、execute 卻指 arcmap → 必須明說「引擎與預覽不一致」（B-5）。

    舊行為是回「preview_digest does not match any pending preview」——把人導去
    查 digest，但真因是引擎。B-5 之後訊息直接指向引擎。
    """
    make, _ = bridge_factory
    bridge = make()
    args = _args(_ws(bridge), project_path=str(_ws(bridge) / "p.qgs"))
    digest = bridge.plan(arguments=args)["digest"]
    with pytest.raises(Exception, match="引擎與預覽不一致"):
        bridge.execute_async(args, preview_digest=digest, approved_by="Tong",
                             label="x", engine="arcmap")


# ── 端到端（本機、假 adapter）：QGIS run 真的被建立與收尾 ─────────────────
def test_qgis_run_is_recorded_with_runtime_id(bridge_factory, tmp_path):
    make, adapter = bridge_factory
    bridge = make()
    args = _args(_ws(bridge), project_path=str(_ws(bridge) / "p.qgs"))
    planned = bridge.plan(arguments=args)
    accepted = bridge.execute_async(args, preview_digest=planned["digest"],
                                    approved_by="Tong", label="qgis buffer")
    run = _wait_terminal(bridge, accepted["run_id"])
    assert run["runtime_id"] == "qgis"
    assert run["status"] == "succeeded"
    assert adapter.calls and adapter.calls[0]["action"] == "buffer"
    events = [e["event_type"] for e in bridge.list_runs()[0]["events"]]
    assert "RunAccepted" in events or "Accepted" in events


def test_audit_records_engine(bridge_factory, tmp_path):
    make, _ = bridge_factory
    bridge = make()
    args = _args(_ws(bridge), project_path=str(_ws(bridge) / "p.qgs"))
    bridge.plan(arguments=args)
    audit = (BRIDGE_DIR / "bridge_audit.log").read_text(encoding="utf-8").splitlines()[-1]
    assert '"engine": "qgis"' in audit


def test_cancel_routes_to_the_engine_that_ran_it(bridge_factory, tmp_path):
    make, _ = bridge_factory
    bridge = make()
    args = _args(_ws(bridge), project_path=str(_ws(bridge) / "p.qgs"))
    digest = bridge.plan(arguments=args)["digest"]
    run_id = bridge.execute_async(args, preview_digest=digest, approved_by="Tong",
                                  label="x")["run_id"]
    _wait_terminal(bridge, run_id)
    qgis_orch = bridge._router.get("buffer", "qgis")
    assert bridge._orchestrator_for_run(run_id) is qgis_orch


# ── FINDING-004：environment_snapshot 的欄位語義（available 才是權威）──────
class _Profile:
    """profile 的最小替身：快照只看這兩個欄位。"""

    def __init__(self, arcpy_available: bool, backend: str = "arcmap") -> None:
        self.arcpy_available = arcpy_available
        self.backend = backend


def test_environment_snapshot_marks_unavailable_qgis():
    """QGIS 沒裝時 `qgis.available` 必須是 False——不能因為欄位存在就當可用。"""
    from engines import environment_snapshot

    env = {"status": "ready", "arcpy_version": "10.4.1"}
    qgis = {"available": False, "root": r"D:\no-such-qgis", "exe": None,
            "error": "找不到 qgis_process"}
    environment_snapshot(_Profile(True), env, qgis)
    assert env["engines"]["qgis"]["available"] is False
    assert env["engines"]["arcmap"]["available"] is True


def test_environment_snapshot_backend_is_family_not_health():
    """`backend` 只講家族：arcmap 不可用時仍是 arcmap，不得沿用主編排器的 qgis。"""
    from engines import environment_snapshot

    env = {"status": "unlicensed"}
    environment_snapshot(_Profile(False, backend="qgis"), env, {"available": False})
    assert env["engines"]["arcmap"]["available"] is False
    assert env["engines"]["arcmap"]["backend"] == "arcmap"


def test_probe_qgis_with_invalid_root_is_unavailable():
    """不存在的安裝根：回 available=False + 原因，且**不得拋例外**（GUI 要能渲染）。"""
    from engines import probe_qgis

    info = probe_qgis(r"D:\definitely-no-qgis-here", with_version=False)
    assert info["available"] is False
    assert info["root"] == r"D:\definitely-no-qgis-here"
    assert info.get("error"), "不可用時必須附原因，否則 GUI 只能顯示空白"

