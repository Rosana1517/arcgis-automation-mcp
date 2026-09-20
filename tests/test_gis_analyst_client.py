"""GISAnalystClient 單元測試：全部 mock urllib，不打真實網路。"""
from __future__ import annotations

import json
from unittest import mock

import pytest

from arcgis_automation.llm_clients.gis_analyst_client import (
    GISAnalystClient,
    GISRequestError,
    GISResponseParseError,
)


def _fake_response(content: str):
    body = json.dumps(
        {"choices": [{"message": {"content": content}}]}
    ).encode("utf-8")
    cm = mock.MagicMock()
    cm.__enter__.return_value.read.return_value = body
    return cm


@pytest.fixture()
def client():
    return GISAnalystClient(
        base_url="https://apihub.agnes-ai.com/v1",
        api_key="sk-test",
        model="agnes-2.0-flash",
    )


def test_analyze_requirement_parses_json_content(client):
    fake_content = json.dumps({"layers_needed": ["roads"], "scale": "1:5000", "spatial_reference": 3826})
    with mock.patch("urllib.request.urlopen", return_value=_fake_response(fake_content)):
        result = client.analyze_requirement("畫一張 TWD97 市區道路圖", None)

    assert result["layers_needed"] == ["roads"]
    assert result["spatial_reference"] == 3826


def test_analyze_requirement_strips_markdown_code_fence(client):
    fake_content = "```json\n" + json.dumps({"layers_needed": [], "scale": "1:1000"}) + "\n```"
    with mock.patch("urllib.request.urlopen", return_value=_fake_response(fake_content)):
        result = client.analyze_requirement("測試", None)

    assert result == {"layers_needed": [], "scale": "1:1000"}


def test_translate_revision_sends_current_state_and_instruction(client):
    fake_content = json.dumps({"action": "set_symbology", "layer": "roads", "params": {}})
    captured_request = {}

    def fake_urlopen(req, timeout):
        captured_request["body"] = json.loads(req.data.decode("utf-8"))
        return _fake_response(fake_content)

    with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
        result = client.translate_revision("把道路圖層改成藍色", {"layers": ["roads"]})

    assert result == {"action": "set_symbology", "layer": "roads", "params": {}}
    user_message = captured_request["body"]["messages"][1]["content"]
    assert "把道路圖層改成藍色" in user_message
    assert "roads" in user_message


def test_plan_operations_parses_operations_list(client):
    fake_content = json.dumps(
        {"operations": [{"action": "export_layout", "output_path": "out.pdf"}]}
    )
    with mock.patch("urllib.request.urlopen", return_value=_fake_response(fake_content)):
        result = client.plan_operations({"layers_needed": ["roads"]}, {"layers": []})

    assert result == [{"action": "export_layout", "output_path": "out.pdf"}]


def test_plan_operations_rejects_non_list_operations(client):
    fake_content = json.dumps({"operations": "not a list"})
    with mock.patch("urllib.request.urlopen", return_value=_fake_response(fake_content)):
        with pytest.raises(GISResponseParseError):
            client.plan_operations({}, {})


def test_non_json_content_raises_parse_error(client):
    with mock.patch("urllib.request.urlopen", return_value=_fake_response("這不是 JSON")):
        with pytest.raises(GISResponseParseError):
            client.analyze_requirement("測試", None)


def test_unexpected_response_shape_raises_request_error(client):
    body = json.dumps({"unexpected": "shape"}).encode("utf-8")
    cm = mock.MagicMock()
    cm.__enter__.return_value.read.return_value = body
    with mock.patch("urllib.request.urlopen", return_value=cm):
        with pytest.raises(GISRequestError):
            client.analyze_requirement("測試", None)


def test_system_prompt_contains_gis_analyst_keyword(client):
    """驗證 system prompt 確實注入了 GIS Analyst 專家人格關鍵字。"""
    captured_messages = {}

    def fake_urlopen(req, timeout):
        body = json.loads(req.data.decode("utf-8"))
        captured_messages["messages"] = body["messages"]
        return _fake_response(json.dumps({"layers_needed": [], "scale": "1:1000"}))

    with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
        client.analyze_requirement("測試", None)

    system_content = captured_messages["messages"][0]["content"]
    assert "GIS Analyst" in system_content
    assert "CRS" in system_content


def test_plan_operations_system_prompt_contains_colorbrewer_rule(client):
    """驗證 plan_operations 的 system prompt 包含 ColorBrewer 配色規則。"""
    captured_messages = {}

    def fake_urlopen(req, timeout):
        body = json.loads(req.data.decode("utf-8"))
        captured_messages["messages"] = body["messages"]
        return _fake_response(json.dumps({"operations": []}))

    with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
        client.plan_operations({}, {})

    system_content = captured_messages["messages"][0]["content"]
    assert "ColorBrewer" in system_content
    assert "colorblind-safe" in system_content


def test_plan_operations_system_prompt_contains_disk_asset_rule(client):
    """驗證 plan_operations 的 system prompt 包含 disk_available_layers 資產查閱規則。"""
    captured_messages = {}

    def fake_urlopen(req, timeout):
        body = json.loads(req.data.decode("utf-8"))
        captured_messages["messages"] = body["messages"]
        return _fake_response(json.dumps({"operations": []}))

    with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
        client.plan_operations({}, {})

    system_content = captured_messages["messages"][0]["content"]
    assert "disk_available_layers" in system_content
    assert "盤面資產查閱" in system_content or "資產查閱" in system_content
