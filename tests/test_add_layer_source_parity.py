# -*- coding: utf-8 -*-
"""P1-7：`add_layer` 三份實作的跨實作 parity 測試。

資料來源解析在本專案有**三份**獨立實作，沒有任何一份呼叫另一份：

  legacy → `adapters/arcpy_legacy_data_sources.py:127`
  pro    → `adapters/arcpy_pro_data_sources.py:44`
  mcp    → `arcmap_mcp_server/script_helpers.py:12`（嵌進 Py2.7 子行程的字串）

三份已經分歧（KML 輸出目錄、庫根目錄語意、例外型別、有無存在性檢查）。本測試
**不修實作**——Py2.7 那條邊界是真的，貿然統一會把未驗證的語意帶進真機路徑。
它做的是把現狀釘住：

  1. 每個 case × 每份實作都對照 `_CASES` 的期望值（改了任一份就會紅）。
  2. 「三份一致」的 case 由 `test_agreed_cases_really_agree` 保證真的相等。
  3. 分歧的 case 必須登記在 `_DIVERGENCES`，否則 `test_no_undocumented_divergence`
     會紅——防止有人「順手改一份」而沒人知道。
  4. 反向也守：若有人把分歧修掉了，`test_divergence_registry_is_not_stale` 會紅，
     逼他更新登記表而不是讓文件與程式碼繼續各說各話。
"""
from __future__ import annotations

import os
from unittest import mock

import pytest

from arcmap_mcp_server.script_helpers import _ADD_LYR_SOURCE_HELPERS
from arcgis_automation.adapters.arcpy_legacy_data_sources import (
    resolve_add_layer_source as legacy_resolve,
)
from arcgis_automation.adapters.arcpy_pro_data_sources import (
    resolve_add_layer_source as pro_resolve,
)


def _load_mcp_resolver():
    """內嵌字串不是函式，只能 exec 出來（模擬子行程環境，需要 os）。"""
    namespace: dict = {"os": os}
    exec(_ADD_LYR_SOURCE_HELPERS, namespace)  # noqa: S102 -- 測的就是這段生成碼
    return namespace["_resolve_add_layer_source"]


_IMPLS = {
    "legacy": legacy_resolve,
    "pro": pro_resolve,
    "mcp": _load_mcp_resolver(),
}

_R = "return"
_X = "raise"
_SAME = "<同輸入路徑>"
_EMPTY = "<空字串>"


def _arcpy(exists: bool = False) -> mock.Mock:
    """假 arcpy。`Exists` 必須回真布林——Mock 的 truthy 會讓存在性防線靜默失效。"""
    m = mock.Mock()
    m.conversion.KMLToLayer = mock.Mock()
    m.Exists.return_value = exists
    return m


def _touch(tmp_path, name: str) -> str:
    p = tmp_path / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"fake")
    return str(p)


def _mkdir(tmp_path, name: str) -> str:
    p = tmp_path / name
    p.mkdir(parents=True, exist_ok=True)
    return str(p)


# ── case builders：(tmp_path) -> (arcpy, data_path) ─────────────────────────

def _c_lyr(t):
    return _arcpy(), _touch(t, "roads.lyr")


def _c_lyrx(t):
    return _arcpy(), _touch(t, "roads.lyrx")


def _c_shp(t):
    return _arcpy(), _touch(t, "roads.shp")


def _c_kml_no_output(t):
    """KML 存在但轉檔沒產出——三份的失敗方式不同。"""
    return _arcpy(), _touch(t, "sample.kml")


def _c_kml_with_output(t):
    """三種可能的輸出檔都擺好，讓每份實作都「成功」，只比落點。"""
    kml = _touch(t, "sample.kml")
    (t / "_kml_converted").mkdir(exist_ok=True)  # 同一 tmp_path 會被呼叫多次
    (t / "_kml_converted" / "sample.lyr").write_bytes(b"x")
    (t / "_kml_converted" / "sample.lyrx").write_bytes(b"x")
    (t / "sample.lyr").write_bytes(b"x")
    return _arcpy(), kml


