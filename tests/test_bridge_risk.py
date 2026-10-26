# -*- coding: utf-8 -*-
"""risk.assess_risk 風險分級單測（借鑑 GeoAIChat 三層安全的呈現層）。

護欄對應（security-audit-2026-10-18.md）：
- danger：輸出已存在 / 輸出在工作區界外 / 輸入圖層缺失；
- warn：要素數 ≥ 5 萬 / CRS 不一致 / .gdb 輸出；
- 風險一律服務端計算，規則帶版本 + 內容指紋（可重現、可審計）。
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

BRIDGE_DIR = Path(__file__).resolve().parents[1] / "gui-redesign" / "bridge"
if str(BRIDGE_DIR) not in sys.path:
    sys.path.insert(0, str(BRIDGE_DIR))

from risk import assess_risk  # noqa: E402


def _args(output: str, input_layer: str = "roads.shp") -> dict:
    return {"input_layer": input_layer, "output_path": output,
            "distance": {"value": 100, "unit": "meter"}}


def test_info_for_fresh_output(tmp_path):
    ws = str(tmp_path)
    risk = assess_risk(_args(str(tmp_path / "out.shp")), ws)
    assert risk["level"] == "info"
    assert risk["reasons"] == []
    assert risk["rules_version"] == "1.1"
    assert len(risk["rules_sha256"]) == 16


def test_danger_when_output_exists(tmp_path):
    (tmp_path / "out.shp").write_bytes(b"")
    risk = assess_risk(_args(str(tmp_path / "out.shp")), str(tmp_path))
    assert risk["level"] == "danger"
    assert any("已存在" in r for r in risk["reasons"])
    assert risk["affected_outputs"][0]["exists"] is True


def test_danger_when_output_outside_workspace(tmp_path):
    outside = tmp_path.parent / "elsewhere_out.shp"
    risk = assess_risk(_args(str(outside)), str(tmp_path))
    assert risk["level"] == "danger"
    assert any("工作區邊界" in r for r in risk["reasons"])


def test_danger_when_input_missing(tmp_path):
    risk = assess_risk(
        _args(str(tmp_path / "out.shp"), input_layer=str(tmp_path / "nope.shp")),
        str(tmp_path))
    assert risk["level"] == "danger"
    assert any("輸入" in r for r in risk["reasons"])


# ── v1.1：地理資料庫內 FC 的存在性特判（os.path.exists 對庫內 FC 恆 False）──
def test_info_when_input_is_library_fc(tmp_path):
    """庫內 FC（gdb\\Placemarks\\Polylines）不得因 os.path 誤判而升 danger。"""
    gdb = tmp_path / "track.gdb"
    gdb.mkdir()
    fc = gdb / "Placemarks" / "Polylines"
    risk = assess_risk(
        _args(str(tmp_path / "out.shp"), input_layer=str(fc)),
        str(tmp_path))
    assert risk["level"] == "info"
    assert not any("輸入" in r for r in risk["reasons"])


def test_info_when_input_is_mdb_fc_and_forward_slashes(tmp_path):
    """.mdb 庫內 FC 同規則；/ \\ 混寫也要走庫根判定。"""
    mdb = tmp_path / "cadastre.mdb"
    mdb.write_bytes(b"")
    fc = str(mdb).replace("\\", "/") + "/pts"
    risk = assess_risk(
        _args(str(tmp_path / "out.shp"), input_layer=fc),
        str(tmp_path))
    assert risk["level"] == "info"


def test_danger_when_library_root_missing(tmp_path):
    """庫根本身不存在——庫內 FC 路徑一樣升 danger。"""
    fc = tmp_path / "nope.gdb" / "Placemarks" / "Polylines"
    risk = assess_risk(
        _args(str(tmp_path / "out.shp"), input_layer=str(fc)),
        str(tmp_path))
    assert risk["level"] == "danger"
    assert any("輸入" in r for r in risk["reasons"])


def test_info_when_input_is_library_root_itself(tmp_path):
    """input 就是庫根目錄——行為與一般路徑一致（存在即放行）。"""
    gdb = tmp_path / "track.gdb"
    gdb.mkdir()
    risk = assess_risk(
        _args(str(tmp_path / "out.shp"), input_layer=str(gdb)),
        str(tmp_path))
    assert risk["level"] == "info"


def test_warn_when_large_input(tmp_path):
    big = tmp_path / "big.shp"
    big.write_bytes(b"")
    facts = {str(big): {"feature_count": 50000, "srs_wkid": 4326}}
    risk = assess_risk(
        _args(str(tmp_path / "out.shp"), input_layer=str(big)),
        str(tmp_path), facts)
    assert risk["level"] == "warn"
    assert any("50,000" in r for r in risk["reasons"])


def test_warn_when_srs_mismatch(tmp_path):
    inp = tmp_path / "mixed.shp"
    inp.write_bytes(b"")
    inp = str(inp)
    facts = {inp: {"feature_count": 10, "srs_wkid": 3857, "dominant_srs_wkid": 4326}}
    risk = assess_risk(_args(str(tmp_path / "out.shp"), input_layer=inp),
                       str(tmp_path), facts)
    assert risk["level"] == "warn"
    assert any("不一致" in r for r in risk["reasons"])


def test_warn_when_gdb_output(tmp_path):
    risk = assess_risk(
        _args(str(tmp_path / "x.gdb" / "fc")), str(tmp_path))
    assert risk["level"] == "warn"
    assert any("gdb" in r.lower() or "地理資料庫" in r for r in risk["reasons"])


def test_danger_beats_warn(tmp_path):
    """danger 條件與 warn 條件同時命中時，等級取最高（_LEVEL_ORDER）。"""
    (tmp_path / "out.gdb").mkdir()
    facts = {str(tmp_path / "big.shp"): {"feature_count": 60000, "srs_wkid": 4326}}
    risk = assess_risk(
        _args(str(tmp_path / "out.gdb" / "fc"), input_layer=str(tmp_path / "big.shp")),
        str(tmp_path), facts)
    assert risk["level"] == "danger"
    assert any("gdb" in r.lower() or "地理資料庫" in r for r in risk["reasons"])


def test_affected_inputs_only_basename(tmp_path):
    inp = str(tmp_path / "deep" / "nested" / "roads.shp")
    risk = assess_risk(_args(str(tmp_path / "out.shp"), input_layer=inp), str(tmp_path))
    entry = risk["affected_inputs"][0]
    assert entry["name"] == "roads.shp"
    assert entry["source"] == "roads.shp"


def test_rules_fingerprint_stable(tmp_path):
    a = assess_risk(_args(str(tmp_path / "a.shp")), str(tmp_path))
    b = assess_risk(_args(str(tmp_path / "b.shp")), str(tmp_path))
    assert a["rules_sha256"] == b["rules_sha256"]


def test_empty_arguments_do_not_crash(tmp_path):
    risk = assess_risk({}, str(tmp_path))
    assert risk["level"] == "info"
    assert risk["affected_inputs"][0]["name"] == "—"


# ── kml_export 分支：輸入是 mxd 專案檔，layer 為 bare 圖層名（不對應檔案）──
def _kml_args(project: str, output: str, layer: str = "roads") -> dict:
    return {"project_path": project, "layer": layer, "output_path": output}


def test_kml_info_for_fresh_output(tmp_path):
    proj = tmp_path / "a.mxd"
    proj.write_bytes(b"")
    risk = assess_risk(_kml_args(str(proj), str(tmp_path / "a.kml")),
                       str(tmp_path), tool="kml_export")
    assert risk["level"] == "info"
    assert risk["affected_inputs"][0]["source"] == "roads"


def test_kml_danger_when_project_missing(tmp_path):
    risk = assess_risk(_kml_args(str(tmp_path / "nope.mxd"), str(tmp_path / "a.kml")),
                       str(tmp_path), tool="kml_export")
    assert risk["level"] == "danger"
    assert any("專案檔" in r for r in risk["reasons"])


def test_kml_danger_when_output_exists(tmp_path):
    proj = tmp_path / "a.mxd"
    proj.write_bytes(b"")
    (tmp_path / "a.kml").write_bytes(b"")
    risk = assess_risk(_kml_args(str(proj), str(tmp_path / "a.kml")),
                       str(tmp_path), tool="kml_export")
    assert risk["level"] == "danger"


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))
