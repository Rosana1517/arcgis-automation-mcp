"""QGIS adapter（雙棲 Phase 2 MVP）：實作 GISAdapter 的 buffer/clip/intersection。

設計見 deliverables/gstack/dual-engine-qgis-arcgis-plan-2026-10-26.md。
- 以 qgis_process 為運算核心（qgis_geoprocessing 後端），零 FlexNet 授權。
- 複用 distance_contract（D-019）與 workspace_paths（SA-01/D-018）兩套既有契約。
- 本 MVP 操作「資料層」（shp/gpkg 等 OGR 可讀格式）的路徑，不編輯 .qgs 專案本體
  （專案/版面對等為 Phase 4）。read_state 以 best-effort 從 .qgs 取圖層名。
- 真機驗證（實跑出成果檔）待 QGIS 乾淨重裝後補；本機 QGIS 安裝不完整。

preview/commit 契約與 legacy adapter 一致：呼叫端（mcp_tools）在預覽模式會把
output_path 改寫成隔離暫存路徑，故 propose 不落地正式產物；confirm 寫正式
output_path 並拒絕覆寫既有輸出（SPEC S2）。
"""
from __future__ import annotations

import os
import re
import tempfile
from typing import Any, Callable, List

from arcgis_automation.distance_contract import canonicalize_distance
from arcgis_automation.adapters.qgis_geoprocessing import (
    QgisBackendError,
    build_buffer_argv,
    build_clip_argv,
    build_intersection_argv,
    build_reproject_argv,
    resolve_qgis_process,
    run_algorithm,
)
from arcgis_automation.workspace_paths import ensure_path_within_workspace

_SUPPORTED_ACTIONS = frozenset({"buffer", "clip", "intersection"})

# 地理座標（度）資料做公尺緩衝前要先投影到的公尺制 CRS。本專案資料為台灣 TWD97，
# 預設 EPSG:3826（TWD97/TM2）；可用 change_spec["projected_crs"] 或環境變數
# ARCGIS_BUFFER_PROJECTED_CRS 覆寫。
DEFAULT_PROJECTED_CRS = "EPSG:3826"
_PROJECTED_CRS_ENV_VAR = "ARCGIS_BUFFER_PROJECTED_CRS"

# 各 action 的必填欄位（除 output_path 外），與 arcpy change_spec 對齊。
_REQUIRED_INPUTS = {
    "buffer": ("input_layer",),
    "clip": ("input_features", "clip_features"),
    "intersection": ("input_features", "join_features"),
}

_LAYERNAME_RE = re.compile(r"<layername>(.*?)</layername>", re.IGNORECASE | re.DOTALL)


class UnsupportedActionError(ValueError):
    """change_spec 的 action 不在 QGIS MVP 支援範圍內。"""


