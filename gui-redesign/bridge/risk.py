# -*- coding: utf-8 -*-
"""執行前風險評估——借鑑 GeoAIChat「三層安全」的呈現層。

安全官護欄（deliverables/gstack/raw/security-audit-2026-10-18.md · C2/G-A2）：
- 風險一律在服務端計算；前端送來的任何 risk 欄位都是不可信输入，直接丟棄；
- 每次評估產出「規則版本 + 規則指紋 sha256」，隨 plan/execute 進審計，
  讓「為什麼是這個等級」可重現、可審計；
- danger 級的 typed confirmation 不在本模块判定——本模块只負責算等級，
  確認收口在 service.execute_async（應用層），兩邊分開便於單測。
"""
from __future__ import annotations

import hashlib
import os

from arcgis_automation.workspace_paths import is_path_like, is_path_within

RISK_RULES_VERSION = "1.1"

_LEVEL_ORDER = {"info": 0, "warn": 1, "danger": 2}

# 大資料量警告門檻（要素數）：超過即 warn——真機 GP 時間與記憶體壓力肉眼可見。
_LARGE_INPUT_FEATURES = 50000

# 地理資料庫副檔名（存在性判定的庫內 FC 特判用；與 legacy/pro/MCP/GUI 各層
# 的拒絕清單同一組字面值）。.accdb 在 ArcGIS Desktop 10.4.1 不存在，但仍列
# 入——庫內路徑的存在性語意對三者一致，格式否定不在本模組職責（真機執行時
# 由 arcpy 報錯，ARCPY_EXECUTION_ERROR）。
_LIBRARY_EXTS = (".mdb", ".gdb", ".accdb")


def _rules_fingerprint() -> str:
    """規則內容指紋：版本 + 門檻 + 全部判定條件的穩定序列化。"""
    basis = "|".join([
        "v=%s" % RISK_RULES_VERSION,
        "large_features>=%d" % _LARGE_INPUT_FEATURES,
        "danger:output_exists",
        "danger:output_outside_workspace",
        "danger:input_missing",
        "danger:project_missing",
        "warn:gdb_output",
        "warn:srs_mismatch",
        "warn:large_input",
        "warn:kml_gdb_output",
        "input_missing:library_root_only",
    ])
    return hashlib.sha256(basis.encode("utf-8")).hexdigest()[:16]


def _input_layer_missing(path):
    """路徑形態的 input_layer 是否「不存在」——地理資料庫內 FC 特判。

    os.path.exists 對「庫根目錄」（…\\foo.gdb）為 True、對「庫內要素類」
    （…\\foo.gdb\\Placemarks\\Polylines）必為 False——而 arcpy.Exists 兩者皆真。
    純 Py3 端無從判定庫內 FC 存在性，故庫內路徑只驗庫根：庫根在，就假定 FC
    「待真機驗證」（執行期 worker 的 Buffer_analysis 會由 arcpy 把關，缺 FC
    即 ARCPY_EXECUTION_ERROR，不會靜靜通過）；庫根不在，一樣升 danger。
    """
    if not path:
        return False
    prefix = "\\\\" if path.startswith("\\\\") else ""
    parts = [p for p in path.replace("/", "\\").split("\\") if p]
    for i in range(len(parts) - 1, -1, -1):
        low = parts[i].lower()
        if any(low.endswith(ext) for ext in _LIBRARY_EXTS):
            root = prefix + "\\".join(parts[: i + 1])
            return not os.path.exists(root)
    return not os.path.exists(path)


def _bump(level: str, current: str) -> str:
    return level if _LEVEL_ORDER[level] > _LEVEL_ORDER[current] else current


