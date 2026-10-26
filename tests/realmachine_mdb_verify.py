# -*- coding: utf-8 -*-
"""realmachine_mdb_verify：個人地理資料庫（.mdb）與 .accdb 的真機驗收。

背景（2026-10-20 根查結論，兩條都是真機實證）：
  1) .accdb 在 ArcGIS Desktop 10.4.1 **不存在**：
     CreatePersonalGDB_management(root, "x.accdb") 回報成功，但磁碟上產出的是
     "x.mdb"——副檔名被靜默改寫。所以任何 .accdb 路徑都解析不到資料集。
     舊版 add_layer 卻把 .accdb 列進支援清單，等於承諾了做不到的事。
  2) 地理資料庫「根目錄」不是圖層：
     Layer("...\\foo.mdb") 與 Layer("...\\foo.gdb") 一律拋
     ValueError: Object: CreateObject Layer invalid data source。
     能開的只有庫【內】的要素類（...\\foo.mdb\\pts）。舊版對根目錄原樣回傳，
     使用者只會看到 arcpy 的原始錯誤，不知道該怎麼改。

本檔把「能用的路徑」與「該被拒絕的路徑」都釘在真機上：
  mdb1  .mdb\\FC 匯入成功（唯一真正可用的形式）
  mdb2  .mdb 根目錄被拒，且錯誤訊息列出庫內可用要素類
  mdb3  .accdb 根目錄被拒
  mdb4  .accdb\\FC（不存在）也要回「不支援 .accdb」，不能回誤導的「不存在」
  mdb5  釘住平台行為：要求 .accdb 會產出 .mdb（根因證據，不是我們的 bug）

鐵律：不准假造；資產/ArcGIS 不可用→NOT_RUN；只有斷言失敗算 FAIL；退出碼 FAIL=1。
"""
from __future__ import print_function

import ctypes
import json
import os
import shutil
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "src"))

PY27 = r"C:\Python27\ArcGIS10.4\python.exe"
SEED = os.path.join(REPO, "test_assets", "blank_seed.mxd")
RESULTS = []


def rec(case, status, reason=""):
    RESULTS.append({"case": case, "status": status, "reason": reason})
    print("[%s] %s %s" % (status, case, reason))


def ascii_root():
    buf = ctypes.create_unicode_buffer(260)
    ctypes.windll.kernel32.GetShortPathNameW(os.path.join(REPO, ".tmp"), buf, 260)
    return buf.value


def run_py27(code, timeout=180):
    from arcmap_mcp_server.runner import run_in_arcmap
    return run_in_arcmap(code, python_exe=PY27, timeout_seconds=timeout)


def text_of(exc):
    """把跨進程序回傳的例外訊息還原成可讀文字。

    Py2.7 子行程的例外經 JSON 回傳後，中文會變成 `\\u7684` 這種轉義形式
    （實測 str(exc) == 'IOError(u"add_layer \\u7684 ...")'），直接比對中文
    會失敗——不是產品訊息錯，是比對方式錯。這裡只還原轉義，不改訊息內容。
    """
    raw = str(exc)
    try:
        return raw.encode("ascii", "backslashreplace").decode("unicode_escape")
    except Exception:
        return raw


def setup_ws():
    root = ascii_root()
    if not os.path.isdir(root):
        os.makedirs(root)
    ws = os.path.join(tempfile.mkdtemp(prefix="mdb-", dir=root), "ws")
    os.makedirs(ws)
    os.environ["ARCGIS_WORKSPACE_ROOT"] = ws
    mxd = os.path.join(ws, "seed.mxd")
    shutil.copy2(SEED, mxd)
    code = (u"import arcpy, os\n"
            u"ws=%r\n"
            u"out={}\n"
            u"arcpy.CreatePersonalGDB_management(ws, 'pg.mdb')\n"
            u"arcpy.CreateFeatureclass_management(os.path.join(ws,'pg.mdb'), 'pts', 'POINT')\n"
            u"out['fc_exists']=bool(arcpy.Exists(os.path.join(ws,'pg.mdb','pts')))\n"
            # 根因證據：要求 .accdb，看磁碟上實際產出什麼
            u"try:\n"
            u"    arcpy.CreatePersonalGDB_management(ws, 'coerce.accdb')\n"
            u"    out['coerce_ok']=True\n"
            u"except Exception as exc:\n"
            u"    out['coerce_ok']=False\n"
            u"out['files']=[n for n in os.listdir(ws) if n.lower().startswith('coerce')]\n"
            u"set_result(out)\n" % ws)
    return ws, mxd, run_py27(code)


