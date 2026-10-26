"""QGIS adapter（雙棲）：以 qgis_process 實作常用地理處理 action。

設計見 deliverables/gstack/dual-engine-qgis-arcgis-plan-2026-10-26.md。
- 以 qgis_process 為運算核心（qgis_geoprocessing 後端），零 FlexNet 授權。
- 複用 distance_contract（D-019）與 workspace_paths（SA-01/D-018）兩套既有契約。
- 操作「資料層」（shp/gpkg 等 OGR 格式）的路徑，不編輯 .qgs 專案本體（Phase 4）。
  read_state best-effort 從 .qgs 取圖層名。
- preview/commit 契約同 legacy：呼叫端（mcp_tools）預覽模式會把 output_path 改寫成
  隔離暫存，故 propose 不落地正式產物；confirm 寫正式 output_path 並拒覆寫（SPEC S2）。
"""
from __future__ import annotations

import os
import re
import tempfile
from typing import Any, Callable, List

from arcgis_automation.distance_contract import canonicalize_distance
from arcgis_automation.adapters.qgis_geoprocessing import (
    QgisBackendError,
    build_run_argv,
    resolve_qgis_process,
    run_algorithm,
)
from arcgis_automation.workspace_paths import ensure_path_within_workspace

# 地理座標（度）資料做公尺緩衝前要先投影到的公尺制 CRS。本專案為台灣 TWD97，
# 預設 EPSG:3826（TWD97/TM2）；可用 change_spec["projected_crs"] 或環境變數
# ARCGIS_BUFFER_PROJECTED_CRS 覆寫。
DEFAULT_PROJECTED_CRS = "EPSG:3826"
_PROJECTED_CRS_ENV_VAR = "ARCGIS_BUFFER_PROJECTED_CRS"

# 表驅動：action -> (QGIS 演算法, {change_spec 輸入欄位: QGIS 參數鍵})。
# buffer / reproject / spatial_join 需額外參數，於 _execute 特案處理。
_SIMPLE_ACTIONS = {
    "clip": ("native:clip", {"input_features": "INPUT", "clip_features": "OVERLAY"}),
    "intersection": ("native:intersection", {"input_features": "INPUT", "join_features": "OVERLAY"}),
    "union": ("native:union", {"input_features": "INPUT", "overlay_features": "OVERLAY"}),
    "difference": ("native:difference", {"input_features": "INPUT", "overlay_features": "OVERLAY"}),
    "dissolve": ("native:dissolve", {"input_features": "INPUT"}),
    "centroids": ("native:centroids", {"input_features": "INPUT"}),
    "export": ("native:savefeatures", {"input_features": "INPUT"}),
}
_SUPPORTED_ACTIONS = frozenset(
    set(_SIMPLE_ACTIONS) | {"buffer", "reproject", "spatial_join"})

_LAYERNAME_RE = re.compile(r"<layername>(.*?)</layername>", re.IGNORECASE | re.DOTALL)


