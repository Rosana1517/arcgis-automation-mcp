# -*- coding: utf-8 -*-
"""templates 純資料契約 + 原子存儲單測（C3：run→範本防串改的一線）。

重點：任何可執行語義（import/exec/arcpy/$…）都不允許進入範本，
「錄製」只落純資料；reload 時被手改壞的條目丟棄。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

BRIDGE_DIR = Path(__file__).resolve().parents[1] / "gui-redesign" / "bridge"
if str(BRIDGE_DIR) not in sys.path:
    sys.path.insert(0, str(BRIDGE_DIR))

from templates import (MAX_TEMPLATES, TemplateStore, TemplateValidationError,  # noqa: E402
                       validate_template)


def _doc(**over):
    doc = {
        "name": "緩衝範本",
        "trigger": "manual",
        "agent": "smoke",
        "steps": [{"name": "緩衝分析 Buffer_analysis", "tool": "Buffer_analysis",
                   "params": [{"k": "input_layer", "v": "roads.shp"},
                              {"k": "distance", "v": 100}]}],
        "job": {"input_layer": "roads.shp", "distance": {"value": 100, "unit": "meter"}},
    }
    doc.update(over)
    return doc


def test_valid_template_normalizes():
    out = validate_template(_doc())
    assert out["name"] == "緩衝範本"
    assert out["job"]["distance"] == json.dumps(
        {"value": 100, "unit": "meter"}, ensure_ascii=False)  # dict → JSON 字串


@pytest.mark.parametrize("bad", [
    "import arcpy", "exec(x)", "eval('1')", "__import__", "${LS_COLORS}",
    "$(whoami)", "open('x')", "getattr(os,'system')", "subprocess.Popen",
    "lambda x: x", "os.system('x')", "arcpy.Buffer_analysis",
])
def test_code_markers_rejected_in_param_value(bad):
    with pytest.raises(TemplateValidationError):
        validate_template(_doc(steps=[{"name": "s", "tool": "t",
                                       "params": [{"k": "expression", "v": bad}]}]))


def test_code_marker_rejected_in_name():
    with pytest.raises(TemplateValidationError):
        validate_template(_doc(name="import os"))


def test_key_starting_with_dollar_rejected():
    with pytest.raises(TemplateValidationError):
        validate_template(_doc(job={"$evil": 1, "ok": 2}))


def test_non_scalar_param_rejected():
    with pytest.raises(TemplateValidationError):
        validate_template(_doc(steps=[{"name": "s", "tool": "t",
                                       "params": [{"k": "k", "v": {"nested": 1}}]}]))


def test_name_length_and_emptiness():
    with pytest.raises(TemplateValidationError):
        validate_template(_doc(name=""))
    with pytest.raises(TemplateValidationError):
        validate_template(_doc(name="x" * 81))


def test_steps_bounds():
    with pytest.raises(TemplateValidationError):
        validate_template(_doc(steps=[]))
    with pytest.raises(TemplateValidationError):
        validate_template(_doc(steps=[{"name": "s", "tool": "t"}] * 21))


def test_step_requires_name_and_tool():
    with pytest.raises(TemplateValidationError):
        validate_template(_doc(steps=[{"name": "no-tool"}]))


def test_job_key_cap():
    big = {("k%d" % i): i for i in range(11)}
    with pytest.raises(TemplateValidationError):
        validate_template(_doc(job=big))


def test_store_save_list_roundtrip(tmp_path):
    store = TemplateStore(tmp_path / "templates.json")
    saved = store.save(_doc(name="t1"))
    assert saved["ok"] and saved["id"]
    listed = store.list()
    assert len(listed) == 1
    assert listed[0]["name"] == "t1"
    assert listed[0]["content_sha256"]


def test_store_cap_evicts_oldest(tmp_path):
    store = TemplateStore(tmp_path / "templates.json")
    for i in range(MAX_TEMPLATES + 3):
        store.save(_doc(name="t%02d" % i))
    listed = store.list()
    assert len(listed) == MAX_TEMPLATES
    names = {d["name"] for d in listed}
    assert "t00" not in names and "t02" not in names  # 最舊三筆被逐出


def test_store_discards_tampered_entries(tmp_path):
    path = tmp_path / "templates.json"
    store = TemplateStore(path)
    store.save(_doc(name="keep"))
    data = json.loads(path.read_text(encoding="utf-8"))
    data["templates"][0]["steps"][0]["params"][0]["v"] = "import arcpy"  # 手改壞
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    assert store.list() == []


def test_store_corrupt_file_yields_empty(tmp_path):
    path = tmp_path / "templates.json"
    path.write_text("{broken json", encoding="utf-8")
    assert TemplateStore(path).list() == []


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))
