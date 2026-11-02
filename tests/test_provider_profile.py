# -*- coding: utf-8 -*-
"""SPEC v2.5 §40 Provider / Model Capability Profile 測試。

核心驗收：`is_verified()` 必須**三件套齊備**（verified_at + model_digest +
eval_dataset_version）才為真——把任一件拿掉就該判未驗證。這防止「填了個時間
就當驗過」的假證據（R2 在 profile 層的落地）。
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from arcgis_automation.provider_profile import (
    Capability,
    ProviderModelProfile,
    ProviderProfileStore,
    compute_digest,
    profile_for_endpoint,
)


def test_capability_is_tristate_not_bool():
    """UNKNOWN 與 UNSUPPORTED 必須分得開——沒驗過不等於不支援。"""
    assert Capability.UNKNOWN != Capability.UNSUPPORTED
    p = ProviderModelProfile(provider="openai", model="x")
    assert p.tool_calling is Capability.UNKNOWN          # 預設是未知，不是 False


def test_dict_round_trip_preserves_capabilities():
    p = ProviderModelProfile(provider="openai", model="x",
                             tool_calling=Capability.SUPPORTED,
                             structured_output=Capability.PARTIAL,
                             context_limit=128000)
    back = ProviderModelProfile.from_dict(p.to_dict())
    assert back == p
    assert back.to_dict()["tool_calling"] == "supported"   # JSON 友善的字串值


def test_digest_changes_when_version_changes():
    """同名模型換版（version 變）→ digest 變 → 舊驗證失配。"""
    d1 = compute_digest("agnes", "2026-10-01")
    d2 = compute_digest("agnes", "2026-11-01")
    assert d1 != d2
    p = ProviderModelProfile(provider="x", model="agnes", model_digest=d1)
    assert p.matches_digest(d1)
    assert not p.matches_digest(d2)


def test_is_verified_requires_all_three_pieces():
    base = ProviderModelProfile(provider="x", model="m")
    assert not base.is_verified()                                   # 全缺
    assert not ProviderModelProfile(provider="x", model="m",
                                    verified_at="2026-11-02T00:00:00+00:00").is_verified()
    assert not ProviderModelProfile(provider="x", model="m",
                                    verified_at="2026-11-02T00:00:00+00:00",
                                    model_digest="abc").is_verified()  # 缺 eval 版本
    full = ProviderModelProfile(provider="x", model="m",
                                verified_at="2026-11-02T00:00:00+00:00",
                                model_digest="abc", eval_dataset_version="golden-v1")
    assert full.is_verified()


def test_unverified_is_always_stale():
    assert ProviderModelProfile(provider="x", model="m").is_stale()


def test_verified_goes_stale_after_window():
    now = datetime(2026, 11, 2, 12, 0, tzinfo=timezone.utc)
    fresh = ProviderModelProfile(provider="x", model="m",
                                 verified_at=(now - timedelta(hours=1)).isoformat(),
                                 model_digest="abc", eval_dataset_version="v1")
    stale = ProviderModelProfile(provider="x", model="m",
                                 verified_at=(now - timedelta(hours=48)).isoformat(),
                                 model_digest="abc", eval_dataset_version="v1")
    assert not fresh.is_stale(now=now)
    assert stale.is_stale(now=now)


def test_local_only_derived_from_loopback_endpoint():
    """Local Only 由 §39 迴環判定得出，不靠人工填。"""
    local = profile_for_endpoint("ollama", "llama3", "http://127.0.0.1:11434/v1")
    cloud = profile_for_endpoint("agnes", "flash", "https://api.example.com/v1")
    assert local.local_only is True
    assert cloud.local_only is False


def test_store_upsert_get_and_persist(tmp_path):
    store = ProviderProfileStore(tmp_path / "profiles.json")
    assert store.get("openai", "x") is None
    store.upsert(ProviderModelProfile(provider="openai", model="x",
                                      tool_calling=Capability.SUPPORTED))
    # 以新 store 實例重讀，證明真的落碟（不是記憶體狀態）。
    reopened = ProviderProfileStore(tmp_path / "profiles.json")
    got = reopened.get("openai", "x")
    assert got is not None and got.tool_calling is Capability.SUPPORTED


def test_record_verification_stamps_three_pieces(tmp_path):
    store = ProviderProfileStore(tmp_path / "profiles.json")
    base = ProviderModelProfile(provider="openai", model="agnes")
    assert not base.is_verified()
    now = datetime(2026, 11, 2, 9, 0, tzinfo=timezone.utc)
    verified = store.record_verification(base, eval_dataset_version="golden-v1", now=now)
    assert verified.is_verified()
    assert verified.verified_at == now.isoformat()
    assert verified.model_digest        # 留空時至少用 compute_digest(model)
    assert store.get("openai", "agnes").is_verified()
