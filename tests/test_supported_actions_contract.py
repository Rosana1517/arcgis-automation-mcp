# -*- coding: utf-8 -*-
"""action 清單的三方契約：Legacy adapter、Pro adapter、plan_operations prompt。

2026-09-01 review 抓到：Legacy 支援 13 個 action、Pro 只支援 7 個，但 prompt
一律告訴 LLM「以下十三種」，結果在 ArcGIS Pro 上規劃出的緩衝區／版面元素步驟
會被 adapter 直接拒絕。修法是讓 read_state() 回報本機引擎的 supported_actions，
prompt 改成以那份清單為準——這幾個測試把三邊綁在一起，避免又漂移開。
"""
from __future__ import annotations

import pytest

from arcgis_automation.adapters.arcpy_legacy_adapter import (
    _SUPPORTED_ACTIONS as LEGACY_ACTIONS,
)
from arcgis_automation.adapters.arcpy_pro_adapter import _SUPPORTED_ACTIONS as PRO_ACTIONS
from arcgis_automation.llm_clients.openai_compatible_client import _PLAN_SYSTEM_PROMPT

_ALL_ACTIONS = LEGACY_ACTIONS | PRO_ACTIONS


@pytest.mark.parametrize("action", sorted(_ALL_ACTIONS))
def test_prompt_documents_every_supported_action(action):
    """任何一個 adapter 做得到的 action，prompt 都要說明它需要哪些欄位。"""
    assert action in _PLAN_SYSTEM_PROMPT, (
        f"action '{action}' 沒有出現在 plan_operations 的 prompt 裡，"
        "LLM 不會知道怎麼產生它的 change_spec"
    )


def test_prompt_does_not_hardcode_an_action_count():
    """prompt 不能再寫死「以下十三種」——實際數量依引擎而異，寫死必然會過期。"""
    for phrase in ("十三種", "十三個", "13 種"):
        assert phrase not in _PLAN_SYSTEM_PROMPT


def test_prompt_tells_the_model_to_use_supported_actions_from_state():
    assert "supported_actions" in _PLAN_SYSTEM_PROMPT


def test_pro_is_a_subset_of_legacy_except_nothing_unexpected():
    """Pro 少掉的只該是 arcpy.mapping 專屬的版面元素 action。"""
    assert LEGACY_ACTIONS - PRO_ACTIONS == {
        "set_legend", "set_north_arrow", "set_scale_bar",
    }
    assert PRO_ACTIONS - LEGACY_ACTIONS == set()


def test_read_state_reports_supported_actions_on_both_adapters():
    """GUI 與 prompt 都靠 read_state() 拿到這份清單，兩個 adapter 都得回報。"""
    import inspect

    from arcgis_automation.adapters import arcpy_legacy_adapter, arcpy_pro_adapter

    for module, cls_name in ((arcpy_legacy_adapter, "ArcMapLegacyAdapter"),
                             (arcpy_pro_adapter, "ArcPyProAdapter")):
        source = inspect.getsource(getattr(module, cls_name).read_state)
        assert '"supported_actions"' in source, cls_name
