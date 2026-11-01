"""QGIS adapter（雙棲）：以 qgis_process 實作常用地理處理 action。

設計見 deliverables/gstack/dual-engine-qgis-arcgis-plan-2026-10-26.md。
- 以 qgis_process 為運算核心（qgis_geoprocessing 後端），零 FlexNet 授權。
- 複用 distance_contract（D-019）與 workspace_paths（SA-01/D-018）兩套既有契約。
- 操作「資料層」（shp/gpkg 等 OGR 格式）的路徑，不編輯 .qgs 專案本體（Phase 4）。
  read_state best-effort 從 .qgs 取圖層名。
- preview/commit 契約：隔離責任在 adapter 自己（P0-1）——propose 一律寫到
  正式輸出同層的 `_qgis_preview/`，不依賴呼叫端是否設定 `_preview_output_path`；
  confirm 寫正式 output_path 並拒覆寫（SPEC S2）。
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
# 「把圖層掛進專案」只有可見模式做得到：qgis_process CLI 根本沒有專案概念，
# 它的產出是資料檔、不是圖層。ArcGIS 的 legacy adapter 一直支援 add_layer，
# QGIS 這邊漏了——後果是可見模式看不到圖層一層層出現（節點直接報「不支援
# action」），而那正是可見模式唯一的賣點。
_VISIBLE_PROJECT_ACTIONS = frozenset({"add_layer"})

_LAYERNAME_RE = re.compile(r"<layername>(.*?)</layername>", re.IGNORECASE | re.DOTALL)

# propose 的隔離目錄名（與 ArcGIS 的 `_arcgis_preview` 同構）。放在正式輸出同層，
# 因此必然仍在工作區邊界內（output_path 已先過 ensure_path_within_workspace）。
_PREVIEW_DIR_NAME = "_qgis_preview"


class UnsupportedActionError(ValueError):
    """change_spec 的 action 不在 QGIS 支援範圍內。"""


class QgisAdapter:
    def __init__(
        self,
        qgis_root: str | None = None,
        resolve_exe: Callable[..., str] = resolve_qgis_process,
        run_algo: Callable[[List[str]], dict] = run_algorithm,
        visible: Any = None,
    ) -> None:
        self._qgis_root = qgis_root
        self._resolve_exe = resolve_exe
        self._run_algo = run_algo
        # visible 給定時走「QGIS 視窗內執行」：參數完全相同，只換執行核心，
        # 所以可見模式與背景模式的成果必然一致（不存在兩套參數各寫一次）。
        self._visible = visible

    # ── GISAdapter ────────────────────────────────────────────────────────
    def _supported_actions(self) -> frozenset:
        """這個實例真的能做的動作——背景模式與可見模式不一樣。

        `read_state` 也用它回報能力：對外宣稱支援卻做不到，比不支援更糟。
        """
        if self._visible is not None:
            return _SUPPORTED_ACTIONS | _VISIBLE_PROJECT_ACTIONS
        return _SUPPORTED_ACTIONS

    def read_state(self, project_path: str) -> dict[str, Any]:
        return {
            "supported_actions": sorted(self._supported_actions()),
            "layers": self._list_layers(project_path),
            "data_frames": [],
        }

    def propose_change(
        self, project_path: str, change_spec: dict[str, Any], preview_path: str
    ) -> dict[str, Any]:
        """預覽一律寫到 adapter 自建的隔離目錄，永不觸碰正式 output_path。

        P0-1：隔離責任收進 adapter，不依賴呼叫端是否設定 `_preview_output_path`。
        MCP server 路徑（qgis_route.py）從不設該欄位，過去因此讓 propose 直接寫
        正式輸出，接著 confirm 被「拒絕覆寫」（SPEC S2）擋死，流程自相矛盾。
        """
        action = self._require_supported(change_spec)
        if action in _VISIBLE_PROJECT_ACTIONS:
            return self._add_layer(change_spec)
        inputs, output = self._resolve_paths(change_spec)
        preview_output = self._preview_output_for(output)
        summary = self._execute(change_spec, inputs, preview_output)
        return {
            "success": True,
            "diff_summary": summary,
            "unsupported_options": [],
            "preview_output_path": preview_output,
        }

    def _add_layer(self, change_spec: dict[str, Any]) -> dict[str, Any]:
        """把圖層掛進**可見模式的專案**——不產出資料檔，所以沒有 output_path。

        `propose` 在這裡就是「真的做」：可見模式下預覽與結果是同一個東西，
        圖層出現在面板上就是預覽。工作流節點本來也不得自行 `confirm_commit`
        （`WorkflowMCPTools` 會直接拋 `WorkflowCommitBlockedError`）。
        """
        path = change_spec.get("data_path") or change_spec.get("path")
        if not path:
            raise ValueError("action 'add_layer' 缺少 data_path")
        if not os.path.isfile(path):
            raise ValueError("add_layer 的 data_path 不存在：%s" % path)
        result = self._visible.add_layer(path, change_spec.get("layer") or "")
        return {
            "success": True,
            "diff_summary": "add_layer %s -> %s（專案現有 %d 層）" % (
                path, result.get("layer"), len(result.get("project_layers") or [])),
            "unsupported_options": [],
            "preview_output_path": "",
        }

    def confirm_commit(self, project_path: str, change_spec: dict[str, Any]) -> dict[str, Any]:
        action = self._require_supported(change_spec)
        if action in _VISIBLE_PROJECT_ACTIONS:
            # 圖層在 propose 時就已經進專案了；再加一次會變成兩層同名圖層。
            return {"success": True, "diff_summary": "add_layer 已在預覽階段完成"}
        inputs, output = self._resolve_paths(change_spec)
        if os.path.exists(output):
            raise QgisBackendError("輸出已存在，提交拒絕覆寫（SPEC S2）：%s" % output)
        summary = self._execute(change_spec, inputs, output)
        return {"success": True, "diff_summary": summary}

    # ── 內部 ──────────────────────────────────────────────────────────────
    def _require_supported(self, change_spec: dict[str, Any]) -> str:
        action = change_spec.get("action")
        supported = self._supported_actions()
        if action not in supported:
            raise UnsupportedActionError(
                "QGIS 不支援 action '%s'（支援：%s）" % (action, sorted(supported)))
        return str(action)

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

    def _preview_output_for(self, output: str) -> str:
        """回傳隔離的預覽輸出路徑（與 ArcGIS 的 `_arcgis_preview` 同構）。

        放在正式輸出的同層 `_qgis_preview/`：output 已通過工作區邊界檢查，故
        隔離目錄必在邊界內；重複 propose 只覆蓋同名檔、不在系統暫存累積。
        副檔名保持不變，qgis_process 才能依格式寫出（.shp 會一併產生
        .shx/.dbf/.prj 等同名側檔）。
        """
        absolute = os.path.abspath(output)
        preview_dir = os.path.join(os.path.dirname(absolute), _PREVIEW_DIR_NAME)
        os.makedirs(preview_dir, exist_ok=True)
        return os.path.join(preview_dir, os.path.basename(absolute))

    def _exe(self) -> str:
        return self._resolve_exe(self._qgis_root) if self._qgis_root else self._resolve_exe()

    def _run(self, algorithm: str, params: dict[str, Any]) -> None:
        """唯一的演算法執行點：參數只寫一次，兩種核心共用。

        可見模式完全不碰 `qgis_process`——同一次執行只有一個引擎版本，
        不會出現「GUI 與 CLI 是不同 build」的成果差異。
        """
        if self._visible is not None:
            self._visible.run_algorithm(algorithm, params)
            return
        self._run_algo(build_run_argv(self._exe(), algorithm, params))

    def _execute(self, change_spec: dict[str, Any], inputs: dict[str, str], output: str) -> str:
        action = change_spec["action"]
        if action == "buffer":
            return self._run_buffer(change_spec, inputs, output)
        if action == "reproject":
            target = change_spec.get("target_crs")
            if not target:
                raise ValueError("action 'reproject' 缺少 target_crs")
            self._run("native:reprojectlayer", {
                "INPUT": inputs["input_features"], "TARGET_CRS": target, "OUTPUT": output})
            return "reproject %s -> %s (%s)" % (inputs["input_features"], output, target)
        if action == "spatial_join":
            self._run("native:joinattributesbylocation", {
                "INPUT": inputs["input_features"], "JOIN": inputs["join_features"],
                "PREDICATE": change_spec.get("predicate", 0),
                "METHOD": change_spec.get("method", 1), "OUTPUT": output})
            return "spatial_join %s + %s -> %s" % (
                inputs["input_features"], inputs["join_features"], output)
        algo, inmap = _SIMPLE_ACTIONS[action]
        params = {qgis_param: inputs[field] for field, qgis_param in inmap.items()}
        if action == "dissolve" and change_spec.get("dissolve_field"):
            params["FIELD"] = change_spec["dissolve_field"]
        params["OUTPUT"] = output
        self._run(algo, params)
        return "%s %s -> %s" % (action, " & ".join(inputs.values()), output)

    def _run_buffer(self, change_spec: dict[str, Any],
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
            self._run("native:reprojectlayer", {
                "INPUT": src, "TARGET_CRS": reprojected_to, "OUTPUT": tmp})
            src = tmp
        self._run("native:buffer", {
            "INPUT": src, "DISTANCE": units, "SEGMENTS": 8, "DISSOLVE": "false",
            "END_CAP_STYLE": 0, "JOIN_STYLE": 0, "MITER_LIMIT": 2, "OUTPUT": output})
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
