# -*- coding: utf-8 -*-
"""ArcPy script action generators for ArcMap legacy bridge.

產生 buffer / clip / intersection / north_arrow / scale_bar / legend 等
action 的 ArcPy 腳本字串。跟 scripts.py 同屬 Python 2/3 相容語法。

⚠️ 這裡刻意不用 %-formatting 組字串。區塊內容本身就有大量 Python 2 的 %
字串格式化（"找不到圖層：%s" % name），跟外層的 %(prefix)s 佔位符會互相
吃掉參數，實測會丟 TypeError: not enough arguments for format string——
原本的寫法讓每一個 geoprocessing action 都無法產生腳本。改成用 _block()
純文字加前綴，生成內容裡的 % 就不需要逸出，也不會再有人漏逸出。
"""
from __future__ import annotations

from textwrap import dedent


def _block(body: str, commit: bool, summary: str = "") -> str:
    """把 elif 區塊 dedent 到第 0 欄並補上 summary 行。

    commit 參數保留給呼叫端的既有 API，但不改變縮排：propose_change 與
    confirm_commit 兩個模板的 if/elif 分支都在同一層（模板 dedent 之後的
    第 0 欄），原本為 commit 模式多縮的 4 格會直接產生 IndentationError。

    summary_parts 與 unsupported 在兩個模板裡都會先定義好，所以這裡不需要
    為 commit 產生不同內容——原本是在「生成的腳本」裡寫 `if not commit:`
    來判斷，但 commit 是產生腳本這一端的 Python 變數，腳本在 ArcMap 執行
    時根本沒有這個名字，必然 NameError。
    """
    _ = commit
    lines = dedent(body).strip("\n").splitlines()
    if summary:
        lines.append("    " + summary)
    return "\n".join(lines)


def _gp_output_assign(change_spec: dict, commit: bool) -> str:
    """GP 輸出路徑的指派行（單行 Python 2 原始碼）。

    commit=True → 正式 output_path（confirm_commit 寫入，GP 原生拒絕覆寫
    既有輸出 = SPEC S2「提交不可覆寫既有輸出」）。
    commit=False → KF-024 暫存路徑：propose 不落地正式產物，核准閘才真的
    是「先提議再提交」而非「先寫完再確認」。
    """
    if commit:
        return 'output_path = change_spec["output_path"]'
    return 'output_path = _gp_preview_output(arcpy, change_spec["output_path"])'


def _build_buffer_code(change_spec: dict, commit: bool = False) -> str:
    return _block(
        """
        elif action == "buffer":
            input_layer = change_spec["input_layer"]
            __GP_OUTPUT__
            distance = change_spec.get("distance", "100 Meters")
            layers = arcpy.mapping.ListLayers(df, input_layer)
            if not layers:
                raise ValueError("找不到圖層：%s" % input_layer)
            in_features = layers[0].dataSource
            arcpy.analysis.Buffer(in_features, output_path, distance)
            arcpy.mapping.AddLayer(df, arcpy.mapping.Layer(output_path))
        """,
        commit,
        'summary_parts.append("buffer %s -> %s (distance=%s)"'
        " % (input_layer, output_path, distance))",
    ).replace("__GP_OUTPUT__", _gp_output_assign(change_spec, commit))


def _build_clip_code(change_spec: dict, commit: bool = False) -> str:
    return _block(
        """
        elif action == "clip":
            input_features = change_spec["input_features"]
            clip_features = change_spec["clip_features"]
            __GP_OUTPUT__
            in_matched = arcpy.mapping.ListLayers(df, input_features)
            clip_matched = arcpy.mapping.ListLayers(df, clip_features)
            if not in_matched:
                raise ValueError("找不到圖層：%s" % input_features)
            if not clip_matched:
                raise ValueError("找不到圖層：%s" % clip_features)
            arcpy.analysis.Clip(
                in_matched[0].dataSource, clip_matched[0].dataSource, output_path)
            arcpy.mapping.AddLayer(df, arcpy.mapping.Layer(output_path))
        """,
        commit,
        'summary_parts.append("clip %s by %s -> %s"'
        " % (input_features, clip_features, output_path))",
    ).replace("__GP_OUTPUT__", _gp_output_assign(change_spec, commit))


