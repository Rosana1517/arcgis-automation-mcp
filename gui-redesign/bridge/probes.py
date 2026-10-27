# -*- coding: utf-8 -*-
"""真機探針：環境探測（自 service.py 遷出）與地圖狀態快照（地圖感知面板數據源）。

安全官護欄（security-audit-2026-10-18.md · C1/G-A9）：
- .mxd 路徑只接受環境變數/固定預設種子，**永不接受使用者入參或圖層
  dataSource**（否則構成路徑穿越 → 任意 arcpy.MapDocument）；
- 響應只含 basename 與聚合計數，絕對路徑一律不外洩；
- 響應預算上限（MAX_LAYERS）；TTL 快取 60s，探針失敗降級不拋、不阻塞主鏈；
- 子行程 timeout 上限 MAPSTATE_TIMEOUT_S，冷啟動不會卡死橋接服務。
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

BRIDGE_DIR = Path(__file__).resolve().parent
REPO_ROOT = BRIDGE_DIR.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from arcmap_mcp_server.runner import run_in_arcmap  # noqa: E402
from arcmap_mcp_server.script_helpers import _safe_repr  # noqa: E402

MAPSTATE_TTL_S = 60
MAPSTATE_TIMEOUT_S = 60
MAX_LAYERS = 200  # 響應預算：超出截斷並標記 truncated

_ARCPY_PROBE = (
    "import json, arcpy\n"
    "info = arcpy.GetInstallInfo()\n"
    "print(json.dumps({"
    "'arcpy_version': info.get('Version'),"
    "'product': arcpy.ProductInfo(),"
    "'check': arcpy.CheckProduct('ArcInfo')"
    "}))"
)

# 地圖狀態探針在 ArcMap Python 2.7 跑的腳本：每圖層取 名稱/類型/資料數/坐標系。
# 每層的 GetCount/Describe 都包 try——一層失敗只讓該層欄位為 null，不中斷全域。
_MAPSTATE_CODE = """
mxd = arcpy.mapping.MapDocument(%s)
out = {"data_frames": [], "layers": []}
for df in arcpy.mapping.ListDataFrames(mxd):
    out["data_frames"].append(df.name)
    for lyr in arcpy.mapping.ListLayers(mxd, "", df):
        info = {"name": lyr.name, "kind": "other",
                "data_source": None, "feature_count": None,
                "srs_wkid": None, "broken": False}
        try:
            if getattr(lyr, "isGroupLayer", False):
                info["kind"] = "group"
            elif getattr(lyr, "isFeatureLayer", False):
                info["kind"] = "feature"
            else:
                info["kind"] = "table"
            info["broken"] = bool(getattr(lyr, "isBroken", False))
            ds = getattr(lyr, "dataSource", None)
            if ds:
                info["data_source"] = ds
                if info["kind"] == "feature":
                    try:
                        info["feature_count"] = int(
                            arcpy.GetCount_management(ds).getOutput(0))
                    except Exception:
                        pass
                    try:
                        sr = arcpy.Describe(ds).spatialReference
                        if sr is not None and int(getattr(sr, "factoryCode", 0) or 0):
                            info["srs_wkid"] = int(sr.factoryCode)
                    except Exception:
                        pass
        except Exception:
            pass
        out["layers"].append(info)
