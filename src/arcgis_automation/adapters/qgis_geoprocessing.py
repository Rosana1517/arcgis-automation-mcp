"""QGIS 地理處理後端（雙棲 Phase 2 MVP）：以 qgis_process 執行 buffer/clip/intersection。

設計見 deliverables/gstack/dual-engine-qgis-arcgis-plan-2026-10-26.md §5。
- argv 建構為純函式，可單元測試，不需安裝 QGIS。
- run_algorithm 的 subprocess runner 可注入，測試以替身驗證行為。
- 真機驗證（實際跑出成果檔）待 QGIS 乾淨重裝後補（本機 QGIS 安裝不完整）。

為何用 qgis_process 而非 ogr2ogr：native:buffer / native:intersection 直接對應，
ogr2ogr 需 SQLite dialect 的 ST_Buffer/ST_Intersection 較迂迴；clip 兩者皆可，
為一致性統一走 qgis_process。
"""
from __future__ import annotations

import os
import subprocess
from typing import Callable, List, Optional

from arcgis_automation.engine_selection import QGIS_EXECUTABLE_RELPATHS, detect_qgis

# qgis_process 在 standalone / OSGeo4W 安裝下的候選相對路徑。
# 從 engine_selection 的單一真相篩出 CLI 那幾個——漏掉
# `qgis_process-qgis-ltr.bat` 會讓 QGIS 3.44 LTR（正常安裝）被誤報「找不到」，
# 那是 2026-10-31 在本機實際踩到的情況。
_QGIS_PROCESS_RELPATHS = tuple(
    rel for rel in QGIS_EXECUTABLE_RELPATHS
    if os.path.basename(rel).startswith("qgis_process"))


class QgisBackendError(Exception):
    """QGIS 後端無法定位 qgis_process，或演算法執行失敗。"""


def resolve_qgis_process(
    qgis_root: Optional[str] = None,
    isfile: Callable[[str], bool] = os.path.isfile,
    detect_root: Callable[[], Optional[str]] = detect_qgis,
) -> str:
    """定位 qgis_process 可執行檔；找不到拋 QgisBackendError。root/isfile 可注入測試。"""
    root = qgis_root or detect_root()
    if not root:
        raise QgisBackendError("未偵測到 QGIS 安裝，無法定位 qgis_process。")
    for rel in _QGIS_PROCESS_RELPATHS:
        candidate = os.path.join(root, rel)
        if isfile(candidate):
            return candidate
    raise QgisBackendError("在 QGIS 安裝（%s）下找不到 qgis_process。" % root)


def build_buffer_argv(
    exe: str, input_path: str, output_path: str, distance_units: float,
    segments: int = 5, dissolve: bool = False,
) -> List[str]:
    """native:buffer 的 argv。DISTANCE 以圖層座標單位計（投影為公尺者即公尺）。"""
    return [
        exe, "run", "native:buffer", "--",
        "INPUT=%s" % input_path,
        "DISTANCE=%s" % distance_units,
        "SEGMENTS=%d" % segments,
        "DISSOLVE=%s" % ("true" if dissolve else "false"),
        "END_CAP_STYLE=0", "JOIN_STYLE=0", "MITER_LIMIT=2",
        "OUTPUT=%s" % output_path,
    ]


def build_run_argv(exe: str, algorithm: str, params: dict) -> List[str]:
    """通用 qgis_process argv：[exe, run, <algorithm>, --, K=V...]。

    表驅動多演算法用（union/difference/dissolve/centroids/savefeatures/
    joinattributesbylocation…），免得每個演算法各寫一個 build_*_argv。params 以
    插入順序輸出（dict 保序）。"""
    argv = [exe, "run", algorithm, "--"]
    for key, value in params.items():
        argv.append("%s=%s" % (key, value))
    return argv


def build_reproject_argv(exe: str, input_path: str, output_path: str, target_crs: str) -> List[str]:
    """native:reprojectlayer 的 argv：把輸入投影到 target_crs（如 EPSG:3826）。

    地理座標（度）資料要先投影到公尺制 CRS，native:buffer 的 DISTANCE 才是公尺。
    """
    return [
        exe, "run", "native:reprojectlayer", "--",
        "INPUT=%s" % input_path,
        "TARGET_CRS=%s" % target_crs,
        "OUTPUT=%s" % output_path,
    ]


def build_clip_argv(exe: str, input_path: str, overlay_path: str, output_path: str) -> List[str]:
    return [
        exe, "run", "native:clip", "--",
        "INPUT=%s" % input_path,
        "OVERLAY=%s" % overlay_path,
        "OUTPUT=%s" % output_path,
    ]


def build_intersection_argv(exe: str, input_path: str, overlay_path: str, output_path: str) -> List[str]:
    return [
        exe, "run", "native:intersection", "--",
        "INPUT=%s" % input_path,
        "OVERLAY=%s" % overlay_path,
        "OUTPUT=%s" % output_path,
    ]


def _decode_output(value) -> str:
    """把 qgis_process 的輸出轉成 str。

    **不能用 `text=True`**：那會用 `locale.getpreferredencoding()` 嚴格解碼，
    而 qgis_process 走的是 Windows console 碼頁。2026-10-31 實測（本機
    cp950 系統、`preferredencoding` 為 UTF-8）：中文路徑一出現在訊息裡，
    輸出就是 cp950 位元組（0xa6/0xb0…），UTF-8 嚴格解碼直接拋
    `UnicodeDecodeError`；而它**不在** `run_algorithm` 的 except 清單裡，
    會裸穿出去，呼叫端拿到的不是 `QgisBackendError` 而是無語意的
    UnicodeDecodeError——錯誤訊息反而全部消失。

    這裡是「顯示用文字」，所以最後一層才用 `replace`：
    寧可看到半個問號，也要保留前面可讀的診斷內容。
    """
    if isinstance(value, str):
        return value
    if not isinstance(value, (bytes, bytearray)):
        return "" if value is None else str(value)
    for encoding in ("utf-8", "mbcs", "cp950", "gbk"):
        try:
            return bytes(value).decode(encoding)
        except (UnicodeDecodeError, LookupError):
            continue
    return bytes(value).decode("utf-8", "replace")


def run_algorithm(
    argv: List[str],
    runner: Callable[..., subprocess.CompletedProcess] = subprocess.run,
    timeout_seconds: int = 300,
) -> dict:
    """執行 qgis_process argv，回傳結構化結果。runner 可注入（測試不需真的 QGIS）。

    qgis_process 成功時 returncode=0；非 0 視為失敗並保留 stderr 供診斷。
    stdin 用 DEVNULL：與 engine_router 探測同理，避免繼承 MCP 長連線 stdin 卡住。
    刻意**不傳 `text=True`**——改抓位元組自行解碼，理由見 `_decode_output`。
    """
    try:
        completed = runner(
            argv,
            capture_output=True,
            stdin=subprocess.DEVNULL,
            timeout=timeout_seconds,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise QgisBackendError("qgis_process 執行失敗：%s" % exc)
    stdout = _decode_output(completed.stdout)
    stderr = _decode_output(completed.stderr)
    if completed.returncode != 0:
        raise QgisBackendError(
            "qgis_process 回傳非零（%s）：%s"
            % (completed.returncode, stderr.strip()[:500]))
    return {
        "success": True,
        "returncode": completed.returncode,
        "stdout": stdout,
        "stderr": stderr,
    }
