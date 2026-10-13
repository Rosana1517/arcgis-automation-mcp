# -*- coding: utf-8 -*-
"""ArcPy script templates for ArcMap（Python 2/3 compatible）。

全部腳本用 Python 2.7 可執行的語法撰寫（不用 f-string、不用 type hints、
不用 __future__ 以外的進階特性）。呼叫端透過 run_in_arcmap_env() 執行，
結果以 JSON 寫入 result_path，失敗時 status == "error"。

設計參照 Sangwxx/ArcGIS-Pro-Bridge-MCP-Server 的 arcgis_script_templates.py，
但改寫成 arcpy.mapping 語法（不是 arcpy.mp）。
"""
from __future__ import annotations

from string import Template
from textwrap import dedent

from arcmap_mcp_server.script_actions import (
    _build_buffer_code,
    _build_clip_code,
    _build_intersection_code,
    _build_legend_code,
    _build_north_arrow_code,
    _build_scale_bar_code,
)
from arcmap_mcp_server.script_helpers import (
    _ADD_LYR_SOURCE_HELPERS,  # noqa: F401 -- 重新匯出，呼叫端與測試都從 scripts 取用
    _safe_repr,
)
from arcmap_mcp_server.script_templates import (
    build_list_layers_detailed_code,  # noqa: F401 -- 重新匯出：對外一律從 scripts 取用
)

# ⚠️ 這幾個模板一律用 string.Template（${name}）而不是 %-formatting：模板內容是
# Python 2 腳本，裡面本來就有大量 "...%s" % value，用 %-formatting 組裝時外層會把
# 那些 %s 當成自己的佔位符，實測讓 build_propose_change_code 與
# build_confirm_commit_code 每次呼叫都丟 TypeError。模板不含 $，Template 沒這問題。

# ── ping / health ────────────────────────────────────────────────────────────

def build_ping_code() -> str:
    return dedent(
        """
        set_result({"ok": True, "message": "ArcMap MCP server is alive"})
        """
    ).strip()

def build_arcpy_health_code() -> str:
    return dedent(
        """
        product = arcpy.ProductInfo()
        install = arcpy.GetInstallInfo()
        set_result({
            "product_info": product,
            "product_type": install.get("ProductName", ""),
            "version": install.get("Version", ""),
            "is_licensed": product != "NotLicensed",
        })
        """
    ).strip()

def build_detect_arcmap_python_code() -> str:
    return dedent(
        """
        import sys
        set_result({
            "python_path": sys.executable,
            "python_version": sys.version,
            "has_arcpy": "arcpy" in sys.modules,
            "has_mapping": hasattr(arcpy, "mapping"),
            "has_mp": hasattr(arcpy, "mp"),
        })
        """
    ).strip()

def build_read_state_code(project_path: str) -> str:
    return Template(
        dedent(
            """
        mxd = arcpy.mapping.MapDocument(${path})
        data_frames = arcpy.mapping.ListDataFrames(mxd)
        df = data_frames[0]
        layers = arcpy.mapping.ListLayers(mxd, "", df)
        result = {
            "layers": [layer.name for layer in layers],
            "data_frames": [d.name for d in data_frames],
        }
        set_result(result)
        """
        )
    ).substitute(path=_safe_repr(project_path))

# ── propose_change ────────────────────────────────────────────────────────────

