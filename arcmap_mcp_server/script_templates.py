# -*- coding: utf-8 -*-
"""ArcPy script templates for ArcMap（Python 2/3 compatible）。

本模組專注於 list_layers_detailed / raw_arcpy 等擴充腳本模板。
主要的 propose_change / confirm_commit 腳本位於 scripts.py；
action 產生器位於 script_actions.py。
"""
from __future__ import annotations

import json


def build_list_layers_detailed_code(project_path: str, include_fields: bool) -> str:
    """用 _safe_repr 安全序列化 project_path，避免双引号逃逸导致代码注入。"""
    from arcmap_mcp_server.script_helpers import _safe_repr
    safe_path = _safe_repr(project_path)
    return (
        'INCLUDE_FIELDS = %(include_fields)s\n'
        'mxd = arcpy.mapping.MapDocument(%(path)s)\n'
        'data_frames = arcpy.mapping.ListDataFrames(mxd)\n'
        'result = {"data_frames": [], "layers": []}\n'
        'for df in data_frames:\n'
        '    df_info = {"name": df.name}\n'
        '    result["data_frames"].append(df_info)\n'
        '    for layer in arcpy.mapping.ListLayers(mxd, "", df):\n'
        '        layer_info = {\n'
        '            "name": layer.name,\n'
        '            "long_name": getattr(layer, "longName", None),\n'
        '            "visible": layer.visible,\n'
        '            "is_broken": getattr(layer, "isBroken", None),\n'
        '            "is_feature_layer": getattr(layer, "isFeatureLayer", False),\n'
        '            "is_group_layer": getattr(layer, "isGroupLayer", False),\n'
        '            "data_source": getattr(layer, "dataSource", None),\n'
        '            "definition_query": layer.definitionQuery,\n'
        '        }\n'
        '        result["layers"].append(layer_info)\n'
        '        if (INCLUDE_FIELDS and layer_info["is_feature_layer"]\n'
        '                and layer_info["data_source"]):\n'
        '            try:\n'
        '                fields = []\n'
        '                for f in arcpy.ListFields(layer_info["data_source"]):\n'
        '                    fields.append({\n'
        '                        "name": f.name,\n'
        '                        "type": f.type,\n'
        '                        "length": getattr(f, "length", None),\n'
        '                    })\n'
        '                layer_info["fields"] = fields\n'
        '            except Exception:\n'
        '                layer_info["fields"] = []\n'
        'set_result(result)\n'
    ) % {"path": safe_path, "include_fields": include_fields}


def build_raw_arcpy_code(user_code: str) -> str:
    """把使用者提供的 ArcPy 腳本封裝起來，執行後回傳 stdout/stderr。"""
    # 用單引號內嵌雙引號字面量，避免三引號巢狀造成 SyntaxError。
    # safe_code 中每個 \ 變成 \\ ，每個實際換行變成 \\n（字面上的兩個字元）。
    safe_code = user_code.replace("\\", "\\\\\\\\").replace("\n", "\\n")
    inner = (
        "import sys, json, traceback\n"
        "    _user_code_lines = [l for l in '''%(code)s'''.split('\\n') if l]\n"
        "    _namespace = {'__name__': '__main__', 'arcpy': arcpy}\n"
        "    try:\n"
        "        _compiled = compile('\\n'.join(_user_code_lines), '<mcp>', 'exec')\n"
        "        exec(_compiled, _namespace, _namespace)\n"
        "        _res = _namespace.get('__result__')\n"
        "        _out = _res.json() if hasattr(_res, 'json') else None\n"
        "        set_result({'ok': True, 'output': _out})\n"
        "    except Exception as exc:\n"
        "        set_result({'ok': False, 'error': str(exc),\n"
        "                    'traceback': traceback.format_exc()})\n"
    )
    result = inner % {"code": safe_code}
    # 所有行去掉前導 4 空白，保留內部相對縮排（try body 剩 4 空白、except body 剩 4 空白）
    return "\n".join(
        line[4:] if line[:4] == "    " else line
        for line in result.splitlines()
    )
