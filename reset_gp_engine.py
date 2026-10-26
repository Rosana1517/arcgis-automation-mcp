# -*- coding: utf-8 -*-
"""GP 引擎卡死時的運維復原工具（非代碼修復）。

根因定位（見 deliverables/engineering-assurance/gp-hang-root-cause-and-mitigation-2026-10-26.md）：
ArcGIS 授權子系統（FlexNet 供應商守護進程 ARCGIS.exe，其父為 lmgrd.exe）會「間歇性」
在授權握手層級卡死，導致 Python 2.7 worker（legacy_bridge_worker.py）無限期阻塞。
這是外部 / 系統層問題，代碼層無法修授權伺服器本身；本工具只做「清除殘留的 ArcGIS
進程」這一件安全的事，給下一次呼叫一個乾淨的握手起點。

安全邊界（硬規則，不可繞過）：
- 預設 dry-run：只列出會被終止的進程，不實際殺任何東西。
- 只有顯式傳 --force 才終止進程。
- 絕對不會終止 lmgrd.exe / ARCGIS.exe（授權守護進程）——殺了它們授權直接全掛，
  反而更難復原。若懷疑守護進程本身無回應，請改用「重啟 ArcGIS License Manager
  服務」（見本檔案底部指引），不要靠本工具。

用法：
    python reset_gp_engine.py            # dry-run，列出目標進程
    python reset_gp_engine.py --force    # 實際終止列出的 ArcGIS 進程
"""
from __future__ import annotations

import argparse
import sys

try:
    import psutil
except ImportError:
    sys.stderr.write("本工具需要 psutil：pip install psutil\n")
    sys.exit(2)


# 授權守護進程：永遠不在清除範圍內（殺了授權全掛）。
_LICENSE_DAEMONS = frozenset({"lmgrd.exe", "ARCGIS.exe", "lmgrd", "ARCGIS"})

# 這些「可能」是 ArcGIS 擁有的進程名；但 python.exe 同名太多（專案 venv、系統
# Python 都叫 python.exe），必須再用路徑特徵二次過濾（見 _ARCGIS_PATH_HINTS）。
# 注意：不包含 arcmap.exe——那是使用者開著的 ArcMap GUI，誤殺會丟工作，本工具
# 只清「卡死的 worker 進程」，不動 GUI。
_TARGET_NAMES = frozenset({
    "python.exe", "pythonw.exe",
    "runtimelocalserver.exe", "RuntimeLocalServer.exe",
})

# 只有路徑命中這些「真實 ArcGIS 安裝特徵」之一，python.exe 才算 ArcGIS 自帶：
#   - python27            → ArcMap 10.x 經典 Python 2.7（如 C:\Python27\ArcGIS10.4）
#   - arcgis\desktop      → ArcGIS Desktop 安裝（如 C:\Program Files\ArcGIS\Desktop10.4\bin\Python\...）
#   - arcgis\pro          → ArcGIS Pro 安裝
# 專案虛擬環境路徑（...\ArcGIS自動化操控\.venv-mcp\...）只含資料夾名「ArcGIS」，
# 不命中上述任一子路徑特徵，因此被正確排除，不會誤殺 MCP server 自身進程。
_ARCGIS_PATH_HINTS = ("python27", "arcgis\\desktop", "arcgis\\pro")


def _is_license_daemon(name: str) -> bool:
    return name.lower() in {n.lower() for n in _LICENSE_DAEMONS}


def _is_arcgis_owned(proc: "psutil.Process") -> bool:
    """判斷進程是否屬於 ArcGIS 且不是授權守護進程。"""
    try:
        name = proc.name()
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        return False
    if _is_license_daemon(name):
        return False
    # 只對 python/ArcMap 這類「可能殘留」的進程動手；其他一律不碰。
    if name.lower() not in {n.strip().lower() for n in _TARGET_NAMES}:
        return False
    try:
        exe = (proc.exe() or "").lower()
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        # 拿不到路徑的進程不冒險動它——寧可漏清也不要誤殺。
        return False
    # python.exe 有很多非 ArcGIS 的（專案 venv、系統 Python），必須路徑含
    # ArcGIS / Python27 才算 ArcGIS 自帶的；arcmap.exe 直接認名字即可。
    if name.lower() == "arcmap.exe":
        return True
    return any(hint in exe for hint in _ARCGIS_PATH_HINTS)


def collect_targets() -> list["psutil.Process"]:
    targets: list["psutil.Process"] = []
    for proc in psutil.process_iter():
        if _is_arcgis_owned(proc):
            targets.append(proc)
    # 依 PID 排序，輸出穩定好讀。
    targets.sort(key=lambda p: p.pid)
    return targets


def _age_seconds(proc: "psutil.Process") -> float:
    try:
        return (psutil.time.time() - proc.create_time())
    except (psutil.NoSuchProcess, psutil.AccessDenied, OSError):
        return -1.0


def main() -> int:
    parser = argparse.ArgumentParser(description="清除殘留的 ArcGIS 進程以復原 GP 引擎卡死（dry-run 安全）")
    parser.add_argument("--force", action="store_true",
                        help="實際終止列出的 ArcGIS 進程（預設只列出，不殺）")
    args = parser.parse_args()

    targets = collect_targets()

    if not targets:
        print("未發現可清除的 ArcGIS 殘留進程（授權守護進程一律不列入）。")
        print("若 GP 仍卡死，問題在授權守護進程本身，請見底部「重啟 License Manager」指引。")
        return 0

    print("將處理以下 ArcGIS 擁有進程（不含 lmgrd.exe / ARCGIS.exe 授權守護進程）：")
    print("%-8s %-22s %-12s %s" % ("PID", "名稱", "存活(分)", "可執行檔路徑"))
    for proc in targets:
        try:
            name = proc.name()
            exe = proc.exe() or "?"
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
        age_min = _age_seconds(proc) / 60.0
        print("%-8d %-22s %-12.1f %s" % (proc.pid, name, age_min, exe))

    if not args.force:
        print("\n[dry-run] 以上進程未被終止。確認無誤後加 --force 實際執行。")
        return 0

    killed, failed = 0, 0
    for proc in targets:
        try:
            proc.kill()
            killed += 1
        except (psutil.NoSuchProcess, psutil.AccessDenied, OSError):
            failed += 1
    print("\n[--force] 已終止 %d 個進程，%d 個失敗（多為已退出或權限不足）。" % (killed, failed))
    print("下一步：重新發起 GP 呼叫，讓 worker 以全新 subprocess 重新握手。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