class UnsupportedActionError(ValueError):
    """change_spec 的 action 不在 QGIS 支援範圍內。"""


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
        self._require_supported(change_spec)
        inputs, output = self._resolve_paths(change_spec)
        preview_output = change_spec.get("_preview_output_path") or output
        summary = self._execute(change_spec, inputs, preview_output)
        return {"success": True, "diff_summary": summary, "unsupported_options": []}

    def confirm_commit(self, project_path: str, change_spec: dict[str, Any]) -> dict[str, Any]:
        self._require_supported(change_spec)
        inputs, output = self._resolve_paths(change_spec)
        if os.path.exists(output):
            raise QgisBackendError("輸出已存在，提交拒絕覆寫（SPEC S2）：%s" % output)
        summary = self._execute(change_spec, inputs, output)
        return {"success": True, "diff_summary": summary}

    # ── 內部 ──────────────────────────────────────────────────────────────
    def _require_supported(self, change_spec: dict[str, Any]) -> str:
        action = change_spec.get("action")
        if action not in _SUPPORTED_ACTIONS:
            raise UnsupportedActionError(
                "QGIS 不支援 action '%s'（支援：%s）" % (action, sorted(_SUPPORTED_ACTIONS)))
        return action

    def _input_fields(self, action: str) -> tuple:
        if action == "buffer":
            return ("input_layer",)
        if action == "reproject":
            return ("input_features",)
        if action == "spatial_join":
            return ("input_features", "join_features")
        return tuple(_SIMPLE_ACTIONS[action][1].keys())

    def _resolve_paths(self, change_spec: dict[str, Any]) -> tuple[dict[str, str], str]:
        """驗證並回傳（輸入路徑 dict、output_path）；路徑一律限制在工作區內。"""
        action = change_spec["action"]
        inputs: dict[str, str] = {}
        for key in self._input_fields(action):
            if key not in change_spec:
                raise ValueError("action '%s' 缺少必填欄位：%s" % (action, key))
            inputs[key] = ensure_path_within_workspace(
                change_spec[key], role=key, require_path_like=True)
        if "output_path" not in change_spec:
            raise ValueError("action '%s' 缺少 output_path" % action)
        output = ensure_path_within_workspace(change_spec["output_path"], role="output_path")
        return inputs, output

    def _exe(self) -> str:
        return self._resolve_exe(self._qgis_root) if self._qgis_root else self._resolve_exe()

    def _execute(self, change_spec: dict[str, Any], inputs: dict[str, str], output: str) -> str:
        action = change_spec["action"]
        exe = self._exe()
        if action == "buffer":
            return self._run_buffer(exe, change_spec, inputs, output)
        if action == "reproject":
            target = change_spec.get("target_crs")
            if not target:
                raise ValueError("action 'reproject' 缺少 target_crs")
            self._run_algo(build_run_argv(exe, "native:reprojectlayer", {
                "INPUT": inputs["input_features"], "TARGET_CRS": target, "OUTPUT": output}))
            return "reproject %s -> %s (%s)" % (inputs["input_features"], output, target)
        if action == "spatial_join":
            self._run_algo(build_run_argv(exe, "native:joinattributesbylocation", {
                "INPUT": inputs["input_features"], "JOIN": inputs["join_features"],
                "PREDICATE": change_spec.get("predicate", 0),
                "METHOD": change_spec.get("method", 1), "OUTPUT": output}))
            return "spatial_join %s + %s -> %s" % (
                inputs["input_features"], inputs["join_features"], output)
        algo, inmap = _SIMPLE_ACTIONS[action]
        params = {qgis_param: inputs[field] for field, qgis_param in inmap.items()}
        if action == "dissolve" and change_spec.get("dissolve_field"):
            params["FIELD"] = change_spec["dissolve_field"]
        params["OUTPUT"] = output
        self._run_algo(build_run_argv(exe, algo, params))
        return "%s %s -> %s" % (action, " & ".join(inputs.values()), output)

    def _run_buffer(self, exe: str, change_spec: dict[str, Any],
                    inputs: dict[str, str], output: str) -> str:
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
            self._run_algo(build_run_argv(exe, "native:reprojectlayer", {
                "INPUT": src, "TARGET_CRS": reprojected_to, "OUTPUT": tmp}))
            src = tmp
        self._run_algo(build_run_argv(exe, "native:buffer", {
            "INPUT": src, "DISTANCE": units, "SEGMENTS": 8, "DISSOLVE": "false",
            "END_CAP_STYLE": 0, "JOIN_STYLE": 0, "MITER_LIMIT": 2, "OUTPUT": output}))
        note = " (reprojected to %s)" % reprojected_to if reprojected_to else ""
        return "buffer %s -> %s (distance=%s %s)%s" % (
            inputs["input_layer"], output, distance["value"], distance["unit"], note)

    def _is_geographic(self, path: str) -> bool:
        """輸入是否為地理座標系（度）。MVP 只讀 shapefile 的 .prj（ESRI WKT）：
        GEOGCS 開頭＝地理、PROJCS 開頭＝投影。非 .shp 或讀不到視為投影。"""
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
