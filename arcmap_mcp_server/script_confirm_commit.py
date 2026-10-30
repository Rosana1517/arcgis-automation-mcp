# -*- coding: utf-8 -*-
"""confirm_commit 腳本模板（從 scripts.py 拆出維持 300 行上限）。

build_confirm_commit_code() 組出 confirm_commit 用的 ArcPy 腳本：載入 MXD、
套用 action、把修改安全地換回原檔（先備份再 rename，失敗還原）。
_generate_action_body() 是它共用的 action 分派本文（與 propose 版本平行、
但不帶 preview 匯出）。

⚠️ 模板一律用 string.Template（${name}）而不是 %-formatting：模板內容是
Python 2 腳本，裡面本來就有大量 "...%s" % value，用 %-formatting 組裝時外層會把
那些 %s 當成自己的佔位符，實測讓 build_propose_change_code 與
build_confirm_commit_code 每次呼叫都丟 TypeError。模板不含 $，Template 沒這問題。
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
    _ADD_LYR_SOURCE_HELPERS,
    _safe_repr,
)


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
        # 2026-10-23 真機實證（相對路徑污染）：saveACopy 到暫存目錄時，ArcMap
        # 會按「暫存檔位置」重算相對路徑；rename 回原位後所有圖層 dataSource
        # 被污染成 ..\\..\\Desktop\\Project 2\\... 形態，且每輪開+存再累加一層，
        # 後續 GP action 走 ListLayers→dataSource 即 ERROR 000732。關閉相對
        # 路徑儲存、改存絕對路徑。tests/realmachine_*.py 驗收腳本早已一律
        # relativePaths=False，產品路徑自此補上（見 arcpy_legacy_adapter 同修）。
        mxd.relativePaths = False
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
