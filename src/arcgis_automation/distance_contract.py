# -*- coding: utf-8 -*-
"""Buffer distance 契約（SA-02 / KF-022 / D-019）的共用 helper。

⚠️ Python 2/3 相容語法（不用 f-string、型別註解、pathlib）——與
workspace_paths.py 同型，會被跑在 ArcMap 內建 Python 2.7.14 的
arcmap_buffer_worker.py 匯入。

D-019 契約（已 ACCEPTED 決策）：

    canonical 形態只有一種：{"value": int|float, "unit": "Meters"|"Kilometers"}。
    輸入接受兩種形態：

    1. canonical dict：{"value": 500, "unit": "meter"}（unit 大小寫寬容、
       寬鬆複數 meters 也接受），正規化後回傳 canonical dict。
    2. 舊字串形式："500 Meters"（LLM prompt、presets、adapters、MCP 四處
       都會產出這個形式，見 recon §5b-3）——以空白切成「值段、單位段」兩
       段後各自走數值／單位規則；這是一個邊界轉換器，不是第二套契約。

單位白名單的理由：

    只接受 meter／kilometer 兩個長度單位系列。Buffer_analysis 的 distance
    參數配上這兩種單位，在 ArcMap 的語意是確定的線性距離；feet 等其他單位
    需要依空間參考做轉換，本契約不定義那種語意——與其在邊界放行後讓 arcpy
    依環境預設暗自解釋，不如在這裡就明確拒絕（INVALID_DISTANCE_UNIT）。

缺鍵為何是 schema 違反而非語意違反：

    worker 的請求契約宣告 distance 參數必須同時帶 value 與 unit 兩個鍵；
    缺任何一個鍵，表示呼叫端組出了形狀不完整的請求（shape 錯誤），對應
    VALIDATION_FAILED——而不是「請求結構良好、但值落在值域之外」那種語意
    違反（那才是 INVALID_DISTANCE_VALUE／INVALID_DISTANCE_UNIT）。舊行為
    把缺鍵的 KeyError 吞成 ARCPY_EXECUTION_ERROR，錯誤碼誤導排查方向；
    現在在邊界就分流。
"""
import re
import sys

if sys.version_info[0] < 3:
    _STRING_TYPES = (str, unicode)  # noqa: F821 -- Python 2.7 相容：unicode 只在 Py2 存在
else:
    _STRING_TYPES = (str,)

CANONICAL_UNITS = {
    "meter": "Meters",
    "meters": "Meters",
    "kilometer": "Kilometers",
    "kilometers": "Kilometers",
}

# 純十進位、不接受科學記號／正負號／千分位；轉換後再統一走「> 0」檢查。
_DECIMAL_RE = re.compile(r"^[0-9]+(\.[0-9]+)?$")


class DistanceError(ValueError):
    """distance 輸入違反 D-019 契約。

    reason："missing_key"（dict 缺 value／unit 鍵，schema 違反）、
    "invalid_value"（數值型別或值域不合法）、"invalid_unit"（單位不在
    白名單）。value／unit 記錄原始輸入便於排查。
    """

    def __init__(self, reason, value=None, unit=None, message=None):
        self.reason = reason
        self.value = value
        self.unit = unit
        if message is None:
            if reason == "missing_key":
                message = (
                    u"distance 契約違反：缺少必填鍵 value／unit（請求 schema 不完整，"
                    u"對應 VALIDATION_FAILED，不是語意違反）。收到 value=%r unit=%r"
                    % (value, unit))
            elif reason == "invalid_unit":
                message = (
                    u"distance 契約違反：單位 %r 不在白名單（meter／kilometer 系列，"
                    u"大小寫寬容）；本契約不定義其他單位的轉換語意。" % (unit,))
            else:
                message = (
                    u"distance 契約違反：數值 %r 不合法——必須是大於 0 的數值；"
                    u"整數／浮點直接判斷，字串僅接受純十進位（不接受科學記號、"
                    u"負號或 bool）。" % (value,))
        self.message = message
        super(DistanceError, self).__init__(message)


def _canonical_value(value):
    """數值規則：bool 先擋（bool 是 int 子類）；int/float→>0；str→純十進位再 >0。"""
    if isinstance(value, bool):
        raise DistanceError("invalid_value", value)
    if isinstance(value, _STRING_TYPES):
        text = value.strip()
        if not _DECIMAL_RE.match(text):
            raise DistanceError("invalid_value", value)
        number = float(text) if "." in text else int(text)
    elif isinstance(value, (int, float)):
        number = value
    else:
        raise DistanceError("invalid_value", value)
    if number <= 0:
        raise DistanceError("invalid_value", value)
    return number


def _canonical_unit(unit):
    if not isinstance(unit, _STRING_TYPES):
        raise DistanceError("invalid_unit", unit)
    canonical = CANONICAL_UNITS.get(unit.strip().lower())
    if canonical is None:
        raise DistanceError("invalid_unit", unit)
    return canonical


def canonicalize_distance(distance):
    """任意合法輸入 → canonical dict；違反 D-019 契約 → DistanceError。"""
    if isinstance(distance, dict):
        if "value" not in distance or "unit" not in distance:
            raise DistanceError(
                "missing_key", distance.get("value"), distance.get("unit"))
        return {"value": _canonical_value(distance["value"]),
                "unit": _canonical_unit(distance["unit"])}
    if isinstance(distance, _STRING_TYPES):
        parts = distance.strip().split()
        if len(parts) != 2:
            raise DistanceError("invalid_value", distance)
        return {"value": _canonical_value(parts[0]),
                "unit": _canonical_unit(parts[1])}
    raise DistanceError("invalid_value", distance)
