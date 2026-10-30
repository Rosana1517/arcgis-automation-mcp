# -*- coding: utf-8 -*-
"""橋接 HTTP 層的位元組進出：請求體讀取／丟棄、JSON 回應。

自 `http_api.py` 拆出（單檔 300 行上限，見 ARCH.md 第 11 節）。這裡只做位元組
進出，不含路由、不含業務邏輯；`Handler` 以 mixin 繼承取用，因此 `Handler._send_json`
等名稱對外仍然存在，既有呼叫端與測試不受影響。

**例外契約（P3 FINDING-002）**：`_read_json` 對「Content-Length 不是整數」
丟 TypeError／ValueError，對「body 不是合法 JSON 或不是 UTF-8」丟 ValueError。
呼叫端（`do_POST`）必須把它轉成 400——原本裸拋會冒到
`handle_one_request` 的例外處理，伺服器直接關連線，客戶端只看到 RST
（Windows 上是 WinError 10054），排障時無法分辨「格式錯」還是「護欄擋下」。
"""
from __future__ import annotations

import json


class JsonBodyMixin:
    """請求體讀寫。宿主類別必須是 `BaseHTTPRequestHandler` 的子類。"""

    # 拒絕請求前最多丟棄這麼多請求體（8MB）。超過代表客戶端在送大檔，為一個
    # 必被拒絕的請求燒 IO 不划算，直接關連線。
    _DRAIN_LIMIT_BYTES = 8 * 1024 * 1024

    def _drain_body(self) -> None:
        """讀掉並丟棄請求體，讓 4xx 穩定送達（獨立審查 B-2）。

        RFC 7230 §6.6：伺服器在讀完 body 前就回 4xx 並關連線，客戶端可能收到
        RST 而非回應（Windows 上 WinError 10054）。護欄的語義是「不處理這個
        請求」，不是「不讀這些位元組」——丟棄既維持 fail-closed（不解析、不
        執行），也讓客戶端穩定看到 403/413。原本 413/403 各有約 1/8 機率被
        重置，在 pre-commit 閘門上表現為 flaky。
        """
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except (TypeError, ValueError):
            return
        remaining = min(length, self._DRAIN_LIMIT_BYTES)
        while remaining > 0:
            try:
                chunk = self.rfile.read(min(65536, remaining))
            except OSError:
                return
            if not chunk:
                return
            remaining -= len(chunk)

    def _send_json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict:
        """讀請求體並解析 JSON；格式不合法時拋例外，由呼叫端轉 400。

        **前置條件**：呼叫端必須先跑過 `_guard_request(post=True)`——1MB 上限
        是那裡的責任，本方法只信任 `Content-Length` 指出的長度照讀。新增端點時
        若在護欄之前呼叫，等於開了一條無上限的讀取路徑。
        """
        length = int(self.headers.get("Content-Length") or 0)
        if length == 0:
            return {}
        return json.loads(self.rfile.read(length).decode("utf-8") or "{}")