def _c_gdb_root(t):
    return _arcpy(), _mkdir(t, "roads.gdb")


def _c_mdb_root(t):
    return _arcpy(), _mkdir(t, "roads.mdb")


def _c_gdb_fc(t):
    """庫內要素類在磁碟上不存在，只能靠 arcpy.Exists 判定。"""
    return _arcpy(exists=True), str(t / "roads.gdb" / "roads")


def _c_accdb_root(t):
    return _arcpy(), _mkdir(t, "roads.accdb")


def _c_accdb_fc(t):
    return _arcpy(), r"C:\data\roads.accdb\towns"


def _c_xyz(t):
    return _arcpy(), _touch(t, "file.xyz")


def _c_missing(t):
    return _arcpy(), str(t / "nope" / "roads.lyr")


def _c_empty(t):
    return _arcpy(), ""


# ── 現狀對照表：case -> (builder, {impl: (kind, spec)}) ─────────────────────
# spec：kind=_R 時為 _SAME／_EMPTY／路徑分段 tuple（相對 tmp_path）；
#       kind=_X 時為例外型別名稱。`ProjectNotFoundError` 動態建立、繼承
#       FileNotFoundError，型別名比 isinstance 更能分辨。原始碼寫的 `IOError`
#       在 Py3 就是 `OSError`（同一個類別），所以表裡記 `OSError`。
_CASES = {
    "lyr": (_c_lyr, {"legacy": (_R, _SAME), "pro": (_R, _SAME), "mcp": (_R, _SAME)}),
    "lyrx": (_c_lyrx, {"legacy": (_R, _SAME), "pro": (_R, _SAME), "mcp": (_R, _SAME)}),
    "shp": (_c_shp, {"legacy": (_R, _SAME), "pro": (_R, _SAME), "mcp": (_R, _SAME)}),
    "kml_no_output": (_c_kml_no_output, {
        "legacy": (_X, "OSError"),
        "pro": (_X, "ProjectNotFoundError"),
        "mcp": (_R, _SAME),
    }),
    "kml_with_output": (_c_kml_with_output, {
        "legacy": (_R, ("_kml_converted", "sample.lyr")),
        "pro": (_R, ("_kml_converted", "sample.lyrx")),
        "mcp": (_R, ("sample.lyr",)),
    }),
    "gdb_root": (_c_gdb_root, {
        "legacy": (_X, "OSError"),
        "pro": (_R, _SAME),
        "mcp": (_X, "OSError"),
    }),
    "mdb_root": (_c_mdb_root, {
        "legacy": (_X, "OSError"),
        "pro": (_R, _SAME),
        "mcp": (_X, "OSError"),
    }),
    "gdb_fc": (_c_gdb_fc, {
        "legacy": (_R, _SAME),
        "pro": (_X, "ProjectNotFoundError"),
        "mcp": (_R, _SAME),
    }),
    "accdb_root": (_c_accdb_root, {
        "legacy": (_X, "OSError"),
        "pro": (_X, "ValueError"),
        "mcp": (_X, "OSError"),
    }),
    "accdb_fc": (_c_accdb_fc, {
        "legacy": (_X, "OSError"),
        "pro": (_X, "ValueError"),
        "mcp": (_X, "OSError"),
    }),
    "unsupported_ext": (_c_xyz, {
        "legacy": (_X, "OSError"),
        "pro": (_X, "ValueError"),
        "mcp": (_R, _SAME),
    }),
    "missing_file": (_c_missing, {
        "legacy": (_X, "OSError"),
        "pro": (_X, "ProjectNotFoundError"),
        "mcp": (_R, _SAME),
    }),
    "empty_path": (_c_empty, {
        "legacy": (_X, "OSError"),
        "pro": (_X, "ProjectNotFoundError"),
        "mcp": (_R, _EMPTY),
    }),
}