set_result(out)
"""


def _sub_env() -> dict:
    keep = ("SYSTEMROOT", "WINDIR", "COMSPEC", "TEMP", "TMP", "USERPROFILE")
    return {k: v for k, v in os.environ.items() if k in keep}


def probe_environment(profile) -> dict:
    """（自 service.py 原樣遷出）以 ArcMap python 子行程探測 arcpy 版本/授權。"""
    env = {
        "status": "unavailable",
        "backend": getattr(profile, "backend", None),
        "python_executable": getattr(profile, "python_executable", None),
        "arcpy_available": getattr(profile, "arcpy_available", False),
        "evidence": "real_machine",
        "arcpy_version": None,
        "product": None,
        "license_check": None,
        "sampled_at": None,
    }
    if env["arcpy_available"] and env["python_executable"]:
        env["status"] = "ready"
        try:
            proc = subprocess.run(
                [env["python_executable"], "-c", _ARCPY_PROBE],
                capture_output=True, text=True, timeout=120, env=_sub_env())
            if proc.returncode == 0 and proc.stdout.strip():
                data = json.loads(proc.stdout.strip().splitlines()[-1])
                env.update(data)
                env["sampled_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        except Exception as exc:
            env["status"] = "degraded"
            env["probe_error"] = "%s: %s" % (type(exc).__name__, exc)
    return env


def normalize_layers(raw: dict, cap: int = MAX_LAYERS) -> dict:
    """把探針原始輸出正規化為 GUI 可渲染的形狀（純函式，可單測）。

    - data_source 只保留 basename（絕對路徑不外洩）；
    - 重複數據源 = 標準化後的 data_source 分組（大小寫/分隔符归一化）；
    - 截斷至 cap 層並標記 truncated；dominant srs = 出現最多的 wkid。
    """
    layers_raw = [l for l in (raw.get("layers") or []) if isinstance(l, dict)]
    groups: dict[str, list[str]] = {}
    prepared = []
    for item in layers_raw:
        source = item.get("data_source") or None
        norm = os.path.normcase(os.path.normpath(source)) if source else None
        prepared.append({
            "name": str(item.get("name") or "—"),
            "kind": str(item.get("kind") or "other"),
            "feature_count": item.get("feature_count") if isinstance(item.get("feature_count"), int) else None,
            "srs_wkid": item.get("srs_wkid") if isinstance(item.get("srs_wkid"), int) else None,
            "source": os.path.basename(source) if source else None,
            "_norm": norm,
            "broken": bool(item.get("broken")),
        })
        if norm:
            groups.setdefault(norm, []).append(str(item.get("name") or ""))

    dup_names = set()
    for members in groups.values():
        if len(members) > 1:
            dup_names.update(members)
    for layer in prepared:
        warnings = []
        if layer["name"] in dup_names:
            warnings.append("duplicate_source")
        if layer["broken"] or (layer["kind"] == "feature" and not layer["source"]):
            warnings.append("source_missing")
        if layer["kind"] == "feature" and not layer["srs_wkid"] and not layer["broken"]:
            warnings.append("srs_missing")
        layer["warning"] = warnings[0] if warnings else None
        del layer["_norm"]
        del layer["broken"]

    truncated = len(prepared) > cap
    shown = prepared[:cap]
    wkid_counts: dict[int, int] = {}
    features = 0
    for layer in shown:
        if isinstance(layer["srs_wkid"], int):
            wkid_counts[layer["srs_wkid"]] = wkid_counts.get(layer["srs_wkid"], 0) + 1
        if isinstance(layer["feature_count"], int):
            features += layer["feature_count"]
    dominant = max(wkid_counts, key=lambda k: wkid_counts[k]) if wkid_counts else None
    dup_layers = sum(1 for l in shown if l["warning"] == "duplicate_source")
    return {
        "layers": shown,
        "truncated": truncated,
        "totals": {
            "layers": len(shown),
            "features": features,
            "duplicates": dup_layers,
        },
        "srs": {"wkid": dominant},
    }


def layer_facts(snapshot: dict | None) -> dict:
    """地圖快照 → {input_layer 別名: {feature_count, srs_wkid, dominant_srs_wkid}}。

    快照的 layer source 只有 basename，這裡同時掛 basename 與去副檔名 stem，
    讓 workspace 絕對路徑的 input_layer 也能匹配上。取不到快照就空表——
    風險判定降級為檔案系統級，不為了湊 warn 去觸發真機探針。
    """
    if not snapshot or snapshot.get("status") != "ok":
        return {}
    dominant = (snapshot.get("srs") or {}).get("wkid")
    facts: dict = {}
    for layer in snapshot.get("layers") or []:
        source = layer.get("source")
        if not source:
            continue
        stem = os.path.splitext(os.path.basename(source))[0]
        fact = {
            "feature_count": layer.get("feature_count"),
            "srs_wkid": layer.get("srs_wkid"),
            "dominant_srs_wkid": dominant if isinstance(dominant, int) else None,
        }
        for key in (source, os.path.basename(source), stem):
            existing = facts.setdefault(key, {})
            existing.update({k: v for k, v in fact.items() if v is not None})
    return facts


class MapStateProbe:
    """帶 TTL 的地圖狀態快照；任何失敗都降級為 status!=ok，絕不拋出。"""

    def __init__(self, mxd_path: Path | None, python_exe: str | None):
        self._mxd = Path(mxd_path) if mxd_path else None
        self._python = python_exe
        self._cache: dict | None = None
        self._cache_at = 0.0
        self._last_ok: dict | None = None

    def _resolve_mxd(self) -> Path | None:
        env_path = os.environ.get("ARCGIS_MAPSTATE_MXD")
        if env_path:
            candidate = Path(env_path)
            return candidate if candidate.is_file() else None
        if self._mxd and self._mxd.is_file():
            return self._mxd
        return None

    @staticmethod
    def _unavailable(reason: str) -> dict:
        return {"status": "unavailable", "error": reason, "layers": [],
                "totals": {"layers": 0, "features": 0, "duplicates": 0},
                "srs": {"wkid": None}, "data_frames": [], "sampled_at": None}

    @staticmethod
    def _degraded(reason: str) -> dict:
        return {"status": "degraded", "error": reason, "layers": [],
                "totals": {"layers": 0, "features": 0, "duplicates": 0},
                "srs": {"wkid": None}, "data_frames": [], "sampled_at": None}

    def _sample(self) -> dict:
        mxd = self._resolve_mxd()
        if mxd is None:
            return self._unavailable("no_project")
        if not self._python:
            return self._unavailable("no_arcpy_python")
        code = _MAPSTATE_CODE % _safe_repr(str(mxd))
        try:
            # 走 MCP server 同一条真機驗證過的執行通道（run_in_arcmap 負責
            # set_result 注入/臨時工作區/結構化結果），不另造裸 -c 子行程。
            result = run_in_arcmap(
                code, python_exe=self._python, timeout_seconds=MAPSTATE_TIMEOUT_S)
        except Exception as exc:
            return self._degraded("%s: %s" % (type(exc).__name__, exc))
        if result.status != "success" or not isinstance(result.data, dict):
            err = result.error if isinstance(result.error, dict) else {}
            return self._degraded(str(err.get("message") or result.error or "mapstate probe failed"))
        raw = result.data
        normalized = normalize_layers(raw)
        snapshot = {
            "status": "ok",
            "error": None,
            "sampled_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "mxd": os.path.basename(str(mxd)),
            "data_frames": raw.get("data_frames") or [],
            "totals": normalized["totals"],
            "srs": normalized["srs"],
            "layers": normalized["layers"],
            "truncated": normalized["truncated"],
        }
        return snapshot

    def snapshot(self) -> dict:
        """TTL 內的快照直接回快取；過期才重新取樣。失敗附上次成功快照。"""
        now = time.time()
        if self._cache is not None and now - self._cache_at < MAPSTATE_TTL_S:
            cached = dict(self._cache)
            cached["cache_age_s"] = int(now - self._cache_at)
            return cached
        snapshot = self._sample()
        if snapshot.get("status") == "ok":
            self._last_ok = snapshot
            self._cache, self._cache_at = snapshot, now
        else:
            degraded = dict(snapshot)
            if self._last_ok is not None:
                stale = dict(self._last_ok)
                stale["status"] = "degraded"
                stale["error"] = snapshot.get("error")
                stale["stale"] = True
                degraded = stale
            self._cache, self._cache_at = degraded, now
        out = dict(self._cache)
        out["cache_age_s"] = 0 if snapshot.get("status") == "ok" else int(now - self._cache_at)
        return out

    def facts_if_cached(self) -> dict:
        """只在已有新鮮快取時給圖層事實；永不觸發取樣（plan 不該被冷啟動拖慢）。"""
        if self._cache is None or time.time() - self._cache_at >= MAPSTATE_TTL_S:
            return {}
        return layer_facts(self._cache)