def build_propose_change_code(change_spec: dict, preview_path: str) -> str:
    """回傳一段 ArcPy 腳本字串，套用 change_spec 後匯出 preview_path。"""
    action = change_spec.get("action")
    gp_body = {"buffer": _build_buffer_code(change_spec), "clip": _build_clip_code(change_spec), "intersection": _build_intersection_code(change_spec), "set_north_arrow": _build_north_arrow_code(change_spec), "set_scale_bar": _build_scale_bar_code(change_spec), "set_legend": _build_legend_code(change_spec)}.get(action, "")

    return Template(
        dedent(
            """
        import json
        import os
        ${helpers}
        change_spec = ${spec}
        preview_path = ${preview}
        mxd = arcpy.mapping.MapDocument(${mxd_path})
        df_name = change_spec.get("data_frame")
        data_frames = arcpy.mapping.ListDataFrames(mxd)
        if df_name is not None:
            matched = [df for df in data_frames if df.name == df_name]
            if not matched:
                raise ValueError("找不到 data_frame：%s" % df_name)
            df = matched[0]
        else:
            df = data_frames[0]
        action = change_spec.get("action")
        summary_parts = []
        unsupported = []
        if action == "add_layer":
            data_path = change_spec["data_path"]
            resolved = _resolve_add_layer_source(arcpy, data_path)
            new_layer = arcpy.mapping.Layer(resolved)
            arcpy.mapping.AddLayer(df, new_layer)
            summary_parts.append("added layer from " + data_path)
        elif action == "add_xy_table":
            summary_parts.append(_add_xy_table(arcpy, df, change_spec))
        elif action == "set_symbology":
            layer_name = change_spec["layer"]
            params = change_spec.get("params", {})
            bad = [k for k in params if k != "symbology_layer_file"]
            if bad:
                unsupported.extend(bad)
            else:
                source = arcpy.mapping.Layer(params["symbology_layer_file"])
                target = [l for l in arcpy.mapping.ListLayers(mxd, layer_name, df)]
                if target:
                    arcpy.mapping.UpdateLayer(df, target[0], source, True)
                    summary_parts.append("set_symbology on " + layer_name)
        elif action == "set_label":
            layer_name = change_spec["layer"]
            params = change_spec.get("params", {})
            target = [l for l in arcpy.mapping.ListLayers(mxd, layer_name, df)]
            if not target:
                raise ValueError("找不到圖層：" + str(layer_name))
            target[0].showLabels = True
            for key, value in params.items():
                try:
                    setattr(target[0].labelClasses[0], key, value)
                except AttributeError:
                    pass
            summary_parts.append("set_label on " + layer_name)
        elif action == "export_layout":
            if not preview_path:
                raise ValueError("export_layout preview requires an isolated preview_path")
            output_path = preview_path; ext = os.path.splitext(output_path)[1].lower()
            if ext == ".pdf": arcpy.mapping.ExportToPDF(mxd, output_path)
            elif ext == ".png": arcpy.mapping.ExportToPNG(mxd, output_path)
            elif ext in (".jpg", ".jpeg"): arcpy.mapping.ExportToJPEG(mxd, output_path)
            elif ext in (".tiff", ".tif"): arcpy.mapping.ExportToTIFF(mxd, output_path)
            else:
                raise ValueError("不支援的 export 副檔名：" + str(ext))
            summary_parts.append("preview exported to " + output_path)
        ${gp_body}
        else:
            raise ValueError("unknown action: " + str(action))
        if unsupported:
            result = {"success": False, "unsupported_options": unsupported}
        else:
            if preview_path:
                arcpy.mapping.ExportToPNG(mxd, preview_path)
            result = {"success": True, "diff_summary": ", ".join(summary_parts)}
        set_result(result)
        """
        )
    ).substitute(
        spec=_safe_repr(change_spec),
        preview=_safe_repr(preview_path),
        mxd_path=_safe_repr(change_spec.get("_mxd_path", "")),
        gp_body=gp_body,
        helpers=_ADD_LYR_SOURCE_HELPERS,
    )
# ── confirm_commit ────────────────────────────────────────────────────────────

