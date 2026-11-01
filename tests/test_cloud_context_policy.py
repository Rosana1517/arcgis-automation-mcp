# -*- coding: utf-8 -*-
"""SPEC v2.5 §39 Cloud AI Data Minimization 的驗收測試。

核心不變式：**送出去的 payload 不含本機絕對路徑，但回應能把 token 還原成
可執行路徑**。兩者缺一不可——只遮不還原，LLM 規劃出的路徑全是 `@p1`，
adapter 一個都打不開；只還原不遮，等於沒做。
"""
from __future__ import annotations

import json

from arcgis_automation.cloud_context_policy import (
    CLOUD_DEFAULT,
    LOCAL_ONLY,
    CloudContextPolicy,
    PathRedactor,
    is_local_endpoint,
    minimize_for_cloud,
    policy_for_endpoint,
)
from arcgis_automation.llm_clients.gis_analyst_client import GISAnalystClient
from arcgis_automation.llm_clients.openai_compatible_client import OpenAICompatibleClient

WINDOWS_PATH = r"C:\Users\Tong\Desktop\Project 2\data\roads.shp"


def test_absolute_path_becomes_a_token():
    redactor = PathRedactor()
    assert redactor.redact(WINDOWS_PATH) == "@p1:roads.shp"


def test_token_keeps_the_filename_so_the_model_can_pick():
    """prompt 要求 LLM「從 disk_available_layers 挑相符檔名」——只剩 @p1
    它就挑不動了。檔名保留是功能需求，不是方便。"""
    token = PathRedactor().redact(WINDOWS_PATH)
    assert "roads.shp" in token
    assert "Users" not in token and "Tong" not in token


def test_restore_returns_the_real_path():
    redactor = PathRedactor()
    token = redactor.redact(WINDOWS_PATH)
    assert redactor.restore({"data_path": token})["data_path"] == WINDOWS_PATH


def test_restore_tolerates_filename_drift():
    """LLM 可能把 `@p1:roads.shp` 寫成 `@p1`，或改檔名——token 才是依據。"""
    redactor = PathRedactor()
    redactor.redact(WINDOWS_PATH)
    assert redactor.restore("@p1") == WINDOWS_PATH
    assert redactor.restore("@p1:別的名字.shp") == WINDOWS_PATH


def test_path_list_is_tokenized_item_by_item():
    redactor = PathRedactor()
    state = {"disk_available_layers": [WINDOWS_PATH, r"D:\gis\parcels.shp"]}
    redacted = redactor.redact(state)
    assert redacted["disk_available_layers"] == ["@p1:roads.shp", "@p2:parcels.shp"]
    assert redactor.restore(redacted)["disk_available_layers"] == [
        WINDOWS_PATH, r"D:\gis\parcels.shp"]


def test_path_inside_free_text_is_redacted():
    redactor = PathRedactor()
    text = redactor.redact_text("請把 %s 加進來" % WINDOWS_PATH)
    assert "Tong" not in text
    assert "@p1" in text


def test_data_url_is_left_alone():
    """base64 裡滿是 `/`，硬套路徑正則會把圖片切碎。"""
    blob = "data:image/png;base64,iVBORw0KGgo/AAAA/w0K/9k="
    assert PathRedactor().redact({"url": blob})["url"] == blob


def test_data_prefix_is_not_a_redaction_backdoor():
    """只放過真正的 data URL。若條件寫成「開頭是 data: 就跳過」，任何字串都能
    帶著真路徑穿過脫敏——那不是優化，是後門。"""
    sneaky = "data:隨手寫 %s" % WINDOWS_PATH
    redacted = PathRedactor().redact({"v": sneaky})
    assert "Tong" not in redacted["v"]
    assert "@p1" in redacted["v"]


def test_redaction_preserves_structure_and_leaves_no_paths():
    """用 `read_state` 實際會送出的欄位（見 arcpy_legacy_adapter.read_state）。

    不變式兩條：結構不變（不增不刪欄位）、整包送出去後找不到任何絕對路徑。
    這同時說明 `allow_attribute_sampling` / `allow_geometry` 的 False 是「靠
    送出的內容本身」成立，而不是靠一個沒人讀的旗標。"""
    state = {
        "layers": ["roads", "parcels"],
        "supported_actions": ["add_layer"],
        "data_frames": [{"name": "圖層", "spatial_reference": 3826}],
        "spatial_reference": 3826,
        "layer_spatial_references": [{"name": "roads", "spatial_reference": 3826}],
        "disk_available_layers": [WINDOWS_PATH],
    }
    redacted = PathRedactor().redact(state)
    assert set(redacted) == set(state)
    assert redacted["disk_available_layers"] == ["@p1:roads.shp"]
    body = json.dumps(redacted, ensure_ascii=False)
    assert "Tong" not in body and "Users" not in body


