# -*- coding: utf-8 -*-
"""工作流 API 層安全測試。

針對 workflow_server.py 的 REST 端點進行安全審視：
  - 路徑穿越（path traversal）：workflow_id 含 ../ 時不應存取預期目錄外檔案
  - JSON 注入：惡意 payload 不會被當成程式碼執行
  - 資訊洩漏：錯誤訊息不洩露伺服器內部路徑
  - 輸入邊界：超大 payload、非 JSON body、缺欄位時的行為
"""
from __future__ import annotations

import json

import pytest

# 在匯入 app 之前，必須先注入 sys.path 以讓 src/ 可被找到
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from workflow_server import app  # noqa: E402


@pytest.fixture
def client():
    app.config["TESTING"] = True
    with app.test_client() as c:
        yield c


# ── 路徑穿越（path traversal） ───────────────────────────────────────────────

class TestPathTraversal:
    """workflow_id 含 ../ 時，不應讀取或刪除預期目錄外的檔案。"""

    def test_load_workflow_with_dotdot(self, client):
        """URL 路徑中含 ../ 時，Flask 會進行路徑規範化，store.load() 不應讀取預期目錄外檔案。"""
        resp = client.get("/api/workflow/load/../../etc/passwd")
        # Flask 會規範化路徑，可能回傳 404 HTML 或 JSON
        assert resp.status_code == 404
        # 不應洩露內部路徑資訊
        body_str = resp.data.decode()
        assert "C:\\" not in body_str
        assert str(Path(__file__).parent.parent) not in body_str

    def test_delete_workflow_with_dotdot(self, client):
        resp = client.delete("/api/workflow/delete/../..%2Fetc%2Fpasswd")
        # URL 編碼問題，可能回傳 404 或 405
        assert resp.status_code in (404, 405)

    def test_load_nonexistent_id_does_not_leak_path(self, client):
        resp = client.get("/api/workflow/load/do-not-exist-at-all-xyz")
        assert resp.status_code == 404
        body = json.loads(resp.data)
        body_str = json.dumps(body)
        # 錯誤訊息中不應出現絕對路徑
        assert "C:\\" not in body_str
        assert str(Path(__file__).parent.parent) not in body_str


# ── JSON 注入與 malformed input ─────────────────────────────────────────────

class TestJSONInjection:
    """惡意或異常的 JSON payload 不應導致程式崩潰或資料損毀。"""

    def test_save_workflow_missing_workflow_key(self, client):
        resp = client.post("/api/workflow/save",
                           data="{}", content_type="application/json")
        # 工作流資料不完整，回傳 400
        assert resp.status_code == 400
        body = json.loads(resp.data)
        assert "ok" in body

    def test_save_workflow_invalid_json(self, client):
        resp = client.post("/api/workflow/save", data="not json at all",
                           content_type="application/json")
        # Flask 遇到無效 JSON 時回傳 400
        assert resp.status_code == 400

    def test_save_workflow_json_null_body_no_500(self, client):
        """2026-09-20 抓到：request.json 對合法 JSON 值 null 會回傳 Python
        None，後續 data.get(...) 對 NoneType 呼叫直接 AttributeError → 500。
        四個端點（save/validate/run/run-node）都曾有這個洞。"""
        resp = client.post("/api/workflow/save", data="null",
                           content_type="application/json")
        assert resp.status_code == 400

    def test_run_workflow_json_null_body_no_500(self, client):
        resp = client.post("/api/workflow/run", data="null",
                           content_type="application/json")
        assert resp.status_code == 400

    def test_run_node_json_null_body_no_500(self, client):
        resp = client.post("/api/workflow/run-node", data="null",
                           content_type="application/json")
        assert resp.status_code == 400

    def test_validate_workflow_json_null_body_no_500(self, client):
        resp = client.post("/api/workflow/validate", data="null",
                           content_type="application/json")
        assert resp.status_code == 400

    def test_validate_workflow_empty_body(self, client):
        resp = client.post("/api/workflow/validate", data="{}",
                           content_type="application/json")
        # 工作流資料不完整，回傳 400
        assert resp.status_code == 400
        body = json.loads(resp.data)
        assert "ok" in body

    def test_run_workflow_missing_project_path(self, client):
        wf = {"id": "x", "name": "x", "nodes": [], "edges": []}
        resp = client.post("/api/workflow/run",
                           data=json.dumps({"workflow": wf}),
                           content_type="application/json")
        assert resp.status_code == 400
        body = json.loads(resp.data)
        assert "project_path" in body.get("error", "").lower() or "缺少" in body.get("error", "")

    def test_run_workflow_large_payload(self, client):
        """超大 payload 不應讓伺服器當機。"""
        wf = {"id": "big", "name": "big",
              "nodes": [{"id": f"n{i}", "type": "add_layer", "label": "",
                         "params": {}, "position": {"x": 0, "y": i}} for i in range(500)],
              "edges": [{"id": f"e{i}", "source": f"n{i}", "target": f"n{i+1}"} for i in range(499)],
              }
        resp = client.post("/api/workflow/run",
                           data=json.dumps({"workflow": wf, "project_path": "C:\\test.mxd"}),
                           content_type="application/json")
        assert resp.status_code == 200
        body = json.loads(resp.data)
        assert "ok" in body or "success" in body


