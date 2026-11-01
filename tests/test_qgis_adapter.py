"""QgisAdapter 單元測試（雙棲 Phase 2）：以 fake 後端驗證 dispatch、工作區邊界、
距離契約、預覽/提交、read_state；不需安裝 QGIS。"""
from __future__ import annotations

import os
from unittest import mock

import pytest

from arcgis_automation.adapters.qgis_adapter import QgisAdapter, UnsupportedActionError
from arcgis_automation.adapters.qgis_geoprocessing import QgisBackendError
from arcgis_automation.workspace_paths import WorkspaceBoundaryError


def _adapter(recorder):
    return QgisAdapter(
        qgis_root=r"C:\QGIS",
        resolve_exe=lambda *a, **k: r"C:\QGIS\bin\qgis_process.bat",
        run_algo=lambda argv: recorder.append(argv) or {"success": True},
    )


def _ws(tmp_path):
    return mock.patch.dict(os.environ, {"ARCGIS_WORKSPACE_ROOT": str(tmp_path)})


def test_buffer_propose_runs_and_summarizes(tmp_path):
    calls = []
    spec = {
        "action": "buffer",
        "input_layer": str(tmp_path / "mrt.shp"),
        "output_path": str(tmp_path / "mrt_300m.shp"),
        "distance": "300 Meters",
    }
    with _ws(tmp_path):
        out = _adapter(calls).propose_change(str(tmp_path / "p.qgs"), spec, str(tmp_path / "prev.png"))
    assert out["success"] is True
    assert "buffer" in out["diff_summary"] and "distance=300" in out["diff_summary"]
    argv = calls[0]
    assert "native:buffer" in argv and "DISTANCE=300" in argv


def test_buffer_distance_kilometers_scaled_to_metres(tmp_path):
    calls = []
    spec = {"action": "buffer", "input_layer": str(tmp_path / "a.shp"),
            "output_path": str(tmp_path / "o.shp"), "distance": "2 Kilometers"}
    with _ws(tmp_path):
        _adapter(calls).propose_change(str(tmp_path / "p.qgs"), spec, str(tmp_path / "x.png"))
    assert "DISTANCE=2000" in calls[0]


_GEOGCS_PRJ = ('GEOGCS["GCS_TWD_1997",DATUM["D_TWD_1997",'
               'SPHEROID["GRS_1980",6378137.0,298.257222101]],'
               'PRIMEM["Greenwich",0.0],UNIT["Degree",0.0174532925199433]]')
_PROJCS_PRJ = 'PROJCS["TWD97_TM2",GEOGCS["GCS_TWD_1997",...],UNIT["Meter",1.0]]'


def _make_shp_with_prj(tmp_path, name, prj_text):
    (tmp_path / (name + ".shp")).write_text("x", encoding="utf-8")
    (tmp_path / (name + ".prj")).write_text(prj_text, encoding="utf-8")
    return str(tmp_path / (name + ".shp"))


def test_buffer_geographic_input_reprojects_then_buffers(tmp_path):
    calls = []
    src = _make_shp_with_prj(tmp_path, "mrt_geo", _GEOGCS_PRJ)
    spec = {"action": "buffer", "input_layer": src,
            "output_path": str(tmp_path / "out.shp"), "distance": "300 Meters"}
    with _ws(tmp_path):
        out = _adapter(calls).propose_change(str(tmp_path / "p.qgs"), spec, str(tmp_path / "x.png"))
    assert len(calls) == 2
    assert "native:reprojectlayer" in calls[0] and "TARGET_CRS=EPSG:3826" in calls[0]
    assert "native:buffer" in calls[1] and "DISTANCE=300" in calls[1]
    assert "reprojected to EPSG:3826" in out["diff_summary"]


def test_buffer_geographic_input_honours_projected_crs_override(tmp_path):
    calls = []
    src = _make_shp_with_prj(tmp_path, "mrt_geo", _GEOGCS_PRJ)
    spec = {"action": "buffer", "input_layer": src, "output_path": str(tmp_path / "o.shp"),
            "distance": "300 Meters", "projected_crs": "EPSG:32651"}
    with _ws(tmp_path):
        _adapter(calls).propose_change(str(tmp_path / "p.qgs"), spec, str(tmp_path / "x.png"))
    assert "TARGET_CRS=EPSG:32651" in calls[0]


