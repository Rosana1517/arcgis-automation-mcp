"""Phase 1 Gate 真機矩陣（SPEC §66「Effective Phase 1 Gate」22 項 + Gate 1
第三項 SPEC §5 S3 固定驗收工作流）。

設計原則（AGENTS.md 證據等級鐵律）：
- 每一項只標 `real_machine`（本腳本實跑）或 `unit`/`integration`（靶向
  pytest 實跑）或 `NOT_TESTED`（本機不可取得，附原因）——**NOT_TESTED 永不當 PASS**。
- 真機探針直接用 ArcMap 10.4.1 自帶的 `C:\\Python27\\ArcGIS10.4\\python.exe`
  子行程執行，不 import 主機 arcpy。
- 既有真機驗收腳本以子行程重跑並解析其輸出，不重複造輪子。
- 子行程 env 走最小放行集（`tests/realmachine_common_env.py`，安全官 M-2
  修復：不再把主機 sensitive env 傳給 ArcMap/MCP 子行程）。
- 輸出 JSON 報告到 `.tmp/phase1_gate_report.json`，由 PHASE1_VALIDATION_REPORT.md 引用。

用法：`python tests/realmachine_phase1_gate_matrix.py`
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from realmachine_common_env import child_env  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent
ARCGIS_PY = r"C:\Python27\ArcGIS10.4\python.exe"
PY3 = sys.executable
VENV_PY = REPO_ROOT / ".venv-mcp" / "Scripts" / "python.exe"
RESULTS: list[dict] = []


def record(item: str, level: str, status: str, evidence: str = "", note: str = "") -> None:
    RESULTS.append({"item": item, "level": level, "status": status,
                    "evidence": evidence, "note": note})
    print("[%s] %-28s %-11s %s" % (status, item, level, evidence))


def _run(cmd, timeout: int = 300, env_extra: dict | None = None, cwd=REPO_ROOT):
    # 最小放行 env + PYTHONPATH（src 布局）；extra 由呼叫端蓋上。
    # 捕位元組後自行 decode——Py2.7 worker 的 stderr 是 cp950，text=True
    # 的 UTF-8 解碼會在 reader thread 丟 UnicodeDecodeError（2026-10-15 實測）。
    # TimeoutExpired/FileNotFoundError/OSError 一律轉 sentinel rc=124
    # （investigator 2026-10-15：例外穿過 main 會讓報告 JSON 不落盤；
    # sentinel 讓所有呼叫端統一記 FAIL，方向仍誠實）。
    env = child_env(env_extra)
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=timeout,
                              env=env, cwd=str(cwd))
        stdout = proc.stdout.decode("utf-8", errors="replace")
        stderr = proc.stderr.decode("utf-8", errors="replace")
        return subprocess.CompletedProcess(proc.args, proc.returncode,
                                           stdout, stderr)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(cmd, 124, "", "TIMEOUT >%ds" % timeout)
    except (FileNotFoundError, OSError) as exc:
        return subprocess.CompletedProcess(cmd, 125, "", "%s: %s" % (type(exc).__name__, exc))


def _probe_py27(script: str, timeout: int = 120, env_extra: dict | None = None):
    """以 ArcMap 10.4.1 的 Python 2.7 跑一段腳本，回傳 (returncode, stdout, stderr)。"""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False,
                                     encoding="utf-8") as fh:
        fh.write(script)
        path = fh.name
    try:
        # _run 已把 TimeoutExpired/OSError 轉 sentinel（rc=124/125），
        # 這裡只需保證臨時檔被清掉
        proc = _run([ARCGIS_PY, path], timeout=timeout, env_extra=env_extra)
        return proc.returncode, proc.stdout, proc.stderr
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


# ── 1-4：偵測 / 列舉 / probe / 授權預檢 ──────────────────────────────

def gate_detection() -> None:
    code = ("import arcgis_automation.engine_router as er\n"
            "env = er.detect_environment()\n"
            "print(env.adapter_used)\n"
            "print(env.python_exe)\n")
    proc = _run([PY3, "-c", code])
    ok = proc.returncode == 0 and "arcpy_legacy" in proc.stdout
    record("arcmap_detection", "real_machine", "PASS" if ok else "FAIL",
           "engine_router.detect_environment -> %s" % proc.stdout.strip().replace("\n", " | ")
           if ok else "rc=%d %s" % (proc.returncode, proc.stderr[-200:]))


def gate_runtime_enumeration() -> None:
    candidates = [ARCGIS_PY,
                  r"C:\Program Files\ArcGIS\Pro\bin\Python\envs\arcgispro-py3\python.exe",
                  r"C:\Python313\python.exe", PY3]
    found = [p for p in candidates if os.path.exists(p)]
    arcgis_side = [p for p in found if "ArcGIS" in p]
    record("runtime_enumeration", "real_machine",
           "PASS" if arcgis_side else "FAIL",
           "found %d/%d candidates; ArcGIS-bundled: %s" % (len(found), len(candidates), arcgis_side))


def gate_arcpy_probe() -> None:
    rc, out, err = _probe_py27("import arcpy\nprint(arcpy.ProductInfo())\n")
    ok = rc == 0 and "Arc" in out
    record("arcpy_probe", "real_machine", "PASS" if ok else "FAIL",
           "arcpy.ProductInfo()=%r" % out.strip() if ok else "rc=%d %s" % (rc, err[-200:]))


def gate_license_preflight() -> None:
    # arcpy 回傳 u'Available'/'Unavailable'；stdout 另混有 codepage 警告，
    # 只解析 PRODUCTS/EXT 前綴行（CheckProduct 回 True 是舊版行為）。
    rc, out, err = _probe_py27(
        "import arcpy\n"
        "print('PRODUCTS', arcpy.CheckProduct('ArcView'), arcpy.CheckProduct('ArcInfo'))\n"
        "print('EXT', arcpy.CheckExtension('Spatial'))\n")
    # 注意：py2 print('A', x) 輸出 tuple 字面量 "('PRODUCTS', u'Available', ...)"，
    # 行首是 '('——不能靠 startswith，直接數 Available 次數最穩。
    parsed = " ".join(line.strip() for line in out.splitlines()
                      if "PRODUCTS" in line or line.strip().startswith("('EXT"))
    ok = rc == 0 and parsed.count("Available") == 3
    record("license_preflight", "real_machine", "PASS" if ok else "FAIL",
           parsed if ok else "rc=%d out=%r err=%s" % (rc, parsed, err[-200:]))


def gate_dependency_isolation() -> None:
    """去掉主機 PYTHONPATH/PYTHONPATH 干擾後 arcpy 仍可用 = worker 不依賴主機 env。"""
    env_extra = {"PYTHONPATH": "", "PYTHONHOME": ""}
    rc, out, err = _probe_py27(
        "import sys, arcpy\nprint(arcpy.ProductInfo())\n", env_extra=env_extra)
    ok = rc == 0 and "Arc" in out
    record("dependency_isolation", "real_machine", "PASS" if ok else "FAIL",
           "arcpy import OK with PYTHONPATH/PYTHONHOME cleared" if ok
           else "rc=%d %s" % (rc, err[-200:]))


# ── 6-9,13,15,16：既有真機驗收腳本重跑 ──────────────────────────────

ACCEPTANCE = [
    # (script, interpreter) —— stdio/csv/xls/mcp-boundary/core-tools 鏈依賴 mcp
    # 套件，只有 .venv-mcp 有裝；其餘用主機 Py3。
    ("realmachine_buffer_orchestrator_acceptance.py", PY3),
    ("realmachine_workspace_boundary_acceptance.py", PY3),
    ("realmachine_stdio_acceptance.py", str(VENV_PY)),
    ("realmachine_csv_chinese_acceptance.py", str(VENV_PY)),
    # KF-023：MCP 工具鏈工作區邊界（4/4）
    ("realmachine_mcp_boundary_acceptance.py", str(VENV_PY)),
    # Gate 第 6 項：add_layer / clip / intersection（6/6）
    ("realmachine_core_tools_acceptance.py", str(VENV_PY)),
    # KF-025：.xls / .xlsx → XY 圖層（Excel 資料路徑，各 3/3）
    ("realmachine_xls_acceptance.py", str(VENV_PY)),
    ("realmachine_xlsx_acceptance.py", str(VENV_PY)),
    # Gate 1 第三項：SPEC §5 S3 固定驗收工作流 add_layer → buffer → clip →
    # export_layout + intersection，含五項驗收（幾何／CRS／欄位／輸出／原始
    # 資料未變更）；KF-030/031 修復後節點鏈（Phase A）也一併覆蓋（11/11）
    ("realmachine_spec_s3_chain_acceptance.py", str(VENV_PY)),
    # Gate 第 10 項 cancel：取消階梯的真機兩級（合作／強制）＋ not_active 語義
    # （4/4）。10k 點 500m Buffer 作誠實長時 GP（GP ~16s），cancel 落 GP 中段；
    # KF-033 修復前 arcpy 持 GIL 使 GP 中途取消恆降級成 succeeded，現由檢查點
    # 的有界確認窗口忠實執行（CANCEL_ACK+CLEANUP+FINISHED{cancelled}）
    ("realmachine_cancel_acceptance.py", PY3),
]


def run_acceptance_scripts() -> None:
    for script, interpreter in ACCEPTANCE:
        path = REPO_ROOT / "tests" / script
        started = time.time()
        proc = _run([interpreter, str(path)], timeout=900)
        elapsed = round(time.time() - started, 1)
        ok = proc.returncode == 0
        # 證據要釘死：除了 rc，輸出裡不得出現任何 FAIL 事實。2026-10-15
        # 教訓：csv 腳本修好前恆 exit 0——單看 rc 會把失敗 workflow 記成
        # PASS。比對帶引號的 "FAIL"/"success": false——不能比裸 FAIL，
        # 否則 "SUMMARY: 4 cases, 0 FAIL" 這種摘要行會誤中。
        fail_hits = (proc.stdout.count('"FAIL"') + proc.stderr.count('"FAIL"')
                     + proc.stdout.count('"success": false'))
        summary = ""
        for line in proc.stdout.splitlines():
            if line.startswith("SUMMARY:") or '"status"' in line or "PASS" in line:
                summary = line.strip()[:110]
                break
        verdict = ok and fail_hits == 0
        record(script, "real_machine", "PASS" if verdict else "FAIL",
               "%ss rc=%d FAIL字樣=%d %s" % (elapsed, proc.returncode, fail_hits, summary)
               if verdict else
               "rc=%d FAIL字樣=%d %s" % (proc.returncode, fail_hits,
                                    (proc.stderr or proc.stdout)[-200:]))


# ── 10-12,14,17-22：unit/integration 靶向 pytest 實跑 ────────────────

STATIC_ITEMS = [
    # 第 10 項 cancel 已由 realmachine_cancel_acceptance.py 以 real_machine 層級
    # 覆蓋（unit+integr 仍在完整套件內執行，不再重複計入本矩陣）
    ("timeout", "test_execution_runtime.py test_execution_supervisor.py", "unit+integr"),
    ("crash_recovery", "test_recovery.py test_arcpy_legacy_adapter_commit_recovery.py", "unit"),
    ("lock_handling", "test_jobs_store.py", "unit"),
    ("minimal_gui", "test_gui_handlers.py test_gui_workflow_form.py test_gui_workflow_mode.py", "unit"),
    ("minimal_map", "test_map_contracts.py", "unit"),
    ("diagnostic_bundle", "test_diagnostics.py test_real_flow_cli_diagnostics.py", "unit"),
    ("project_reopen", "test_arcpy_legacy_bridge_adapter.py", "unit+integr"),
]


def run_static_items() -> None:
    for item, files, level in STATIC_ITEMS:
        paths = [str(REPO_ROOT / "tests" / name) for name in files.split()]
        proc = _run([PY3, "-m", "pytest", "-q", "--tb=no"] + paths, timeout=600)
        tail = proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else ""
        ok = proc.returncode == 0
        record(item, level, "PASS" if ok else "FAIL", tail[:110])


def main() -> int:
    if not os.path.exists(ARCGIS_PY):
        print("FATAL: ArcMap python not found: %s" % ARCGIS_PY)
        return 2
    gate_detection()
    gate_runtime_enumeration()
    gate_arcpy_probe()
    gate_license_preflight()
    gate_dependency_isolation()
    run_acceptance_scripts()
    run_static_items()
    out = REPO_ROOT / ".tmp" / "phase1_gate_report.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps({"generated": time.strftime("%Y-%m-%d %H:%M:%S"),
                               "results": RESULTS}, ensure_ascii=False, indent=1),
                  encoding="utf-8")
    failed = [r for r in RESULTS if r["status"] == "FAIL"]
    missing = [r["item"] for r in RESULTS if r["status"] != "PASS"]
    print("SUMMARY: %d items, %d FAIL, %d non-PASS -> %s"
          % (len(RESULTS), len(failed), len(missing), out))
    # fail-closed：只有全項 PASS 才 exit 0（investigator 2026-10-15 建議；
    # 原本只查 FAIL，RESULTS 空等情況會誤放行）
    return 0 if RESULTS and not missing else 1


if __name__ == "__main__":
    raise SystemExit(main())