# ── 資訊洩漏 ─────────────────────────────────────────────────────────────────

class TestInfoLeakage:
    """錯誤回應不應洩露伺服器內部路徑、座標系統或檔案結構。"""

    def test_run_node_missing_project_path_no_leak(self, client):
        node = {"id": "n1", "type": "buffer", "label": "", "params": {}}
        resp = client.post("/api/workflow/run-node",
                           data=json.dumps({"node": node}),
                           content_type="application/json")
        assert resp.status_code == 400
        body = json.loads(resp.data)
        body_str = json.dumps(body)
        assert "C:\\" not in body_str
        assert ".mxd" not in body_str
        assert str(Path(__file__).parent) not in body_str

    def test_run_workflow_dag_cycle_no_stack_trace(self, client):
        wf = {
            "id": "cycle", "name": "cycle",
            "nodes": [
                {"id": "a", "type": "add_layer", "label": "", "params": {}, "position": {"x": 0, "y": 0}},
                {"id": "b", "type": "buffer", "label": "", "params": {}, "position": {"x": 0, "y": 100}},
            ],
            "edges": [
                {"id": "e1", "source": "b", "target": "a"},
                {"id": "e2", "source": "a", "target": "b"},
            ],
        }
        resp = client.post("/api/workflow/run",
                           data=json.dumps({"workflow": wf, "project_path": "C:\\test.mxd"}),
                           content_type="application/json")
        assert resp.status_code == 200
        body_str = resp.data.decode()
        # 不應出現 Python traceback
        assert "Traceback" not in body_str
        assert "File \"C:" not in body_str


# ── 非 JSON 請求 ─────────────────────────────────────────────────────────────

class TestNonJSONRequests:
    def test_save_without_content_type(self, client):
        resp = client.post("/api/workflow/save", data="{}")
        # Flask 若無法解析內容類型，會回傳 400 或 415
        assert resp.status_code in (400, 415, 200)

    def test_list_workflows_get_only(self, client):
        resp = client.get("/api/workflow/list")
        assert resp.status_code == 200
        body = json.loads(resp.data)
        assert body.get("ok") is True


# ── workflow_validation agent 透過 API 執行 ─────────────────────────────────

class TestWorkflowValidationAPI:
    """驗證 workflow_validation 節點可透過 /api/workflow/run 執行。"""

    def _make_wf_with_validation(self):
        return {
            "id": "with_validation",
            "name": "With Validation",
            "nodes": [
                {"id": "n_review", "type": "workflow_validation", "label": "驗證",
                 "params": {"workflow_json": '{"id":"x","nodes":[],"edges":[]}'},
                 "position": {"x": 0, "y": 0}},
            ],
            "edges": [],
        }

    def test_run_node_workflow_validation_exists(self, client):
        wf = self._make_wf_with_validation()
        resp = client.post("/api/workflow/run",
                           data=json.dumps({"workflow": wf, "project_path": "C:\\test.mxd"}),
                           content_type="application/json")
        assert resp.status_code == 200
        body = json.loads(resp.data)
        # 不應崩潰；即使 LLM 失敗也不應回傳 500
        assert "steps" in body or "success" in body


# ── 靜態檔案伺服範圍 ──────────────────────────────────────────────────────────

class TestStaticFileExposure:
    """2026-09-20 code review 抓到：static_folder="."（整個專案根目錄）曾讓
    /.env、/src/arcgis_automation/licensing.py 這類路徑直接 200 洩漏內容，
    且完全不受 _token_required 保護。已改成 index() 明確只服務
    workflow_editor.html 這一個檔案，這裡鎖住修正後的行為，防止未來重構
    （例如又為了「順手」加回 static_folder）不小心踩回同一個洞。
    """

    def test_index_still_serves_editor_page(self, client):
        resp = client.get("/")
        assert resp.status_code == 200

    def test_env_file_not_served(self, client):
        resp = client.get("/.env")
        assert resp.status_code == 404

    def test_license_key_not_served(self, client):
        resp = client.get("/license.key.example")
        assert resp.status_code == 404

    def test_source_code_not_served(self, client):
        resp = client.get("/src/arcgis_automation/licensing.py")
        assert resp.status_code == 404

    def test_internal_docs_not_served(self, client):
        for path in ("/project_state.md", "/ARCH.md", "/PRD.md"):
            resp = client.get(path)
            assert resp.status_code == 404, f"{path} 不應被靜態路由伺服"


class TestSavePathTraversal:
    """workflow.id 帶路徑穿越字元時，/api/workflow/save 應拒絕，不寫出檔案。"""

    def test_save_with_dotdot_id_returns_400(self, client):
        wf = {"id": "../../escaped", "name": "evil", "nodes": [], "edges": []}
        resp = client.post("/api/workflow/save",
                           data=json.dumps({"workflow": wf}),
                           content_type="application/json")
        assert resp.status_code == 400


# ── A5 的 Token fail-closed 測試已拆到 test_workflow_server_token.py ─────────
# （同一份 class 放兩個檔案會重複蒐集；原檔加上它超過 300 行上限）