def test_buffer_projected_input_skips_reproject(tmp_path):
    calls = []
    src = _make_shp_with_prj(tmp_path, "mrt_proj", _PROJCS_PRJ)
    spec = {"action": "buffer", "input_layer": src,
            "output_path": str(tmp_path / "o.shp"), "distance": "300 Meters"}
    with _ws(tmp_path):
        out = _adapter(calls).propose_change(str(tmp_path / "p.qgs"), spec, str(tmp_path / "x.png"))
    assert len(calls) == 1 and "native:buffer" in calls[0]
    assert "reprojected" not in out["diff_summary"]


def test_clip_and_intersection_dispatch(tmp_path):
    calls = []
    with _ws(tmp_path):
        a = _adapter(calls)
        a.propose_change(str(tmp_path / "p.qgs"), {
            "action": "clip", "input_features": str(tmp_path / "a.shp"),
            "clip_features": str(tmp_path / "b.shp"), "output_path": str(tmp_path / "c.shp")},
            str(tmp_path / "1.png"))
        a.propose_change(str(tmp_path / "p.qgs"), {
            "action": "intersection", "input_features": str(tmp_path / "a.shp"),
            "join_features": str(tmp_path / "d.shp"), "output_path": str(tmp_path / "e.shp")},
            str(tmp_path / "2.png"))
    assert "native:clip" in calls[0]
    assert "native:intersection" in calls[1]


def test_unsupported_action_raises(tmp_path):
    with _ws(tmp_path), pytest.raises(UnsupportedActionError):
        _adapter([]).propose_change(str(tmp_path / "p.qgs"),
                                    {"action": "raster_calculator", "output_path": str(tmp_path / "o.shp")},
                                    str(tmp_path / "x.png"))


def test_missing_required_field_raises(tmp_path):
    with _ws(tmp_path), pytest.raises(ValueError):
        _adapter([]).propose_change(str(tmp_path / "p.qgs"),
                                    {"action": "buffer", "output_path": str(tmp_path / "o.shp")},
                                    str(tmp_path / "x.png"))


def test_output_outside_workspace_rejected(tmp_path):
    spec = {"action": "buffer", "input_layer": str(tmp_path / "a.shp"),
            "output_path": r"C:\somewhere\else\o.shp", "distance": "300 Meters"}
    with _ws(tmp_path), pytest.raises(WorkspaceBoundaryError):
        _adapter([]).propose_change(str(tmp_path / "p.qgs"), spec, str(tmp_path / "x.png"))


def test_confirm_commit_refuses_overwrite(tmp_path):
    out = tmp_path / "exists.shp"
    out.write_text("x", encoding="utf-8")
    spec = {"action": "buffer", "input_layer": str(tmp_path / "a.shp"),
            "output_path": str(out), "distance": "300 Meters"}
    with _ws(tmp_path), pytest.raises(QgisBackendError):
        _adapter([]).confirm_commit(str(tmp_path / "p.qgs"), spec)


def test_confirm_commit_writes_when_output_absent(tmp_path):
    calls = []
    spec = {"action": "buffer", "input_layer": str(tmp_path / "a.shp"),
            "output_path": str(tmp_path / "new.shp"), "distance": "300 Meters"}
    with _ws(tmp_path):
        out = _adapter(calls).confirm_commit(str(tmp_path / "p.qgs"), spec)
    assert out["success"] is True and len(calls) == 1


def test_read_state_reports_supported_actions_and_layers(tmp_path):
    qgs = tmp_path / "proj.qgs"
    qgs.write_text("<qgis><layername>捷運</layername><layername>公園</layername></qgis>",
                   encoding="utf-8")
    state = _adapter([]).read_state(str(qgs))
    assert state["supported_actions"] == [
        "buffer", "centroids", "clip", "difference", "dissolve",
        "export", "intersection", "reproject", "spatial_join", "union",
    ]
    assert state["layers"] == ["捷運", "公園"]