def main():
    from arcgis_automation.adapters.arcpy_legacy_bridge_adapter import ArcMapLegacyBridgeAdapter

    if not os.path.isfile(PY27) or not os.path.isfile(SEED):
        rec("prep", "NOT_RUN", "py27=%s seed=%s" % (os.path.isfile(PY27), os.path.isfile(SEED)))
        return report()
    ws, mxd, prep = setup_ws()
    d = prep.data or {}
    ok = prep.status == "success" and d.get("fc_exists") is True
    rec("prep", "PASS" if ok else "FAIL",
        "fc_exists=%s files=%s %s"
        % (d.get("fc_exists"), d.get("files"), (prep.error or {}).get("message", "")[:120]))
    if not ok:
        return report()
    adapter = ArcMapLegacyBridgeAdapter(PY27, timeout_seconds=180)
    mdb = os.path.join(ws, "pg.mdb")

    def case(name, fn):
        try:
            fn()
        except Exception as exc:
            rec(name, "FAIL", "%s: %s" % (type(exc).__name__, str(exc)[:200]))

    def layer_count():
        res = run_py27(u"import arcpy\nm=arcpy.mapping.MapDocument(%r)\n"
                       u"set_result({'n':len(arcpy.mapping.ListLayers(m)),"
                       u"'names':[l.name for l in arcpy.mapping.ListLayers(m)]})\n"
                       u"del m\n" % mxd)
        return res.data or {}

    # mdb1：庫內要素類——唯一真正可用的形式
    def mdb1():
        before = layer_count().get("n")
        r = adapter.confirm_commit(mxd, {"action": "add_layer",
                                         "data_path": os.path.join(mdb, "pts")})
        after = layer_count()
        good = (r.get("success") is True and after.get("n") == (before + 1)
                and "pts" in (after.get("names") or []))
        rec("mdb1_import_mdb_fc", "PASS" if good else "FAIL",
            "n %s -> %s names=%s" % (before, after.get("n"), after.get("names")))
    case("mdb1_import_mdb_fc", mdb1)

    # mdb2：根目錄必須被拒，且要列出庫內可用要素類
    def mdb2():
        try:
            adapter.confirm_commit(mxd, {"action": "add_layer", "data_path": mdb})
            rec("mdb2_reject_mdb_root", "FAIL", "根目錄竟被接受")
        except Exception as exc:
            msg = text_of(exc)
            good = "根目錄" in msg and "pts" in msg
            rec("mdb2_reject_mdb_root", "PASS" if good else "FAIL", msg[:220])
    case("mdb2_reject_mdb_root", mdb2)

    # mdb3：.accdb 根目錄必須被拒（且說明原因，不是「不存在」）
    def mdb3():
        accdb = os.path.join(ws, "coerce.accdb")
        try:
            adapter.confirm_commit(mxd, {"action": "add_layer", "data_path": accdb})
            rec("mdb3_reject_accdb_root", "FAIL", ".accdb 竟被接受")
        except Exception as exc:
            msg = text_of(exc)
            good = "accdb" in msg.lower() and "不存在" not in msg
            rec("mdb3_reject_accdb_root", "PASS" if good else "FAIL", msg[:220])
    case("mdb3_reject_accdb_root", mdb3)

    # mdb4：.accdb\FC 這種不存在的路徑，也要回「不支援 .accdb」
    def mdb4():
        try:
            adapter.confirm_commit(mxd, {"action": "add_layer",
                                         "data_path": os.path.join(ws, "x.accdb", "towns")})
            rec("mdb4_accdb_fc_rejected_first", "FAIL", "未拒絕")
        except Exception as exc:
            msg = text_of(exc)
            good = "不支援 .accdb" in msg
            rec("mdb4_accdb_fc_rejected_first", "PASS" if good else "FAIL", msg[:220])
    case("mdb4_accdb_fc_rejected_first", mdb4)

    # mdb5：釘住平台行為——要求 .accdb 產出的是 .mdb
    def mdb5():
        files = d.get("files") or []
        good = files == ["coerce.mdb"]
        rec("mdb5_accdb_coerced_to_mdb", "PASS" if good else "FAIL",
            "要求 coerce.accdb → 實際產出 %s（create_ok=%s）" % (files, d.get("coerce_ok")))
    case("mdb5_accdb_coerced_to_mdb", mdb5)

    print("WORKSPACE: %s" % ws)
    return report()


def report():
    failed = [r for r in RESULTS if r["status"] == "FAIL"]
    not_run = [r for r in RESULTS if r["status"] == "NOT_RUN"]
    print(json.dumps({"results": RESULTS}, ensure_ascii=False, indent=1))
    print("SUMMARY: %d cases, %d FAIL, %d NOT_RUN" % (len(RESULTS), len(failed), len(not_run)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
