# -*- coding: utf-8 -*-
"""A5 專屬測試：workflow_server 的 API Token 失敗即拒（fail-closed）。

2026-10-20 商業化 A5 從 test_workflow_api_security.py 拆出來——原檔加上這個
class 後來到 324 行，超過 tests/test_file_size_limit.py 的 300 行硬上限。
斷言內容原封不動，只換檔案；通用的 HTTP 安全測試仍留在原檔。
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

# 在匯入 app 之前，必須先注入 sys.path 以讓 src/ 可被找到
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import workflow_server  # noqa: E402
from workflow_server import app  # noqa: E402


@pytest.fixture
def client():
    app.config["TESTING"] = True
    with app.test_client() as c:
        yield c


# ── A5：Token 未設定時不再一律放行 ────────────────────────────────────────────
class TestTokenFailClosed:
    """商業化 A5：ARCGIS_API_TOKEN 未設定時，不得讓任何來源直接打 API。

    修好前的行為是 `if not _REQUIRED_TOKEN: return f(...)`——沒設 token 就
    完全沒有認證，配上 --host 0.0.0.0 就是把 API 對外敞開。現在：
      未設 token → 只信本機迴環（開發可用），非迴環一律 503；
      有設 token → 缺／錯 header 一律 401；
      非迴環 host 又沒設 token → main() 直接拒絕啟動。
    """

    BUILTINS = "/api/workflow/builtins"

    def test_no_token_allows_loopback_dev_use(self, client, monkeypatch):
        """沒設 token 時本機迴環仍可用——否則本機開發完全無法跑。"""
        monkeypatch.setattr(workflow_server, "_REQUIRED_TOKEN", "")
        resp = client.get(self.BUILTINS)  # test_client 預設就是 127.0.0.1
        assert resp.status_code == 200
        assert resp.get_json()["ok"] is True

    def test_no_token_rejects_non_loopback_with_503(self, client, monkeypatch):
        """同樣沒設 token，但來源不是迴環 → 503（不是 401：那是「token 錯了」）。"""
        monkeypatch.setattr(workflow_server, "_REQUIRED_TOKEN", "")
        resp = client.get(self.BUILTINS,
                          environ_base={"REMOTE_ADDR": "10.0.0.5"})
        assert resp.status_code == 503
        assert "ARCGIS_API_TOKEN" in resp.get_json()["error"]

    def test_token_set_rejects_missing_header(self, client, monkeypatch):
        monkeypatch.setattr(workflow_server, "_REQUIRED_TOKEN", "s3cret")
        assert client.get(self.BUILTINS).status_code == 401

    def test_token_set_rejects_wrong_token(self, client, monkeypatch):
        monkeypatch.setattr(workflow_server, "_REQUIRED_TOKEN", "s3cret")
        resp = client.get(self.BUILTINS, headers={"X-API-Token": "wrong"})
        assert resp.status_code == 401

    def test_token_set_accepts_correct_token(self, client, monkeypatch):
        monkeypatch.setattr(workflow_server, "_REQUIRED_TOKEN", "s3cret")
        resp = client.get(self.BUILTINS, headers={"X-API-Token": "s3cret"})
        assert resp.status_code == 200

    @pytest.mark.parametrize("addr,expected", [
        ("127.0.0.1", True), ("::1", True), ("::ffff:127.0.0.1", True),
        ("localhost", True), ("10.0.0.5", False), ("0.0.0.0", False),
        ("", False), (None, False),
    ])
    def test_is_loopback(self, addr, expected):
        assert workflow_server._is_loopback(addr) is expected

    def test_main_refuses_non_loopback_bind_without_token(self, monkeypatch):
        """非迴環 host 又沒設 token → 啟動階段就拒絕，不等 listen 之後再說。"""
        monkeypatch.setattr(workflow_server, "_REQUIRED_TOKEN", "")
        monkeypatch.setattr("sys.argv", ["workflow_server.py", "--host", "0.0.0.0"])
        with pytest.raises(SystemExit) as exc:
            workflow_server.main()
        assert "迴環" in str(exc.value)

    def test_main_allows_non_loopback_when_token_present(self, monkeypatch):
        """有設 token 時非迴環 listen 是允許的（那就是 API 的設計用途）。"""
        monkeypatch.setattr(workflow_server, "_REQUIRED_TOKEN", "s3cret")
        monkeypatch.setattr("sys.argv", ["workflow_server.py", "--host", "0.0.0.0"])
        monkeypatch.setattr(workflow_server.app, "run", lambda **kw: None)
        workflow_server.main()  # 不拋異常即通過