class QgisAdapter:
    def __init__(
        self,
        qgis_root: str | None = None,
        resolve_exe: Callable[..., str] = resolve_qgis_process,
        run_algo: Callable[[List[str]], dict] = run_algorithm,
    ) -> None:
        self._qgis_root = qgis_root
        self._resolve_exe = resolve_exe
        self._run_algo = run_algo

    # ── GISAdapter ────────────────────────────────────────────────────────
    def read_state(self, project_path: str) -> dict[str, Any]:
        return {
            "supported_actions": sorted(_SUPPORTED_ACTIONS),
            "layers": self._list_layers(project_path),
            "data_frames": [],
        }

    def propose_change(
        self, project_path: str, change_spec: dict[str, Any], preview_path: str
    ) -> dict[str, Any]:
        action = self._require_supported(change_spec)
        inputs, output = self._resolve_paths(change_spec)
        preview_output = self._preview_output(change_spec, preview_path, output)
        summary = self._execute(action, change_spec, inputs, preview_output)
        return {"success": True, "diff_summary": summary, "unsupported_options": []}

    def confirm_commit(self, project_path: str, change_spec: dict[str, Any]) -> dict[str, Any]:
        action = self._require_supported(change_spec)
        inputs, output = self._resolve_paths(change_spec)
        if os.path.exists(output):
            raise QgisBackendError("輸出已存在，提交拒絕覆寫（SPEC S2）：%s" % output)
        summary = self._execute(action, change_spec, inputs, output)
        return {"success": True, "diff_summary": summary}

    # ── 內部 ──────────────────────────────────────────────────────────────
    def _require_supported(self, change_spec: dict[str, Any]) -> str:
        action = change_spec.get("action")
        if action not in _SUPPORTED_ACTIONS:
            raise UnsupportedActionError(
                "QGIS MVP 不支援 action '%s'（支援：%s）"
                % (action, sorted(_SUPPORTED_ACTIONS)))
        return action

    def _resolve_paths(self, change_spec: dict[str, Any]) -> tuple[dict[str, str], str]:
        """驗證並回傳（輸入路徑 dict、output_path）；路徑一律限制在工作區內。"""
        action = change_spec["action"]
        inputs: dict[str, str] = {}
        for key in _REQUIRED_INPUTS[action]:
            if key not in change_spec:
                raise ValueError("action '%s' 缺少必填欄位：%s" % (action, key))
            inputs[key] = ensure_path_within_workspace(
                change_spec[key], role=key, require_path_like=True)
        if "output_path" not in change_spec:
            raise ValueError("action '%s' 缺少 output_path" % action)
        output = ensure_path_within_workspace(change_spec["output_path"], role="output_path")
        return inputs, output

    def _preview_output(self, change_spec, preview_path: str, output: str) -> str:
        """預覽模式的落點：呼叫端改寫過的 _preview_output_path 優先，否則沿用 output。"""
        return change_spec.get("_preview_output_path") or output

    def _execute(self, action, change_spec, inputs: dict[str, str], output: str) -> str:
        exe = self._resolve_exe(self._qgis_root) if self._qgis_root else self._resolve_exe()
        if action == "buffer":
            distance = canonicalize_distance(change_spec.get("distance", "100 Meters"))
            units = distance["value"] * (1000 if distance["unit"] == "Kilometers" else 1)
            src = inputs["input_layer"]
            reprojected_to = None
            if self._is_geographic(src):
                # 地理座標：DISTANCE 會被當「度」，必須先投影到公尺制 CRS 再切。
                reprojected_to = (change_spec.get("projected_crs")
                                  or os.environ.get(_PROJECTED_CRS_ENV_VAR)
                                  or DEFAULT_PROJECTED_CRS)
                tmp = os.path.join(tempfile.mkdtemp(prefix="qgis-reproj-"), "reproj.shp")
                self._run_algo(build_reproject_argv(exe, src, tmp, reprojected_to))
                src = tmp
            self._run_algo(build_buffer_argv(exe, src, output, units))
            note = " (reprojected to %s)" % reprojected_to if reprojected_to else ""
            return "buffer %s -> %s (distance=%s %s)%s" % (
                inputs["input_layer"], output, distance["value"], distance["unit"], note)
        if action == "clip":
            argv = build_clip_argv(exe, inputs["input_features"], inputs["clip_features"], output)
            self._run_algo(argv)
            return "clip %s by %s -> %s" % (
                inputs["input_features"], inputs["clip_features"], output)
        # intersection
        argv = build_intersection_argv(
            exe, inputs["input_features"], inputs["join_features"], output)
        self._run_algo(argv)
        return "intersection %s & %s -> %s" % (
            inputs["input_features"], inputs["join_features"], output)

    def _is_geographic(self, path: str) -> bool:
        """輸入是否為地理座標系（度）。MVP 只讀 shapefile 的 .prj（ESRI WKT）：
        GEOGCS 開頭＝地理、PROJCS 開頭＝投影。非 .shp 或讀不到視為投影（不額外投影）。"""
        if os.path.splitext(path)[1].lower() != ".shp":
            return False
        prj = os.path.splitext(path)[0] + ".prj"
        try:
            with open(prj, "r", encoding="utf-8", errors="replace") as fh:
                text = fh.read().strip().upper()
        except OSError:
            return False
        return text.startswith("GEOGCS")

    def _list_layers(self, project_path: str) -> list[str]:
        """best-effort：從 .qgs（純 XML）取 <layername>；非 .qgs 或讀取失敗回 []。"""
        if not project_path or os.path.splitext(project_path)[1].lower() != ".qgs":
            return []
        try:
            with open(project_path, "r", encoding="utf-8", errors="replace") as fh:
                text = fh.read()
        except OSError:
            return []
        return [m.strip() for m in _LAYERNAME_RE.findall(text) if m.strip()]
