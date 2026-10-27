# -*- coding: utf-8 -*-
"""橋接編排器的引擎診斷（獨立審查 B-5）。

`pending` 是「每個編排器實例自己的記憶體字典」，所以 plan 在 A 引擎、execute
指 B 引擎時，submit 只會說「preview_digest does not match any pending preview」
——使用者被導去查 digest，真因是引擎不一致。

這裡用兩個替身編排器驗證 `ToolRouter.submit` 的診斷：命中另一引擎時訊息指向
引擎，誰都沒持有時維持原訊息（**仍然拒絕**，fail-closed 不變）。
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "gui-redesign" / "bridge"))
sys.path.insert(0, str(REPO / "src"))


class _StubOrch:
    """只實作 router 診斷需要的兩個方法（不碰 registry／runtime）。"""

    def __init__(self, pending=()):
        self._pending = set(pending)

    def has_pending(self, digest: str) -> bool:
        return digest in self._pending

    def submit(self, arguments, approved_by, preview_digest):
        from arcgis_automation.execution_service import ExecutionValidationError
        if preview_digest not in self._pending:
            raise ExecutionValidationError(
                "preview_digest does not match any pending preview")
        return {"run_id": "stub", "plan": None}


def _router(qgis_pending=()):
    from tool_router import ToolRouter
    return ToolRouter(":memory:", primary=_StubOrch(),
                      qgis_builder=lambda **kw: _StubOrch(qgis_pending))


def test_engine_mismatch_reports_engine_not_digest():
    """pending 在 qgis、execute 指定 arcmap → 訊息必須說引擎，不是 digest。

    qgis 編排器是惰性建立的，所以要先 get() 一次——真實流程裡 plan 就會建。
    """
    from arcgis_automation.execution_service import ExecutionValidationError

    router = _router(qgis_pending={"digest-q"})
    router.get("buffer", "qgis")          # 模擬 plan 已建立 qgis 編排器
    with pytest.raises(ExecutionValidationError) as ei:
        router.submit("arcmap", "buffer", {}, "qa", "digest-q")
    msg = str(ei.value)
    assert "引擎與預覽不一致" in msg, msg
    assert "qgis" in msg and "arcmap" in msg, msg


def test_unknown_digest_keeps_original_message():
    """沒有任何引擎持有 → 維持原訊息（仍拒絕，只是不把人導去查 digest）。"""
    from arcgis_automation.execution_service import ExecutionValidationError

    router = _router()
    with pytest.raises(ExecutionValidationError) as ei:
        router.submit("arcmap", "buffer", {}, "qa", "nope")
    assert "does not match any pending preview" in str(ei.value)


def test_same_engine_pending_still_submits():
    """同一引擎持有 → 正常放行（診斷不得把正常路徑也擋掉）。"""
    router = _router(qgis_pending={"digest-q"})
    router.get("buffer", "qgis")
    result = router.submit("qgis", "buffer", {}, "qa", "digest-q")
    assert result["run_id"] == "stub"