def assess_risk(arguments: dict, workspace_root, layer_facts: dict | None = None,
                tool: str = "buffer") -> dict:
    """對一組任務引數做執行前風險分級。

    tool — "buffer"（input_layer / output_path / distance）或
        "kml_export"（project_path / layer / output_path）。
    workspace_root — 工作區政策根（None 時讀環境變數；輸出在界外即 danger）。
    layer_facts — 可選 {input_layer: {feature_count, srs_wkid, dominant_srs_wkid}}，
        來自 mapstate 快取（probes.MapStateProbe）；沒有快照時只做檔案系統級判定。
        僅 buffer 分支使用（kml 的 layer 是 mxd 內的 bare 圖層名，不對應檔案）。

    回傳 {level, reasons, affected_inputs, affected_outputs, rules_version, rules_sha256}。
    affected_inputs 只露 basename（B3：受影響清單的檔案路徑截斷）；
    affected_outputs 的 path 是使用者自己填進表單的值，原樣回顯。

    輸入存在性（v1.1 起）：地理資料庫內的 FC（…\\foo.gdb\\FC）不做 os.path
    判定——它對庫內路徑恆 False，會把 KML 匯入產物等合法輸入誤升 danger；
    改為只驗庫根，FC 存在性留給執行期 arcpy（見 _input_layer_missing）。
    """
    if tool == "kml_export":
        return _assess_kml_risk(arguments, workspace_root)
    input_layer = str(arguments.get("input_layer") or "")
    output_path = str(arguments.get("output_path") or "")
    level = "info"
    reasons: list[str] = []

    output_exists = bool(output_path) and os.path.exists(output_path)
    if output_exists:
        level = _bump("danger", level)
        reasons.append("輸出路徑已存在——真機閘門將拒絕執行（OUTPUT_EXISTS）或覆寫既有檔案")
    if output_path and not is_path_within(workspace_root, output_path):
        level = _bump("danger", level)
        reasons.append("輸出路徑在工作區邊界之外，違反路徑政策（SA-01/D-018）")
    if input_layer and is_path_like(input_layer) and _input_layer_missing(input_layer):
        level = _bump("danger", level)
        reasons.append("輸入圖層檔案不存在或尚未暫存至工作區")

    facts = (layer_facts or {}).get(input_layer) or {}
    feature_count = facts.get("feature_count")
    if isinstance(feature_count, int) and feature_count >= _LARGE_INPUT_FEATURES:
        level = _bump("warn", level)
        reasons.append("輸入要素數 %s ≥ %s，真機執行時間可能較長"
                       % (format(feature_count, ","), format(_LARGE_INPUT_FEATURES, ",")))
    dominant = facts.get("dominant_srs_wkid")
    own_srs = facts.get("srs_wkid")
    if isinstance(dominant, int) and isinstance(own_srs, int) and dominant != own_srs:
        level = _bump("warn", level)
        reasons.append("輸入坐標系（EPSG:%s）與地圖主要坐標系（EPSG:%s）不一致" % (own_srs, dominant))
    if ".gdb" in output_path.lower().replace("/", "\\"):
        level = _bump("warn", level)
        reasons.append("輸出路徑位於地理資料庫（.gdb）內，屬覆蓋類操作語義")

    return {
        "level": level,
        "reasons": reasons,
        "affected_inputs": [{
            "name": os.path.basename(input_layer) or input_layer or "—",
            "feature_count": feature_count if isinstance(feature_count, int) else None,
            "source": os.path.basename(input_layer) or None,
        }],
        "affected_outputs": [{"path": output_path, "exists": output_exists}],
        "rules_version": RISK_RULES_VERSION,
        "rules_sha256": _rules_fingerprint(),
    }


def _assess_kml_risk(arguments: dict, workspace_root) -> dict:
    """kml_export 的風險分級：project_path / layer / output_path。

    與 buffer 分支同構的檔案系統級判定，差別在「輸入」是 mxd 專案檔而非
    shapefile；layer 是 mxd 內的 bare 圖層名（不對應檔案系統位置），故不做
    exists 檢查（存在性由真機 worker 在執行時驗證）。
    """
    project_path = str(arguments.get("project_path") or "")
    layer = str(arguments.get("layer") or "")
    output_path = str(arguments.get("output_path") or "")
    level = "info"
    reasons: list[str] = []

    output_exists = bool(output_path) and os.path.exists(output_path)
    if output_exists:
        level = _bump("danger", level)
        reasons.append("輸出路徑已存在——真機閘門將拒絕執行（OUTPUT_EXISTS）或覆寫既有檔案")
    if output_path and not is_path_within(workspace_root, output_path):
        level = _bump("danger", level)
        reasons.append("輸出路徑在工作區邊界之外，違反路徑政策（SA-01/D-018）")
    if project_path and not os.path.exists(project_path):
        level = _bump("danger", level)
        reasons.append("專案檔（mxd）不存在或尚未暫存至工作區")
    if ".gdb" in output_path.lower().replace("/", "\\"):
        level = _bump("warn", level)
        reasons.append("輸出路徑位於地理資料庫（.gdb）內——KML/KMZ 應輸出為獨立檔案")

    return {
        "level": level,
        "reasons": reasons,
        "affected_inputs": [{
            "name": os.path.basename(project_path) or project_path or "—",
            "feature_count": None,
            "source": layer or None,
        }],
        "affected_outputs": [{"path": output_path, "exists": output_exists}],
        "rules_version": RISK_RULES_VERSION,
        "rules_sha256": _rules_fingerprint(),
    }
