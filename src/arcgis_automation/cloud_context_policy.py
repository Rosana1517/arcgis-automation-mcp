# -*- coding: utf-8 -*-
"""SPEC v2.5 §39 Cloud AI Data Minimization：送雲端前的最小必要脈絡。

為什麼不是「把路徑遮掉」就好：`read_state` 的 `disk_available_layers` 是整台
機器的絕對路徑清單，而 prompt 明確要求 LLM「從中挑選相符的檔案路徑」。單純
遮罩會讓 LLM 無法回傳可執行路徑，功能直接壞掉。

所以路徑走**可逆 token 化**：送出去時 `C:\\Users\\Tong\\Desktop\\...\\roads.shp`
變成 `@p1:roads.shp`，LLM 看得到檔名（挑檔案需要）、看不到磁碟與使用者名；
回應再把 `@p1` 換回真實路徑。對 LLM 而言介面不變，對外流面而言少掉了整條
目錄結構。

Local Only（本機端點，例如 Ollama）不套用——資料沒有離開這台機器，遮了只是
讓模型變笨。判斷依據是 base_url 是否指向迴環位址。

已知殘留風險（刻意接受，不是遺漏）：`keep_filenames` 會把檔名原樣送出去，所以
檔名本身若含客戶名（`王先生_地籍圖.shp`）仍會外流。檔名是 LLM 挑選資產的唯一
依據，遮掉等於讓 add_layer 規劃不出東西來，所以選擇保留並在此記錄，而不是假裝
遮住了。
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

# 絕對路徑：磁碟機、UNC、Unix 三種形態。自由文字裡允許空白（GIS 路徑常見
# `C:\\Users\\Tong\\Desktop\\Project 2\\...`），所以只停在引號或換行。
_ABS_PATH_RE = re.compile(
    r"(?:[A-Za-z]:[\\/][^\"'\r\n]*)"
    r"|(?:\\\\[^\"'\r\n]+)"
    r"|(?:/(?:[^\"'\s/]+/)+[^\"'\s/]+)")
# 回應裡的 token：`@p3` 或 `@p3:roads.shp`；後面的檔名只是給人看的，還原時忽略。
_TOKEN_RE = re.compile(r"(@p\d+)(?::[^\"'\s,}\]]*)?")
_LOOPBACK_HOSTS = frozenset({"localhost", "127.0.0.1", "::1", "0.0.0.0"})
# 這些鍵的「值」整筆替換成固定佔位符——LLM 不需要知道客戶叫什麼。
_IDENTIFIER_KEYS = {
    "project_name": ("@project", "redact_project_names"),
    "customer": ("@customer", "redact_customer_identifiers"),
    "client": ("@customer", "redact_customer_identifiers"),
    "owner": ("@customer", "redact_customer_identifiers"),
}


@dataclass(frozen=True)
class CloudContextPolicy:
    """§39 的七個維度；預設值是「minimum necessary context」。

    `allow_metadata` / `allow_attribute_sampling` / `allow_geometry` 是**宣告**
    而不是開關：現行管線根本不送屬性值與幾何（`read_state` 只給圖層名、座標
    系統、資產路徑），所以 False 由「送出的內容本身」成立。這三個旗標沒有
    消費者，改它們不會改變行為——要變成真正的開關，得先有送屬性/幾何的程式碼。
    """

    allow_metadata: bool = True
    redact_paths: bool = True
    keep_filenames: bool = True
    allow_attribute_sampling: bool = False
    allow_geometry: bool = False
    redact_customer_identifiers: bool = True
    redact_project_names: bool = True


CLOUD_DEFAULT = CloudContextPolicy()
LOCAL_ONLY = CloudContextPolicy(
    redact_paths=False, redact_customer_identifiers=False, redact_project_names=False)


def is_local_endpoint(base_url: str) -> bool:
    """base_url 指向本機就是 Local Only——資料沒離開這台機器。"""
    try:
        host = (urlparse(base_url).hostname or "").lower()
    except ValueError:
        return False
    return host in _LOOPBACK_HOSTS


def policy_for_endpoint(base_url: str) -> CloudContextPolicy:
    return LOCAL_ONLY if is_local_endpoint(base_url) else CLOUD_DEFAULT


def _looks_like_path(value: str) -> bool:
    """整串就是一個路徑（而不是含路徑的句子）——這種要整筆換，不要切詞。"""
    text = value.strip()
    if not text or "\n" in text or "\r" in text:
        return False
    return bool(_ABS_PATH_RE.fullmatch(text))


def _is_data_url(value: str) -> bool:
    """內嵌二進位（`data:image/png;base64,…`）。

    這種字串裡滿是 `/`，硬套路徑正則會把圖片內容切碎，必須整串放過。但只認
    真正帶 `;base64,` 的 data URL——用「開頭是 `data:` 就放過」當條件，等於
    給任何字串留一個帶著真路徑穿過脫敏的後門。
    """
    return value.startswith("data:") and ";base64," in value[:128]


class PathRedactor:
    """一次請求一份：把路徑換成 token，回應再換回來。

    刻意不做成全域單例——每次請求的 token 對應表必須獨立，否則兩條並行請求
    會互相把對方的 token 還原成錯誤的路徑。
    """

    def __init__(self, policy: CloudContextPolicy = CLOUD_DEFAULT) -> None:
        self._policy = policy
        self._by_token: dict[str, str] = {}
        self._next = 0

    # ── 送出去 ────────────────────────────────────────────────────────────
    def _token_for(self, path: str) -> str:
        self._next += 1
        token = "@p%d" % self._next
        self._by_token[token] = path
        if not self._policy.keep_filenames:
            return token
        name = os.path.basename(path.replace("\\", "/").rstrip("/"))
        # 自由文字裡的匹配可能一路吃到行尾（含後面的中文說明），只取第一段
        # 當顯示名稱即可——token 本身才是還原依據。
        name = name.split()[0] if name else ""
        return "%s:%s" % (token, name) if name else token

    def redact_text(self, text: str) -> str:
        if not self._policy.redact_paths:
            return text
        return _ABS_PATH_RE.sub(lambda match: self._token_for(match.group(0)), text)

    def redact(self, value: Any) -> Any:
        """遞迴處理 dict／list／str；只動字串，結構原樣保留。"""
        if isinstance(value, str):
            if _is_data_url(value):
                return value
            if self._policy.redact_paths and _looks_like_path(value):
                return self._token_for(value)
            return self.redact_text(value)
        if isinstance(value, list):
            return [self.redact(item) for item in value]
        if isinstance(value, dict):
            return {key: self._redact_field(key, item) for key, item in value.items()}
        return value

    def _redact_field(self, key: str, value: Any) -> Any:
        rule = _IDENTIFIER_KEYS.get(key)
        if rule is not None and getattr(self._policy, rule[1]):
            return rule[0] if value else value
        return self.redact(value)

    # ── 收回來 ────────────────────────────────────────────────────────────
    def restore(self, value: Any) -> Any:
        if not self._by_token:
            return value
        if isinstance(value, str):
            return _TOKEN_RE.sub(
                lambda match: self._by_token.get(match.group(1), match.group(0)), value)
        if isinstance(value, list):
            return [self.restore(item) for item in value]
        if isinstance(value, dict):
            return {key: self.restore(item) for key, item in value.items()}
        return value


def minimize_for_cloud(value: Any, policy: CloudContextPolicy = CLOUD_DEFAULT) -> Any:
    """只要脫敏結果、不需要還原時用這個（例如寫 log 前的淨化）。"""
    return PathRedactor(policy).redact(value)


__all__ = ["CLOUD_DEFAULT", "LOCAL_ONLY", "CloudContextPolicy", "PathRedactor",
           "is_local_endpoint", "minimize_for_cloud", "policy_for_endpoint"]
