"""P0-1：QgisAdapter 預覽隔離。

規則：propose 一律寫到 adapter 自建的 `_qgis_preview/`，永不觸碰正式
output_path；confirm 才寫正式路徑並拒覆寫（SPEC S2）。

本檔含兩類測試：
1. 參數化：10 個 QGIS action 的 propose 都不碰正式路徑。
2. 變異：把隔離拿掉（`_preview_output_for` 改為 identity）後，同一組斷言
   必須轉紅——證明上面的測試真的對隔離敏感，而不是空過。
"""
from __future__ import annotations

import os
from unittest import mock

import pytest

from arcgis_automation.adapters.qgis_adapter import QgisAdapter

_EXE = r"C:\QGIS\bin\qgis_process.bat"

# action -> 必填輸入欄位（值一律是相對於 tmp_path 的檔名；非路徑欄位另列）。
_ACTION_CASES = {
    "buffer": {"input_layer": "mrt.shp", "distance": "300 Meters"},
    "clip": {"input_features": "a.shp", "clip_features": "b.shp"},
    "intersection": {"input_features": "a.shp", "join_features": "b.shp"},
    "union": {"input_features": "a.shp", "overlay_features": "b.shp"},
    "difference": {"input_features": "a.shp", "overlay_features": "b.shp"},
    "dissolve": {"input_features": "a.shp"},
    "centroids": {"input_features": "a.shp"},
    "export": {"input_features": "a.shp"},
    "reproject": {"input_features": "a.shp", "target_crs": "EPSG:3826"},
    "spatial_join": {"input_features": "a.shp", "join_features": "b.shp"},
}
ALL_ACTIONS = sorted(_ACTION_CASES)
_NON_PATH_FIELDS = frozenset({"distance", "target_crs"})


def _spec(action, tmp_path):
    spec = {"action": action, "output_path": str(tmp_path / "formal.shp")}
    for key, value in _ACTION_CASES[action].items():
        spec[key] = value if key in _NON_PATH_FIELDS else str(tmp_path / value)
    return spec


def _adapter(calls):
    return QgisAdapter(
        qgis_root=r"C:\QGIS",
        resolve_exe=lambda *a, **k: _EXE,
        run_algo=lambda argv: calls.append(argv) or {"success": True},
    )


def _outputs(calls):
    """從 qgis_process argv 取所有 OUTPUT= 值（K=V 形式）。"""
    return [arg.split("=", 1)[1] for argv in calls
            for arg in argv if arg.startswith("OUTPUT=")]


def _run_propose(action, tmp_path, adapter, extra=None):
    spec = _spec(action, tmp_path)
    if extra:
        spec.update(extra)
    with mock.patch.dict(os.environ, {"ARCGIS_WORKSPACE_ROOT": str(tmp_path)}):
        result = adapter.propose_change(
            str(tmp_path / "p.qgs"), spec, str(tmp_path / "prev.png"))
    return spec, os.path.abspath(spec["output_path"]), result


def _assert_propose_isolated(action, tmp_path, calls, adapter):
    """核心不變式：propose 的所有 OUTPUT 都在 `_qgis_preview/`，正式路徑零產物。"""
    _, formal, result = _run_propose(action, tmp_path, adapter)
    outputs = [os.path.abspath(path) for path in _outputs(calls)]
    assert result["success"] is True
    assert outputs, "propose 未產生任何 OUTPUT（測試失效）"
    assert formal not in outputs, "propose 寫到正式輸出路徑（隔離失效）"
    assert not os.path.exists(formal), "propose 在正式路徑留下產物"
    for path in outputs:
        assert os.path.basename(os.path.dirname(path)) == "_qgis_preview", \
            "OUTPUT 不在隔離目錄：%s" % path


@pytest.mark.parametrize("action", ALL_ACTIONS)
def test_propose_never_writes_formal_output(action, tmp_path):
    calls = []
    _assert_propose_isolated(action, tmp_path, calls, _adapter(calls))


@pytest.mark.parametrize("action", ALL_ACTIONS)
def test_mutation_without_isolation_turns_red(action, tmp_path, monkeypatch):
    """變異測試：拿掉隔離後，同一組斷言必須失敗（且失敗原因就是隔離失效）。"""
    monkeypatch.setattr(QgisAdapter, "_preview_output_for", lambda self, output: output)
    calls = []
    with pytest.raises(AssertionError) as excinfo:
        _assert_propose_isolated(action, tmp_path, calls, _adapter(calls))
    assert "隔離失效" in str(excinfo.value)


def test_propose_ignores_caller_preview_output_flag(tmp_path):
    """呼叫端就算把 _preview_output_path 指到正式路徑，也不得影響隔離。"""
    calls = []
    adapter = _adapter(calls)
    spec = _spec("buffer", tmp_path)
    _, formal, result = _run_propose(
        "buffer", tmp_path, adapter,
        extra={"_preview_mode": True, "_preview_output_path": spec["output_path"]})
    assert result["success"] is True
    assert formal not in [os.path.abspath(p) for p in _outputs(calls)]
    assert not os.path.exists(formal)


def test_propose_ignores_out_of_workspace_preview_flag(tmp_path):
    """呼叫端不得用 _preview_output_path 把輸出導到工作區外。"""
    calls = []
    evil = os.path.join(os.path.dirname(str(tmp_path)), "escape.shp")
    _, formal, result = _run_propose(
        "buffer", tmp_path, _adapter(calls),
        extra={"_preview_output_path": evil})
    assert result["success"] is True
    assert not os.path.exists(evil)
    assert formal not in [os.path.abspath(p) for p in _outputs(calls)]


def test_confirm_commit_still_targets_formal_output(tmp_path):
    """隔離只作用於 propose；confirm 必須寫正式 output_path（否則永遠產不出成品）。"""
    calls = []
    spec = _spec("buffer", tmp_path)
    with mock.patch.dict(os.environ, {"ARCGIS_WORKSPACE_ROOT": str(tmp_path)}):
        _adapter(calls).confirm_commit(str(tmp_path / "p.qgs"), spec)
    assert os.path.abspath(_outputs(calls)[0]) == os.path.abspath(spec["output_path"])


def test_preview_path_is_deterministic_across_repeats(tmp_path):
    """重複 propose 覆蓋同一個隔離檔，不在磁碟累積歷史預覽。"""
    calls = []
    adapter = _adapter(calls)
    first = _run_propose("dissolve", tmp_path, adapter)[2]["preview_output_path"]
    second = _run_propose("dissolve", tmp_path, adapter)[2]["preview_output_path"]
    assert first == second
    assert os.path.basename(os.path.dirname(first)) == "_qgis_preview"
