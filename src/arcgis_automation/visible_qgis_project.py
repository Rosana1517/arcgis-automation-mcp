# -*- coding: utf-8 -*-
"""可見模式的「專案」決策：要開哪一個、以及關窗時有沒有東西被丟掉。

獨立成一支的理由：這是**產品語意**（使用者的專案檔會被怎麼對待），不是
「怎麼開 QGIS」的技術細節。塞進 `workflow/service.py` 或 `visible_qgis.py`
都會讓那兩支超過 300 行；而這裡不需要 QGIS、不需要行程，只是路徑與字串判斷。

**核心承諾：絕不寫回使用者的專案檔。** QGIS 存檔會用當前版本把整份專案重寫
一遍，之後用舊版 QGIS 可能就打不開——自動化工具不該替使用者做這種不可逆的
格式升級。代價是「有變更被丟棄」必須誠實回報（見 `discard_notice`），
不能讓使用者以為東西存好了。
"""
from __future__ import annotations

import os

from arcgis_automation.visible_qgis_env import VisibleQgisError

__all__ = ["PROJECT_EXT", "discard_notice", "ready_timeout_hint", "resolve_project_path"]

PROJECT_EXT = (".qgs", ".qgz")


def _looks_like_qgis_project(path: str) -> bool:
    """粗檢「這是不是 QGIS 專案檔」，不做完整解析。

    為什麼要檢（2026-11-01 實測踩到）：專案檔壞掉時 QGIS **不會**執行
    `--code`，而是彈一個「無法開啟專案」的 modal 把啟動卡住——driver 一句話
    都跑不到，host 只能等到 60 秒逾時，然後報一句「可能是版本不支援 --code」，
    完全誤導。先看一眼檔頭，當場給出正確的錯。
    """
    try:
        if path.lower().endswith(".qgz"):
            import zipfile
            if not zipfile.is_zipfile(path):
                return False
            with zipfile.ZipFile(path) as archive:
                return any(n.lower().endswith(".qgs") for n in archive.namelist())
        with open(path, "rb") as handle:
            return b"<qgis" in handle.read(8192)
    except (OSError, ValueError):
        return False


def resolve_project_path(project_path: str) -> str:
    """回傳要交給 QGIS 的專案絕對路徑；空字串＝開空白專案。

    只擋「必然失敗」的情況（副檔名不對、檔案不存在、不是專案檔）——真正的
    載入成敗由握手判定（`visible_qgis.QgisVisibleSession._require_project_loaded`）。
    訊息要能直接顯示給使用者，所以講清楚「可見模式要的是什麼」。
    """
    if not project_path:
        return ""
    path = os.path.abspath(os.path.normpath(project_path))
    if not path.lower().endswith(PROJECT_EXT):
        raise VisibleQgisError(
            "可見模式要的是 QGIS 專案（.qgs／.qgz），不是 ArcGIS 的 .mxd／.aprx：%s"
            % path)
    if not os.path.isfile(path):
        raise VisibleQgisError("找不到 QGIS 專案檔：%s" % path)
    if not _looks_like_qgis_project(path):
        raise VisibleQgisError(
            "這個檔不像 QGIS 專案（讀不到 <qgis> 根節點）：%s——QGIS 會停在"
            "「無法開啟專案」的對話框，指令一個都送不進去" % path)
    return path


def ready_timeout_hint(project_path: str) -> str:
    """握手逾時時補一句：有指定專案的話，最可能的原因跟空白專案不一樣。"""
    if not project_path:
        return ""
    return ("；也可能 QGIS 停在「無法開啟專案」的對話框上——該專案也許由更新"
            "版本的 QGIS 寫出")


def discard_notice(state: dict) -> str:
    """把 driver 的 shutdown 回報轉成一句給使用者看的話；沒事就回空字串。

    只有真的 dirty 才講——沒改東西也跳一則警告，等於訓練使用者忽略警告。
    """
    project = (state or {}).get("project") or {}
    if not project.get("dirty"):
        return ""
    return ("QGIS 已關閉；你在視窗裡做的變更沒有存回 %s（自動化不改寫原專案檔）。"
            % (project.get("file") or "該專案"))
