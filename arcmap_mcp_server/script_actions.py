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


def _build_buffer_code(change_spec: dict, commit: bool = False) -> str:
    return _block(
        """
        elif action == "buffer":
            input_layer = change_spec["input_layer"]
            output_path = change_spec["output_path"]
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
    )


def _build_clip_code(change_spec: dict, commit: bool = False) -> str:
    return _block(
        """
        elif action == "clip":
            input_features = change_spec["input_features"]
            clip_features = change_spec["clip_features"]
            output_path = change_spec["output_path"]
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
    )


def _build_intersection_code(change_spec: dict, commit: bool = False) -> str:
    return _block(
        """
        elif action == "intersection":
            input_features = change_spec["input_features"]
            join_features = change_spec["join_features"]
            output_path = change_spec["output_path"]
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
    )


# 三個版面元素 action 共用的 layout 解析程式碼，避免三份各寫一次又各自漂移。
_RESOLVE_LAYOUT = """
            layout_name = change_spec.get("layout")
            params = change_spec.get("params", {})
            layouts = arcpy.mapping.ListLayouts(mxd)
            if not layouts:
                raise ValueError("找不到 layout（請先在地圖中加入版面配置）")
            if layout_name is None:
                layout_obj = layouts[0]
            else:
                layout_obj = None
                for lo in layouts:
                    if lo.name == layout_name:
                        layout_obj = lo
                        break
            if layout_obj is None:
                raise ValueError("找不到 layout：%s" % layout_name)
"""


def _build_north_arrow_code(change_spec: dict, commit: bool = False) -> str:
    return _block(
        """
        elif action == "add_north_arrow":
        """
        + _RESOLVE_LAYOUT
        + """
            x = params.get("x", 0.5)
            y = params.get("y", 0.5)
            width = params.get("width", 1.0)
            height = params.get("height", 1.0)
            arcpy.mapping.AddElement(layout_obj, "NORTH_ARROW", x, y, width, height)
        """,
        commit,
        'summary_parts.append("added north arrow to layout \'%s\'" % layout_obj.name)',
    )


def _build_scale_bar_code(change_spec: dict, commit: bool = False) -> str:
    return _block(
        """
        elif action == "add_scale_bar":
        """
        + _RESOLVE_LAYOUT
        + """
            x = params.get("x", 0.5)
            y = params.get("y", 0.1)
            width = params.get("width", 3.0)
            height = params.get("height", 0.5)
            arcpy.mapping.AddElement(layout_obj, "SCALE_BAR", x, y, width, height)
        """,
        commit,
        'summary_parts.append("added scale bar to layout \'%s\'" % layout_obj.name)',
    )


def _build_legend_code(change_spec: dict, commit: bool = False) -> str:
    return _block(
        """
        elif action == "set_legend":
        """
        + _RESOLVE_LAYOUT
        + """
            legends = arcpy.mapping.ListLayoutElements(mxd, "LEGEND_ELEMENT")
            if not legends:
                unsupported.append("no_legend_found")
            else:
                legend = legends[0]
                for key, value in params.items():
                    if key == "x":
                        legend.positionX = value
                    elif key == "y":
                        legend.positionY = value
                    elif key == "width":
                        legend.width = value
                    elif key == "height":
                        legend.height = value
        """,
        commit,
        'summary_parts.append("set_legend on layout \'%s\'" % layout_obj.name)',
    )
