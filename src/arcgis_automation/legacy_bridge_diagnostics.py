# -*- coding: utf-8 -*-
"""Optional ArcMap worker probes; never changes business results."""
import os


def install(request, checkpoint, safe_text, safe_repr):
    import arcpy

    original = arcpy.ListFields
    def listfields(dataset, *args, **kwargs):
        path = safe_text(dataset)
        probe = request.setdefault("_listfields_probe", {})
        probe["dataset"] = path
        probe["os_path_exists"] = bool(os.path.exists(dataset))
        try:
            probe["arcpy_exists"] = bool(arcpy.Exists(dataset))
        except Exception as exc:
            probe["arcpy_exists"] = "error: %s" % safe_text(safe_repr(exc))
        try:
            parent = os.path.dirname(dataset)
            stem = os.path.splitext(os.path.basename(dataset))[0]
            probe["parent"] = safe_text(parent)
            probe["sidecars"] = dict((suffix, bool(os.path.exists(os.path.join(parent, stem + suffix)))) for suffix in (".shp", ".shx", ".dbf", ".prj"))
            probe["directory_listing"] = [safe_text(name) for name in os.listdir(parent)] if os.path.isdir(parent) else []
        except Exception as exc:
            probe["filesystem_probe_error"] = safe_text(safe_repr(exc))
        checkpoint(request, "arcpy.ListFields.enter", dataset=path, os_path_exists=probe["os_path_exists"])
        try:
            result = listfields_original(dataset, *args, **kwargs)
            probe["listfields_success"] = True
            probe["field_count"] = len(result)
            checkpoint(request, "arcpy.ListFields.exit", dataset=path, success=True, field_count=len(result))
            return result
        except Exception as exc:
            probe["listfields_success"] = False
            probe["listfields_error"] = safe_text(safe_repr(exc))
            checkpoint(request, "arcpy.ListFields.error", dataset=path, success=False, error=probe["listfields_error"])
            raise
    listfields_original = original
    arcpy.ListFields = listfields

    original = arcpy.CopyFeatures_management
    def copyfeatures(*args, **kwargs):
        probe = request.setdefault("_copyfeatures_probe", {})
        probe["args"] = [safe_text(arg) for arg in args]
        probe["kwargs"] = dict((str(key), safe_text(value)) for key, value in kwargs.items())
        checkpoint(request, "arcpy.CopyFeatures_management.enter", args=probe["args"], kwargs=probe["kwargs"])
        try:
            result = copyfeatures_original(*args, **kwargs)
            probe["success"] = True
            checkpoint(request, "arcpy.CopyFeatures_management.exit", success=True)
            return result
        except Exception as exc:
            probe["success"] = False
            probe["error"] = safe_text(safe_repr(exc))
            checkpoint(request, "arcpy.CopyFeatures_management.error", success=False, error=probe["error"])
            raise
    copyfeatures_original = original
    arcpy.CopyFeatures_management = copyfeatures

    original = arcpy.CreateFeatureclass_management
    def create_featureclass(*args, **kwargs):
        checkpoint(request, "arcpy.CreateFeatureclass_management.enter", args=[safe_text(arg) for arg in args])
        try:
            result = create_featureclass_original(*args, **kwargs)
            checkpoint(request, "arcpy.CreateFeatureclass_management.exit", success=True)
            return result
        except Exception as exc:
            checkpoint(request, "arcpy.CreateFeatureclass_management.error", success=False, error=safe_text(safe_repr(exc)))
            raise
    create_featureclass_original = original
    arcpy.CreateFeatureclass_management = create_featureclass

    # polygon_to_point 路徑診斷：記錄 adapter 傳入 ArcPy 的原始參數，
    # 以及呼叫前後檔案存在性，區分 bridge/adapter 改寫與 GP 層解析問題。
    feature_to_point_original = arcpy.FeatureToPoint_management
    def feature_to_point(*args, **kwargs):
        probe = request.setdefault("_featuretopoint_probe", {})
        probe["args"] = [safe_text(arg) for arg in args]
        probe["arg_types"] = [type(arg).__name__ for arg in args]
        probe["arg_reprs"] = [safe_repr(arg) for arg in args]
        call_args = args
        if os.environ.get("ARCGIS_DIAGNOSTIC_RELATIVE_GP") == "1" and len(call_args) > 1:
            output_text = safe_text(call_args[1])
            output_dir = os.path.dirname(output_text)
            if output_dir:
                arcpy.env.workspace = output_dir
            call_args = (call_args[0], os.path.basename(output_text)) + tuple(call_args[2:])
            probe["relative_output"] = {
                "requested_output": output_text,
                "workspace": safe_text(getattr(arcpy.env, "workspace", "")),
                "relative_output": safe_text(call_args[1]),
            }
        if os.environ.get("ARCGIS_DIAGNOSTIC_ASCII_PATHS") == "1":
            converted = []
            for arg in args:
                if isinstance(arg, unicode):  # noqa: F821 -- 本模組跑在 ArcMap 內建 Python 2.7（install 內 import arcpy）
                    converted.append(arg.encode("ascii"))
                else:
                    converted.append(arg)
            call_args = tuple(converted)
            probe["converted_arg_types"] = [type(arg).__name__ for arg in call_args]
            probe["converted_arg_reprs"] = [safe_repr(arg) for arg in call_args]
        probe["kwargs"] = dict((str(key), safe_text(value)) for key, value in kwargs.items())
        if args:
            probe["input_os_path_exists"] = bool(os.path.exists(args[0]))
            try:
                probe["input_arcpy_exists"] = bool(arcpy.Exists(args[0]))
            except Exception as exc:
                probe["input_arcpy_exists"] = "error: %s" % safe_text(safe_repr(exc))
        if len(args) > 1:
            probe["output_os_path_exists_before"] = bool(os.path.exists(args[1]))
            probe["output_parent"] = safe_text(os.path.dirname(args[1]))
        checkpoint(request, "arcpy.FeatureToPoint_management.enter", args=probe["args"], kwargs=probe["kwargs"],
                   input_os_path_exists=probe.get("input_os_path_exists"),
                   input_arcpy_exists=probe.get("input_arcpy_exists"))
        try:
            result = feature_to_point_original(*call_args, **kwargs)
            probe["success"] = True
            if len(args) > 1:
                probe["output_os_path_exists_after"] = bool(os.path.exists(args[1]))
                try:
                    probe["output_arcpy_exists_after"] = bool(arcpy.Exists(args[1]))
                except Exception as exc:
                    probe["output_arcpy_exists_after"] = "error: %s" % safe_text(safe_repr(exc))
            checkpoint(request, "arcpy.FeatureToPoint_management.exit", success=True,
                       output_os_path_exists_after=probe.get("output_os_path_exists_after"),
                       output_arcpy_exists_after=probe.get("output_arcpy_exists_after"))
            return result
        except Exception as exc:
            probe["success"] = False
            probe["error"] = safe_text(safe_repr(exc))
            checkpoint(request, "arcpy.FeatureToPoint_management.error", success=False,
                       error=probe["error"])
            raise
    arcpy.FeatureToPoint_management = feature_to_point

    # 隔離 workaround probe：只在明確設定環境變數時，把 GP 輸出轉為
    # workspace-relative basename。正式產品流程不會被此診斷模式改寫。
    if os.environ.get("ARCGIS_DIAGNOSTIC_RELATIVE_GP") == "1":
        analysis = getattr(arcpy, "analysis", None)
        def _make_relative_tool(original_tool, tool_name, output_index):
            def relative_tool(*args, **kwargs):
                call_args = list(args)
                output = call_args[output_index] if len(call_args) > output_index else None
                if output:
                    output_text = safe_text(output)
                    output_dir = os.path.dirname(output_text)
                    if output_dir:
                        arcpy.env.workspace = output_dir
                    call_args[output_index] = os.path.basename(output_text)
                    checkpoint(request, "arcpy.analysis.%s.relative_output" % tool_name,
                               requested_output=output_text,
                               workspace=safe_text(getattr(arcpy.env, "workspace", "")),
                               relative_output=safe_text(call_args[output_index]))
                return original_tool(*tuple(call_args), **kwargs)
            return relative_tool
        for tool_name, output_index in (("Buffer", 1), ("Clip", 2), ("Intersect", 1)):
            if analysis is None or not hasattr(analysis, tool_name):
                continue
            original_tool = getattr(analysis, tool_name)
            setattr(analysis, tool_name, _make_relative_tool(original_tool, tool_name, output_index))

    original = arcpy.CreateFileGDB_management
    def create_file_gdb(*args, **kwargs):
        details = {
            "args": [safe_text(arg) for arg in args],
            "arg_types": [type(arg).__name__ for arg in args],
            "arg_reprs": [safe_repr(arg) for arg in args],
            "kwargs": dict((str(key), safe_text(value)) for key, value in kwargs.items()),
        }
        checkpoint(request, "arcpy.CreateFileGDB_management.enter", **details)
        try:
            result = create_file_gdb_original(*args, **kwargs)
            checkpoint(request, "arcpy.CreateFileGDB_management.exit", success=True)
            return result
        except Exception as exc:
            checkpoint(request, "arcpy.CreateFileGDB_management.error", success=False,
                       error=safe_text(safe_repr(exc)))
            raise
    create_file_gdb_original = original
    arcpy.CreateFileGDB_management = create_file_gdb

    original = arcpy.mapping.ListLayers
    def list_layers(*args, **kwargs):
        result = list_layers_original(*args, **kwargs)
        entries = []
        for layer in result or []:
            source = getattr(layer, "dataSource", "")
            entries.append({
                "name": safe_text(getattr(layer, "name", "")),
                "data_source": safe_text(source),
                "data_source_type": type(source).__name__,
                "abspath": safe_text(os.path.abspath(source)) if source else "",
                "os_path_exists": bool(os.path.exists(source)) if source else False,
            })
        checkpoint(request, "arcpy.mapping.ListLayers.result", count=len(entries), layers=entries)
        return result
    list_layers_original = original
    arcpy.mapping.ListLayers = list_layers