def test_localhost_endpoint_keeps_paths_intact():
    """資料沒離開這台機器，遮了只會讓模型變笨。"""
    assert is_local_endpoint("http://127.0.0.1:11434/v1")
    assert is_local_endpoint("http://localhost:8080/v1")
    assert policy_for_endpoint("http://127.0.0.1:11434/v1") is LOCAL_ONLY


def test_remote_endpoint_gets_the_cloud_policy():
    assert not is_local_endpoint("https://api.example.com/v1")
    assert policy_for_endpoint("https://api.example.com/v1") is CLOUD_DEFAULT


def test_project_and_customer_names_are_replaced():
    state = {"project_name": "客戶A地籍", "customer": "王先生", "layers": ["roads"]}
    redacted = minimize_for_cloud(state)
    assert redacted["project_name"] == "@project"
    assert redacted["customer"] == "@customer"
    assert redacted["layers"] == ["roads"]


def test_filenames_can_be_dropped_entirely():
    policy = CloudContextPolicy(keep_filenames=False)
    assert PathRedactor(policy).redact(WINDOWS_PATH) == "@p1"


def test_each_request_has_its_own_token_table():
    """共用一張表會讓並行請求把對方的 token 還原成錯誤路徑。"""
    first, second = PathRedactor(), PathRedactor()
    first.redact(WINDOWS_PATH)
    second.redact(r"D:\gis\parcels.shp")
    assert first.restore("@p1") == WINDOWS_PATH
    assert second.restore("@p1") == r"D:\gis\parcels.shp"


def _capture(client):
    seen = {}

    def fake_post(payload):
        seen["body"] = json.dumps(payload, ensure_ascii=False)
        return json.dumps({"operations": [{"action": "add_layer", "data_path": "@p1"}]})

    client._post_chat_completions = fake_post
    return seen


def test_openai_client_never_sends_absolute_paths():
    """端到端：真正送出去的 body 不含路徑，回來的 token 還原成原路徑。"""
    client = OpenAICompatibleClient("https://api.example.com/v1", "k", "m")
    seen = _capture(client)
    operations = client.plan_operations(
        {"layers_needed": ["roads"]}, {"disk_available_layers": [WINDOWS_PATH]})
    assert "Tong" not in seen["body"] and "Users" not in seen["body"]
    assert "@p1" in seen["body"]
    assert operations[0]["data_path"] == WINDOWS_PATH


def test_gis_analyst_client_never_sends_absolute_paths():
    """第二個 provider 實作走同一套政策——不能只有一個 client 有防護。"""
    client = GISAnalystClient("https://api.example.com/v1", "k", "m")
    seen = _capture(client)
    operations = client.plan_operations(
        {"layers_needed": ["roads"]}, {"disk_available_layers": [WINDOWS_PATH]})
    assert "Tong" not in seen["body"]
    assert operations[0]["data_path"] == WINDOWS_PATH


def test_restored_path_is_usable_not_json_escaped():
    """回歸：脫敏若發生在 json.dumps **之後**，token 存到的是 `C:\\\\Users\\\\…`
    這種帶轉義的形式，還原後 exists() 永遠 False 卻不報錯——最壞的一種錯。"""
    client = OpenAICompatibleClient("https://api.example.com/v1", "k", "m")
    _capture(client)
    operations = client.plan_operations({}, {"disk_available_layers": [WINDOWS_PATH]})
    restored = operations[0]["data_path"]
    assert "\\\\" not in restored
    assert restored == WINDOWS_PATH


def test_local_endpoint_sends_the_real_path():
    """Ollama 這類本機端點要拿到真路徑，否則規劃出來的東西不能用。"""
    client = OpenAICompatibleClient("http://127.0.0.1:11434/v1", "k", "m")
    seen = _capture(client)
    client.plan_operations({"layers_needed": ["roads"]},
                           {"disk_available_layers": [WINDOWS_PATH]})
    # body 是 JSON，user content 本身又是 JSON 字串——解兩層才是模型讀到的結構。
    content = json.loads(json.loads(seen["body"])["messages"][1]["content"])
    assert content["目前專案狀態"]["disk_available_layers"] == [WINDOWS_PATH]
