# -*- coding: utf-8 -*-
"""plan 的參數覆寫：把前端的「進階參數」併進預設任務。

為什麼需要這個模組：橋接**不接 LLM**，`text` 只被當成作業標籤（見
DESIGN_NOTES.md §8.7 第 2 條）。若不給參數入口，使用者打「500m 緩衝」
也只會拿到預設 100m——主標語與行為直接衝突（UX 審計 2026-10-29 第 3 條）。

本模組只做**白名單合併 + 型別正規化**，不猜測語意：
- 只允許 `arguments` 既有的鍵，未知鍵一律拋 `ParamError`——
  靜默忽略會讓使用者以為設定生效了，比報錯更糟；
- 空字串／None 視為「沿用預設」，不算錯（前端清空欄位即可還原）。
"""
from __future__ import annotations

# 距離單位只接受公尺：ArcMap Buffer_analysis 的 Linear Unit 由 worker 組裝，
# 這裡先收斂成單一寫法，避免「km 被當成 m」這種靜默錯誤。
_METER_UNITS = frozenset({"m", "meter", "meters", "metre", "metres"})

_STRING_KEYS = frozenset({"input_layer", "output_path"})


class ParamError(ValueError):
    """參數覆寫不合法（未知鍵／型別錯誤／值越界）。"""


def merge_params(arguments: dict, params: dict | None) -> dict:
    """把 params 併進 arguments 並回傳新 dict（不改動入參）。

    未知鍵、型別錯誤、非正數距離都拋 `ParamError`，由 HTTP 層轉 400。
    """
    if not params:
        return arguments
    if not isinstance(params, dict):
        raise ParamError("params 必須是物件")
    merged = dict(arguments)
    for key, raw in params.items():
        if key not in merged:
            raise ParamError("不支援的參數：%s（可用：%s）"
                             % (key, ", ".join(sorted(merged))))
        if raw is None or (isinstance(raw, str) and not raw.strip()):
            continue                                  # 空值＝沿用預設
        if key in _STRING_KEYS:
            if not isinstance(raw, str):
                raise ParamError("%s 必須是字串" % key)
            merged[key] = raw.strip()
        elif key == "distance":
            merged[key] = _normalize_distance(raw)
        else:
            merged[key] = raw
    return merged


def _normalize_distance(raw) -> dict:
    """把 500 / "500" / {value,unit} 一律正規化成 {value:int|float, unit:"meter"}。"""
    if isinstance(raw, dict):
        value, unit = raw.get("value"), raw.get("unit", "meter")
    else:
        value, unit = raw, "meter"
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ParamError("distance.value 必須是數字")
    if number != number or number in (float("inf"), float("-inf")):
        raise ParamError("distance.value 必須是有限數字")
    if number <= 0:
        raise ParamError("distance.value 必須大於 0")
    unit_text = str(unit).strip().lower()
    if unit_text not in _METER_UNITS:
        raise ParamError("distance.unit 只接受公尺（meter）")
    normalized = int(number) if number.is_integer() else number
    return {"value": normalized, "unit": "meter"}
