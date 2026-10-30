# -*- coding: utf-8 -*-
"""橋接 HTTP 層的輸入健壯性（P3 FINDING-002／FINDING-003）。

兩件事都是「護欄擋不住、但會讓排障變不可能」的失敗模式：

- **格式錯誤一律 400**：`Content-Length` 非整數／body 非 JSON／非 UTF-8／
  `after` 非整數，修正前都是裸拋 ValueError，冒到 `handle_one_request` 的例外
  處理後伺服器直接關連線——客戶端只看到 RST（Windows 上 WinError 10054），
  分不清是「我送錯」還是「護欄擋下」。
- **閒置連線不得永久占用執行緒**：每個請求一條執行緒，沒有 socket 逾時就永遠
  不回收；半開連線累積起來會把橋接拖死。

用真的 HTTP 打真的服務（`live_server` 夾具在 `tests/conftest.py`）。
"""
from __future__ import annotations

import json
import socket
import time
import urllib.error
import urllib.request

import pytest

import http_api


def _get(base, path):
    req = urllib.request.Request(base + path, method="GET")
    req.add_header("Host", base.split("//")[1])
    return urllib.request.urlopen(req, timeout=30)


def _post_raw(base, body: bytes):
    """刻意送不合法的 body：urllib 會自動算好 Content-Length。"""
    req = urllib.request.Request(base + "/api/plan", data=body, method="POST")
    req.add_header("Host", base.split("//")[1])
    req.add_header("X-ArcGIS-Bridge", "1")
    req.add_header("Content-Type", "application/json")
    return req


class TestMalformedInput:
    def test_malformed_json_body_is_400(self, live_server):
        base, _bridge = live_server
        with pytest.raises(urllib.error.HTTPError) as excinfo:
            urllib.request.urlopen(_post_raw(base, b"{not json"), timeout=30)
        assert excinfo.value.code == 400
        assert "invalid JSON" in excinfo.value.read().decode("utf-8")

    def test_non_utf8_body_is_400(self, live_server):
        base, _bridge = live_server
        with pytest.raises(urllib.error.HTTPError) as excinfo:
            urllib.request.urlopen(_post_raw(base, b'{"a":"\xff"}'), timeout=30)
        assert excinfo.value.code == 400

    def test_non_integer_after_is_400(self, live_server):
        base, _bridge = live_server
        with pytest.raises(urllib.error.HTTPError) as excinfo:
            _get(base, "/api/runs/whatever/events?after=abc")
        assert excinfo.value.code == 400

    def test_numeric_after_still_returns_200(self, live_server):
        """不得因為加了 400 就把合法請求一起擋掉（未知 run 回空事件流）。"""
        base, _bridge = live_server
        with _get(base, "/api/runs/no-such-run/events?after=3") as resp:
            assert resp.status == 200
            assert json.loads(resp.read().decode("utf-8"))["events"] == []


class TestConnectionTimeout:
    def test_idle_connection_is_closed(self, live_server, monkeypatch):
        """送半個請求後不再說話，伺服器必須自己收線。

        `Handler.timeout` 在每個連線的 `setup()` 才讀取，改類別屬性對已啟動的
        伺服器立即生效，因此測試把 30s 縮到 0.5s（不必真的等 30 秒）。
        """
        base, _bridge = live_server
        port = int(base.rsplit(":", 1)[1])
        monkeypatch.setattr(http_api.Handler, "timeout", 0.5)
        sock = socket.create_connection(("127.0.0.1", port), timeout=10)
        try:
            started = time.time()
            # 請求行完整、標頭永不結束：伺服器卡在 readline，只能靠 socket 逾時收線。
            sock.sendall(b"GET /api/environment HTTP/1.1\r\n")
            sock.settimeout(10)
            try:
                data = sock.recv(1024)
            except (ConnectionResetError, socket.timeout):
                data = b""
            elapsed = time.time() - started
        finally:
            sock.close()
        assert data == b"", "逾時後伺服器必須關閉連線（不得繼續掛著等）"
        assert elapsed < 5, "連線應在 timeout 附近關閉，實得 %.1fs" % elapsed
