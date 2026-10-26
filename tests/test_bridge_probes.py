# -*- coding: utf-8 -*-
"""probes.normalize_layers / layer_facts 純函式單測（地圖感知 U-X 的數據契約）。

護欄對應（C1/G-A9）：絕對路徑不被帶進響應（只留 basename）；
重複數據源聚合；截斷標記；快照缺失時風險事實降級為空表而非觸發真機探針。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

BRIDGE_DIR = Path(__file__).resolve().parents[1] / "gui-redesign" / "bridge"
if str(BRIDGE_DIR) not in sys.path:
    sys.path.insert(0, str(BRIDGE_DIR))

from probes import layer_facts, normalize_layers  # noqa: E402


def _raw(layers):
    return {"layers": layers}


def test_basename_only_no_absolute_path_leak():
    sep = "\\" if os.sep == "\\" else "/"
    src = sep.join(["", "data", "gis", "roads.shp"])
    out = normalize_layers(_raw([
        {"name": "roads", "kind": "feature", "data_source": src,
         "feature_count": 12, "srs_wkid": 4326},
    ]))
    dumped = repr(out)
    assert "roads.shp" in dumped
    assert sep + "data" + sep not in dumped  # 絕對路徑組件不得出現
    assert out["layers"][0]["source"] == "roads.shp"
    assert out["totals"] == {"layers": 1, "features": 12, "duplicates": 0}
    assert out["srs"]["wkid"] == 4326


def test_duplicate_sources_flagged_and_counted():
    out = normalize_layers(_raw([
        {"name": "roads_a", "kind": "feature", "data_source": "d:\\gis\\roads.shp",
         "srs_wkid": 4326},
        {"name": "roads_b", "kind": "feature", "data_source": "D:/GIS/Roads.shp",
         "srs_wkid": 4326},
        {"name": "other", "kind": "feature", "data_source": "d:\\gis\\pts.shp",
         "srs_wkid": 4326},
    ]))
    warn = {ln["name"]: ln["warning"] for ln in out["layers"]}
    assert warn["roads_a"] == "duplicate_source"
    assert warn["roads_b"] == "duplicate_source"
    assert warn["other"] is None
    assert out["totals"]["duplicates"] == 2


def test_dominant_srs_most_frequent():
    out = normalize_layers(_raw([
        {"name": "a", "kind": "feature", "data_source": "a.shp", "srs_wkid": 4326},
        {"name": "b", "kind": "feature", "data_source": "b.shp", "srs_wkid": 3857},
        {"name": "c", "kind": "feature", "data_source": "c.shp", "srs_wkid": 4326},
    ]))
    assert out["srs"]["wkid"] == 4326


def test_truncation_marked():
    layers = [{"name": "l%d" % i, "kind": "feature",
               "data_source": "d%d.shp" % i, "feature_count": 1} for i in range(5)]
    out = normalize_layers(_raw(layers), cap=3)
    assert out["truncated"] is True
    assert out["totals"]["layers"] == 3
    assert out["totals"]["features"] == 3


def test_broken_and_missing_source_warnings():
    out = normalize_layers(_raw([
        {"name": "broken", "kind": "feature", "data_source": "x.shp", "broken": True},
        {"name": "no_src", "kind": "feature", "data_source": None},
        {"name": "no_srs", "kind": "feature", "data_source": "y.shp", "srs_wkid": None},
    ]))
    warn = {ln["name"]: ln["warning"] for ln in out["layers"]}
    assert warn["broken"] == "source_missing"
    assert warn["no_src"] == "source_missing"
    assert warn["no_srs"] == "srs_missing"


def test_non_int_counts_nulled():
    out = normalize_layers(_raw([
        {"name": "a", "kind": "feature", "data_source": "a.shp",
         "feature_count": "many", "srs_wkid": "4326"},
    ]))
    assert out["layers"][0]["feature_count"] is None
    assert out["layers"][0]["srs_wkid"] is None


def test_layer_facts_matches_basename_and_stem():
    snapshot = {
        "status": "ok",
        "srs": {"wkid": 4326},
        "layers": [{"name": "roads", "kind": "feature",
                    "source": "roads.shp", "feature_count": 7, "srs_wkid": 3857}],
    }
    facts = layer_facts(snapshot)
    assert "roads.shp" in facts
    assert "roads" in facts  # 去副檔名 stem 別名
    assert facts["roads.shp"]["feature_count"] == 7
    assert facts["roads.shp"]["dominant_srs_wkid"] == 4326


def test_layer_facts_degraded_snapshot_empty():
    assert layer_facts(None) == {}
    assert layer_facts({"status": "degraded", "layers": [
        {"source": "roads.shp", "feature_count": 7}]}) == {}


def test_normalize_empty_and_garbage():
    assert normalize_layers({})["layers"] == []
    out = normalize_layers(_raw(["not-a-dict", None]))
    assert out["layers"] == []
    assert out["totals"]["layers"] == 0


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))
