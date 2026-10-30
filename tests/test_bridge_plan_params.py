# -*- coding: utf-8 -*-
"""plan 參數覆寫（P0-3）迴歸測試。

背景：UX 審計 2026-10-29 第 3 條——「自然語言」輸入欄其實只被當成作業標籤，
`distance` 永遠是預設 100m，主標語與行為直接衝突。修法不是接 LLM（那是產品
決策），而是給一個**真的能改參數**的白名單入口：`/api/plan` 的 `params`。

本檔釘住三件事：
1. `merge_params` 的正規化與拒絕行為（未知鍵／非正值／非公尺單位）；
2. 空值＝沿用預設（前端清空欄位即可還原，不該報錯）；
3. 走真 HTTP 的 `/api/plan` 真的把 distance 換掉，未知鍵回 400。
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request

import pytest

from plan_params import ParamError, merge_params

_BASE_JOB = {
    "input_layer": "/ws/trace_points3.shp",
    "output_path": "/ws/out.shp",
    "distance": {"value": 100, "unit": "meter"},
}


# ── merge_params：正規化 ──────────────────────────────────────────
def test_int_distance_is_normalized_to_meter_dict():
    merged = merge_params(dict(_BASE_JOB), {"distance": 500})
    assert merged["distance"] == {"value": 500, "unit": "meter"}


def test_numeric_string_distance_is_accepted():
    """前端 <input> 送來的是字串，必須當數字處理而不是原樣塞進引數。"""
    merged = merge_params(dict(_BASE_JOB), {"distance": "500"})
    assert merged["distance"] == {"value": 500, "unit": "meter"}


def test_fractional_distance_keeps_fraction():
    merged = merge_params(dict(_BASE_JOB), {"distance": 12.5})
    assert merged["distance"] == {"value": 12.5, "unit": "meter"}


def test_dict_distance_without_unit_defaults_to_meter():
    merged = merge_params(dict(_BASE_JOB), {"distance": {"value": 300}})
    assert merged["distance"] == {"value": 300, "unit": "meter"}


def test_input_layer_is_trimmed():
    merged = merge_params(dict(_BASE_JOB), {"input_layer": "  /ws/a.shp  "})
    assert merged["input_layer"] == "/ws/a.shp"


def test_merge_does_not_mutate_inputs():
    original = dict(_BASE_JOB)
    merge_params(original, {"distance": 999, "output_path": "/ws/b.shp"})
    assert original == _BASE_JOB


# ── merge_params：拒絕 ───────────────────────────────────────────
def test_unknown_key_is_rejected_not_silently_ignored():
    """靜默忽略會讓使用者以為設定生效了——比報錯更糟。"""
    with pytest.raises(ParamError) as exc:
        merge_params(dict(_BASE_JOB), {"distnace": 500})
    assert "不支援的參數" in str(exc.value)


def test_zero_and_negative_distance_rejected():
    for bad in (0, -1, "-100"):
        with pytest.raises(ParamError):
            merge_params(dict(_BASE_JOB), {"distance": bad})


def test_non_numeric_distance_rejected():
    with pytest.raises(ParamError):
        merge_params(dict(_BASE_JOB), {"distance": "五百公尺"})


def test_kilometre_unit_rejected():
    """單位只收斂成公尺：把 km 當 m 用是靜默的 1000 倍錯誤。"""
    with pytest.raises(ParamError):
        merge_params(dict(_BASE_JOB), {"distance": {"value": 1, "unit": "km"}})


def test_non_string_input_layer_rejected():
    with pytest.raises(ParamError):
        merge_params(dict(_BASE_JOB), {"input_layer": 123})


def test_params_must_be_a_dict():
    with pytest.raises(ParamError):
        merge_params(dict(_BASE_JOB), ["distance"])


# ── merge_params：空值＝沿用預設 ─────────────────────────────────
@pytest.mark.parametrize("empty", [None, "", "   "])
def test_empty_values_keep_defaults(empty):
    merged = merge_params(dict(_BASE_JOB), {"distance": empty, "input_layer": empty})
    assert merged == _BASE_JOB


def test_none_params_is_a_noop():
    assert merge_params(dict(_BASE_JOB), None) == _BASE_JOB


# ── 真 HTTP：/api/plan 的 params 有沒有效 ────────────────────────
def _post(base, path, payload):
    url = "%s%s" % (base, path)
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"),
                                 method="POST")
    req.add_header("Content-Type", "application/json")
    req.add_header("Host", "127.0.0.1:%d" % int(base.rsplit(":", 1)[1]))
    req.add_header("X-ArcGIS-Bridge", "1")
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8") or "{}")


def test_http_plan_applies_distance_param(live_server):
    base, _ = live_server
    status, body = _post(base, "/api/plan", {"text": "建物點位 500m 緩衝",
                                             "params": {"distance": 500}})
    assert status == 200, body
    assert body["arguments"]["distance"] == {"value": 500, "unit": "meter"}
    assert body["label"] == "建物點位 500m 緩衝"


def test_http_plan_without_params_keeps_default_distance(live_server):
    base, _ = live_server
    status, body = _post(base, "/api/plan", {"text": "預設"})
    assert status == 200, body
    assert body["arguments"]["distance"]["value"] == 100


def test_http_plan_rejects_unknown_param(live_server):
    base, _ = live_server
    status, body = _post(base, "/api/plan", {"params": {"distnace": 500}})
    assert status == 400
    assert "不支援的參數" in body.get("error", "")