def _build_intersection_code(change_spec: dict, commit: bool = False) -> str:
    return _block(
        """
        elif action == "intersection":
            input_features = change_spec["input_features"]
            join_features = change_spec["join_features"]
            __GP_OUTPUT__
            in_matched = arcpy.mapping.ListLayers(df, input_features)
            join_matched = arcpy.mapping.ListLayers(df, join_features)
            if not in_matched:
                raise ValueError("找不到圖層：%s" % input_features)
            if not join_matched:
                raise ValueError("找不到圖層：%s" % join_features)
            arcpy.analysis.Intersect(
                [in_matched[0].dataSource, join_matched[0].dataSource], output_path)
            arcpy.mapping.AddLayer(df, arcpy.mapping.Layer(output_path))
        """,
        commit,
        'summary_parts.append("intersection %s & %s -> %s"'
        " % (input_features, join_features, output_path))",
    ).replace("__GP_OUTPUT__", _gp_output_assign(change_spec, commit))


# ── 版面元素 ────────────────────────────────────────────────────────────────
#
# ⚠️ 2026-09-03 在本機 ArcMap 10.3 實測後重寫。原本產生的腳本用了兩個
# arcpy.mapping 根本沒有的函式（ListLayouts、AddElement）與 Pro 的屬性名稱，
# 在真機上必然 AttributeError。詳見
# src/arcgis_automation/adapters/arcpy_legacy_geoprocessing.py 的同段說明。
#
# 重點：ArcMap 的 arcpy【無法新增版面元素】，只能修改 .mxd 裡已經存在的，
# 所以動作名稱從 add_* 改成 set_*。指北針與比例尺都是 MAPSURROUND_ELEMENT，
# 靠元素的 name 分辨。

# params 的鍵 -> ArcMap 的實際屬性名（不是 Pro 的 positionX / width）
_ELEMENT_ATTRS = {
    "x": "elementPositionX",
    "y": "elementPositionY",
    "width": "elementWidth",
    "height": "elementHeight",
}

# ⚠️ 一定要包在 if _found: 內。_block() dedent 後這段會落在 if/else 外層、無條件
# 執行；元素找不到時 _element 從沒被定義（只在 else 分支賦值），只要 params 非空就
# 會炸 NameError: name '_element' is not defined（2026-09-07 真機實證，blank_seed
# 版面沒有 legend/north_arrow/scale_bar）。加 if _found: 讓找不到時乾淨跳過、只留
# 先前 append 的 *_not_found_in_layout，回報 success=False，跟主線 Adapter 行為一致。
_APPLY_PARAMS = """
            if _found:
                for _key, _value in params.items():
                    _attr = %(attrs)r.get(_key)
                    if _attr is not None:
                        setattr(_element, _attr, _value)
                    elif _key == "title" and hasattr(_element, "title"):
                        _element.title = _value
                    else:
                        unsupported.append(_key)
""" % {"attrs": _ELEMENT_ATTRS}


def _build_legend_code(change_spec: dict, commit: bool = False) -> str:
    return _block(
        """
        elif action == "set_legend":
            params = change_spec.get("params", {})
            element_name = change_spec.get("element_name")
            _found = arcpy.mapping.ListLayoutElements(mxd, "LEGEND_ELEMENT")
            if element_name is not None:
                _found = [e for e in _found if e.name == element_name]
            if not _found:
                unsupported.append("legend_not_found_in_layout")
            else:
                _element = _found[0]
        """
        + _APPLY_PARAMS,
        commit,
    )


def _mapsurround_code(action: str, keywords: tuple, commit: bool) -> str:
    return _block(
        """
        elif action == "%(action)s":
            params = change_spec.get("params", {})
            element_name = change_spec.get("element_name")
            _all = arcpy.mapping.ListLayoutElements(mxd, "MAPSURROUND_ELEMENT")
            if element_name is not None:
                _found = [e for e in _all if e.name == element_name]
            else:
                _found = [e for e in _all
                          if any(k in (e.name or "").lower() for k in %(keywords)r)]
            if not _found:
                unsupported.append("%(action)s_not_found_in_layout")
                unsupported.append(
                    "available_mapsurround_elements=%%s" %% ([e.name for e in _all],))
            else:
                _element = _found[0]
        """ % {"action": action, "keywords": keywords}
        + _APPLY_PARAMS,
        commit,
    )


def _build_north_arrow_code(change_spec: dict, commit: bool = False) -> str:
    return _mapsurround_code(
        "set_north_arrow", ("north", "arrow", "\u6307\u5317", "\u65b9\u4f4d"), commit)


def _build_scale_bar_code(change_spec: dict, commit: bool = False) -> str:
    return _mapsurround_code(
        "set_scale_bar", ("scale", "\u6bd4\u4f8b"), commit)