# 已登記的分歧（case -> 一句話說明）。新增分歧必須先登記，否則測試會紅。
_DIVERGENCES = {
    "kml_no_output": "legacy/pro 拋錯；MCP 轉檔沒產出就把原 KML 路徑回傳",
    "kml_with_output": "legacy→_kml_converted/*.lyr、pro→*.lyrx、MCP→來源同目錄 *.lyr",
    "gdb_root": "legacy/MCP 拒絕庫根；pro 原樣回傳（本機無 Pro，未真機驗證）",
    "mdb_root": "同 gdb_root",
    "gdb_fc": "pro 在 os.path.exists 就拋錯，庫內 FC 永遠到不了 .gdb 分支（與其 docstring 矛盾）",
    "accdb_root": "三份都拒絕，但型別不同：legacy/MCP IOError、pro ValueError",
    "accdb_fc": "同 accdb_root（MCP 連 fc 形態都擋得住，pro 也擋得住）",
    "unsupported_ext": "legacy/pro 拋錯；MCP 靜默回傳，交給 Layer() 才失敗",
    "missing_file": "legacy/pro 拋錯；MCP 完全沒有存在性檢查",
    "empty_path": "legacy/pro 拋錯；MCP 回空字串",
}


def _run(impl: str, builder, tmp_path):
    arcpy_module, data_path = builder(tmp_path)
    try:
        return (_R, _IMPLS[impl](arcpy_module, data_path)), data_path
    except Exception as exc:  # noqa: BLE001 -- 型別本身就是被斷言的對象
        return (_X, type(exc).__name__), data_path


def _expected(kind, spec, data_path, tmp_path):
    if kind == _X:
        return (_X, spec)
    if spec is _SAME:
        return (_R, data_path)
    if spec is _EMPTY:
        return (_R, "")
    return (_R, os.path.join(str(tmp_path), *spec))


@pytest.mark.parametrize("case", sorted(_CASES))
@pytest.mark.parametrize("impl", sorted(_IMPLS))
def test_pinned_outcome(case, impl, tmp_path):
    """每份實作對每個 case 的現狀都被釘住；改任一份而沒改表就會紅。"""
    builder, table = _CASES[case]
    got, data_path = _run(impl, builder, tmp_path)
    assert got == _expected(*table[impl], data_path, tmp_path)


@pytest.mark.parametrize("case", sorted(set(_CASES) - set(_DIVERGENCES)))
def test_agreed_cases_really_agree(case, tmp_path):
    """沒登記成分歧的 case，三份的結果必須完全相同（含例外型別）。"""
    builder = _CASES[case][0]
    outcomes = {impl: _run(impl, builder, tmp_path)[0] for impl in _IMPLS}
    assert len(set(outcomes.values())) == 1, outcomes


@pytest.mark.parametrize("case", sorted(_DIVERGENCES))
def test_no_undocumented_divergence(case, tmp_path):
    """登記為分歧的 case，三份結果必須真的不一致——否則登記表在騙人。"""
    builder = _CASES[case][0]
    outcomes = {impl: _run(impl, builder, tmp_path)[0] for impl in _IMPLS}
    assert len(set(outcomes.values())) > 1, (
        "%s 已無分歧，請從 _DIVERGENCES 移除：%r" % (case, outcomes)
    )


def test_every_case_is_classified():
    """每個 case 要嘛「一致」要嘛「已登記分歧」，不能兩邊都沒有。"""
    assert set(_DIVERGENCES) <= set(_CASES)
    assert all(reason.strip() for reason in _DIVERGENCES.values())


def test_all_three_impls_reject_accdb():
    """唯一的跨實作硬契約：.accdb 一律拒絕（型別可不同，拒絕不可不同）。"""
    for impl in _IMPLS:
        with pytest.raises(Exception, match=r"(?i)accdb"):
            _IMPLS[impl](_arcpy(), r"C:\data\roads.accdb\towns")