def _generate_action_body() -> str:
    return dedent(
        """
        df_name = change_spec.get("data_frame")
        data_frames = arcpy.mapping.ListDataFrames(mxd)
        if df_name is not None:
            matched = [df for df in data_frames if df.name == df_name]
            if not matched:
                raise ValueError("找不到 data_frame：%s" % df_name)
            df = matched[0]
        else:
            df = data_frames[0]
        action = change_spec.get("action")
        summary_parts = []
        unsupported = []
        if action == "add_layer":
            data_path = change_spec["data_path"]
            resolved = _resolve_add_layer_source(arcpy, data_path)
            new_layer = arcpy.mapping.Layer(resolved)
            arcpy.mapping.AddLayer(df, new_layer)
        elif action == "add_xy_table":
            _add_xy_table(arcpy, df, change_spec)
        elif action == "set_symbology":
            params = change_spec.get("params", {})
            target = [l for l in arcpy.mapping.ListLayers(mxd, change_spec["layer"], df)]
            if target:
                source = arcpy.mapping.Layer(params["symbology_layer_file"])
                arcpy.mapping.UpdateLayer(df, target[0], source, True)
        elif action == "set_label":
            target = [l for l in arcpy.mapping.ListLayers(mxd, change_spec["layer"], df)]
            if target:
                target[0].showLabels = True
                for key, value in change_spec.get("params", {}).items():
                    try:
                        setattr(target[0].labelClasses[0], key, value)
                    except AttributeError:
                        pass
        elif action == "export_layout":
            output_path = change_spec["output_path"]
            ext = os.path.splitext(output_path)[1].lower()
            if ext == ".pdf":
                arcpy.mapping.ExportToPDF(mxd, output_path)
            elif ext == ".png":
                arcpy.mapping.ExportToPNG(mxd, output_path)
            elif ext in (".jpg", ".jpeg"):
                arcpy.mapping.ExportToJPEG(mxd, output_path)
            elif ext in (".tiff", ".tif"):
                arcpy.mapping.ExportToTIFF(mxd, output_path)
            else:
                raise ValueError("不支援的 export 副檔名：" + str(ext))
            summary_parts.append("exported to " + output_path)
        ${gp_body}
        else:
            raise ValueError("unknown action: " + str(action))
        """
    )
def build_confirm_commit_code(change_spec: dict, dry_run: bool = False) -> str:
    gp_action_codes = {"buffer": _build_buffer_code(change_spec, commit=True), "clip": _build_clip_code(change_spec, commit=True), "intersection": _build_intersection_code(change_spec, commit=True), "set_north_arrow": _build_north_arrow_code(change_spec, commit=True), "set_scale_bar": _build_scale_bar_code(change_spec, commit=True), "set_legend": _build_legend_code(change_spec, commit=True)}
    gp_body = gp_action_codes.get(change_spec.get("action"), "")
    spec_repr = _safe_repr(change_spec)
    mxd_path_repr = _safe_repr(change_spec.get("_mxd_path", ""))
    action_body = _generate_action_body().replace("${gp_body}", gp_body)
    if dry_run:
        return Template(
            dedent(
                """
            import os
            ${helpers}
            change_spec = ${spec}
            mxd_path = ${mxd_path}
            mxd = arcpy.mapping.MapDocument(mxd_path)
            ${action_body}
            if unsupported:
                result = {"status": "dry_run", "preview": {"diff_summary": "", "unsupported_options": unsupported}, "commit_required_operations": []}
            else:
                result = {
                    "status": "dry_run",
                    "preview": {"diff_summary": ", ".join(summary_parts)},
                    "commit_required_operations": summary_parts,
                }
            set_result(result)
            """
            )
        ).substitute(spec=spec_repr, mxd_path=mxd_path_repr, action_body=action_body, helpers=_ADD_LYR_SOURCE_HELPERS)
    return Template(
        dedent(
            """
        import os, shutil, tempfile
        ${helpers}
        change_spec = ${spec}
        mxd_path = ${mxd_path}
        mxd = arcpy.mapping.MapDocument(mxd_path)
        ${action_body}
        tmp_dir = tempfile.mkdtemp()
        backup_path = mxd_path + ".bak"
        backed_up = False
        cleanup_backup = True
        try:
            tmp_path = os.path.join(tmp_dir, "commit.mxd")
            mxd.saveACopy(tmp_path)
            del mxd
            if os.path.exists(mxd_path):
                shutil.copy2(mxd_path, backup_path)
                backed_up = True
                os.remove(mxd_path)
            os.rename(tmp_path, mxd_path)
        except Exception as exc:
            if backed_up:
                try:
                    shutil.copy2(backup_path, mxd_path)
                except Exception:
                    pass
                raise
            raise
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)
            if backed_up and cleanup_backup and os.path.exists(backup_path):
                os.remove(backup_path)
        set_result({"success": True})
        """
        )
    ).substitute(spec=spec_repr, mxd_path=mxd_path_repr, action_body=action_body, helpers=_ADD_LYR_SOURCE_HELPERS)