def test_dissolve_union_difference_centroids_export_dispatch(tmp_path):
    calls = []
    a = str(tmp_path / "a.shp")
    b = str(tmp_path / "b.shp")
    with _ws(tmp_path):
        ad = _adapter(calls)
        ad.propose_change("p.qgs", {"action": "dissolve", "input_features": a,
                                    "output_path": str(tmp_path / "d.shp")}, "1.png")
        ad.propose_change("p.qgs", {"action": "union", "input_features": a,
                                    "overlay_features": b, "output_path": str(tmp_path / "u.shp")}, "2.png")
        ad.propose_change("p.qgs", {"action": "difference", "input_features": a,
                                    "overlay_features": b, "output_path": str(tmp_path / "x.shp")}, "3.png")
        ad.propose_change("p.qgs", {"action": "centroids", "input_features": a,
                                    "output_path": str(tmp_path / "c.shp")}, "4.png")
        ad.propose_change("p.qgs", {"action": "export", "input_features": a,
                                    "output_path": str(tmp_path / "e.gpkg")}, "5.png")
    algos = [c[2] for c in calls]  # argv[2] 是演算法名
    assert algos == ["native:dissolve", "native:union", "native:difference",
                     "native:centroids", "native:savefeatures"]
    assert "OVERLAY=" + b in calls[1]  # union 帶 overlay


def test_reproject_dispatch_and_requires_target_crs(tmp_path):
    calls = []
    spec = {"action": "reproject", "input_features": str(tmp_path / "a.shp"),
            "target_crs": "EPSG:4326", "output_path": str(tmp_path / "o.shp")}
    with _ws(tmp_path):
        _adapter(calls).propose_change("p.qgs", spec, "x.png")
    assert "native:reprojectlayer" in calls[0] and "TARGET_CRS=EPSG:4326" in calls[0]
    with _ws(tmp_path), pytest.raises(ValueError):
        _adapter([]).propose_change("p.qgs", {"action": "reproject",
            "input_features": str(tmp_path / "a.shp"), "output_path": str(tmp_path / "o.shp")}, "x.png")


def test_spatial_join_dispatch_with_defaults(tmp_path):
    calls = []
    spec = {"action": "spatial_join", "input_features": str(tmp_path / "a.shp"),
            "join_features": str(tmp_path / "j.shp"), "output_path": str(tmp_path / "o.shp")}
    with _ws(tmp_path):
        _adapter(calls).propose_change("p.qgs", spec, "x.png")
    argv = calls[0]
    assert "native:joinattributesbylocation" in argv
    assert "JOIN=" + str(tmp_path / "j.shp") in argv
    assert "PREDICATE=0" in argv and "METHOD=1" in argv


# ── 可見模式：add_layer（把圖層掛進專案）────────────────────────────────────
# 背景模式（qgis_process CLI）沒有專案概念，它的產出是資料檔；「圖層出現在
# 面板上」只有可見模式做得到。ArcGIS legacy adapter 一直支援 add_layer，
# QGIS 這邊原本漏了——後果是可見模式的節點直接報「不支援 action」，
# 而「看到圖層一層層出現」正是可見模式唯一的賣點（2026-11-01 真機抓到）。

def _visible_adapter():
    session = mock.Mock()
    session.add_layer.return_value = {
        "ok": True, "layer": "probe", "project_layers": ["base", "probe"]}
    return QgisAdapter(visible=session), session


def test_background_adapter_does_not_claim_add_layer():
    """不能對外宣稱支援做不到的事——read_state 的能力清單就是這個來源。"""
    assert "add_layer" not in QgisAdapter()._supported_actions()


def test_visible_adapter_claims_add_layer():
    adapter, _ = _visible_adapter()
    assert "add_layer" in adapter._supported_actions()


def test_visible_add_layer_puts_the_layer_into_the_project(tmp_path):
    adapter, session = _visible_adapter()
    shp = tmp_path / "a.shp"
    shp.write_bytes(b"x")
    result = adapter.propose_change(
        "", {"action": "add_layer", "data_path": str(shp), "layer": "probe"}, "")
    session.add_layer.assert_called_once_with(str(shp), "probe")
    assert result["success"] is True
    assert "probe" in result["diff_summary"]


def test_background_add_layer_is_rejected():
    """背景模式要明確報不支援，不能靜默什麼都不做。"""
    with pytest.raises(UnsupportedActionError):
        QgisAdapter().propose_change(
            "", {"action": "add_layer", "data_path": "x.shp"}, "")


def test_add_layer_without_data_path_fails_loudly():
    adapter, _ = _visible_adapter()
    with pytest.raises(ValueError, match="data_path"):
        adapter.propose_change("", {"action": "add_layer", "layer": "probe"}, "")


def test_add_layer_rejects_missing_file(tmp_path):
    adapter, _ = _visible_adapter()
    with pytest.raises(ValueError, match="不存在"):
        adapter.propose_change(
            "", {"action": "add_layer", "data_path": str(tmp_path / "no.shp")}, "")
