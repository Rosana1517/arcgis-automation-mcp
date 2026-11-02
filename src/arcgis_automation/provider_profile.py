# -*- coding: utf-8 -*-
"""SPEC v2.5 §40 Provider / Model Capability Profile。

記錄每個 provider×model 的能力與**驗證出處**，讓 §41 Portable Agent Baseline
與 provider 層能依事實（而非假設）決定「這個模型能不能用 function calling」。

為什麼能力用三態（`Capability`）而不是 bool：PROVIDER_MODEL_CAPABILITY_MATRIX.md
的實況是 `PARTIAL` 與 `UNKNOWN` 並存——把「沒驗過」和「驗過且不支援」壓成同一個
False，等於把未知偽裝成已知。SPEC §49/§40 的證據紀律要求兩者分開。

為什麼有 `model_digest` 與 `verified_at`：模型會被供應商**靜默換版**（同一個
`model` 字串背後換了權重），舊的能力驗證就失效了。digest 綁住「驗的是哪一版」，
verified_at 綁住「什麼時候驗的」；缺任一就不能宣稱 verified（R2 三件套在 profile
層的落地）。`is_stale()` 預設 24h 對齊 AGENTS.md R4。

Local Only（§39 迴環端點）必須以 zero-outbound 證明——本模組只記 `local_only`
旗標與其判定來源（base_url），實際的 zero-outbound 測試屬 §62/§63，不在此偽裝。
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import tempfile
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any

from arcgis_automation.cloud_context_policy import is_local_endpoint

PROFILE_STORE_ENV = "ARCGIS_PROFILE_STORE"
_DEFAULT_STALE_HOURS = 24.0


class Capability(str, Enum):
    """能力三態；`str` 基底讓它直接 JSON 可序列化。"""

    UNKNOWN = "unknown"
    UNSUPPORTED = "unsupported"
    PARTIAL = "partial"
    SUPPORTED = "supported"


def compute_digest(model: str, version: str = "") -> str:
    """模型版本摘要：model 字串 + 任何已知版本資訊的 sha1 前 16 碼。

    version 可放供應商回報的 model id、build、或回應 header 的 fingerprint；
    供應商換版（同名不同權重）時只要 version 變，digest 就變，舊驗證自動失配。
    """
    raw = ("%s\x00%s" % (model or "", version or "")).encode("utf-8")
    return hashlib.sha1(raw).hexdigest()[:16]


_CAP_FIELDS = ("tool_calling", "structured_output", "streaming", "parallel_tool_calls")


@dataclass(frozen=True)
class ProviderModelProfile:
    """§40 的一筆 profile。能力預設 UNKNOWN、未驗證（verified_at 空）。"""

    provider: str
    model: str
    model_digest: str = ""
    tool_calling: Capability = Capability.UNKNOWN
    structured_output: Capability = Capability.UNKNOWN
    streaming: Capability = Capability.UNKNOWN
    parallel_tool_calls: Capability = Capability.UNKNOWN
    context_limit: int = 0            # tokens；0＝未知
    local_only: bool = False
    verified_at: str = ""             # ISO8601 UTC；空＝從未驗證
    eval_dataset_version: str = ""

    def key(self) -> str:
        return "%s::%s" % (self.provider, self.model)

    def is_verified(self) -> bool:
        """三件套齊備才算 verified：有時間、有 digest、有 eval 資料集版本。"""
        return bool(self.verified_at and self.model_digest and self.eval_dataset_version)

    def is_stale(self, max_age_hours: float = _DEFAULT_STALE_HOURS,
                 now: datetime | None = None) -> bool:
        """未驗證恆 stale；驗證時間超過視窗也 stale（R4）。"""
        if not self.is_verified():
            return True
        try:
            stamp = datetime.fromisoformat(self.verified_at)
        except (TypeError, ValueError):
            return True
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=timezone.utc)
        current = now or datetime.now(timezone.utc)
        return (current - stamp).total_seconds() > max_age_hours * 3600.0

    def matches_digest(self, current_digest: str) -> bool:
        """目前模型版本是否就是當初驗的那一版；不符代表 profile 已失效。"""
        return bool(self.model_digest) and self.model_digest == current_digest

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        for name in _CAP_FIELDS:
            data[name] = Capability(data[name]).value
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ProviderModelProfile":
        kwargs: dict[str, Any] = {"provider": str(data.get("provider", "")),
                                  "model": str(data.get("model", ""))}
        for name in _CAP_FIELDS:
            kwargs[name] = _coerce_capability(data.get(name))
        kwargs["model_digest"] = str(data.get("model_digest", "") or "")
        kwargs["context_limit"] = int(data.get("context_limit", 0) or 0)
        kwargs["local_only"] = bool(data.get("local_only", False))
        kwargs["verified_at"] = str(data.get("verified_at", "") or "")
        kwargs["eval_dataset_version"] = str(data.get("eval_dataset_version", "") or "")
        return cls(**kwargs)


def _coerce_capability(value: Any) -> Capability:
    try:
        return Capability(str(value))
    except ValueError:
        return Capability.UNKNOWN


def profile_for_endpoint(provider: str, model: str, base_url: str,
                         **capabilities: Any) -> ProviderModelProfile:
    """從端點建 profile：`local_only` 由 §39 的迴環判定得出，不靠人工填。"""
    return ProviderModelProfile(
        provider=provider, model=model,
        local_only=is_local_endpoint(base_url),
        **capabilities)


def default_store_path() -> Path:
    override = os.environ.get(PROFILE_STORE_ENV, "").strip()
    if override:
        return Path(override)
    base = os.environ.get("LOCALAPPDATA", "").strip() or str(Path.home())
    return Path(base) / "ArcGISAutomation" / "provider_profiles.json"


class ProviderProfileStore:
    """JSON 持久化的 profile 登記簿；鍵＝`provider::model`。"""

    def __init__(self, path: Path | None = None) -> None:
        self._path = path or default_store_path()

    @property
    def path(self) -> Path:
        return self._path

    def _load(self) -> dict[str, dict[str, Any]]:
        try:
            with open(self._path, encoding="utf-8") as stream:
                data = json.load(stream)
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def get(self, provider: str, model: str) -> ProviderModelProfile | None:
        raw = self._load().get("%s::%s" % (provider, model))
        return ProviderModelProfile.from_dict(raw) if isinstance(raw, dict) else None

    def all(self) -> list[ProviderModelProfile]:
        return [ProviderModelProfile.from_dict(v) for v in self._load().values()
                if isinstance(v, dict)]

    def upsert(self, profile: ProviderModelProfile) -> None:
        data = self._load()
        data[profile.key()] = profile.to_dict()
        self._write(data)

    def record_verification(self, profile: ProviderModelProfile, *,
                            eval_dataset_version: str, model_digest: str = "",
                            now: datetime | None = None) -> ProviderModelProfile:
        """蓋上驗證三件套（時間＋digest＋eval 版本），回傳已驗證的新 profile。

        digest 留空時用 `compute_digest(model)`——至少綁住模型名，比完全不綁好。
        """
        stamp = (now or datetime.now(timezone.utc)).isoformat()
        verified = replace(profile,
                           verified_at=stamp,
                           model_digest=model_digest or profile.model_digest
                           or compute_digest(profile.model),
                           eval_dataset_version=eval_dataset_version)
        self.upsert(verified)
        return verified

    def _write(self, data: dict[str, Any]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=str(self._path.parent), suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(data, stream, ensure_ascii=False, indent=2)
            os.replace(tmp, str(self._path))
        except BaseException:
            with contextlib.suppress(OSError):
                os.unlink(tmp)
            raise


__all__ = ["Capability", "PROFILE_STORE_ENV", "ProviderModelProfile",
           "ProviderProfileStore", "compute_digest", "default_store_path",
           "profile_for_endpoint"]
