#!/usr/bin/env python3
"""Evidence-backed project status snapshot generator.

Replaces hand-asserted "all green / resolved" verdicts. Every claim in the
emitted report is tied to a real command executed at a real timestamp.

Disciplines enforced by this tool
----------------------------------
* Machine-runtime state (GP / ArcGIS responsiveness) is reported SEPARATELY
  from code-correctness state and is NEVER reported as "resolved". It is only
  ever "responsive as of <ts>" or "stuck / timed out".
* Known-flaky tests are read from tests/FLAKY_REGISTRY.txt and EXCLUDED from the
  deterministic-green calculation, so a flake can never inflate or deflate an
  "all green" claim.
* The EXE-freshness guard (dist_exe_smoke) is reported distinctly: red after a
  source change is EXPECTED (rebuild), not a regression.

Usage
-----
  python verify_status.py            # safe battery (does NOT drive the stuck GP)
  python verify_status.py --probe-gp # also attempts the GP probe (may time out)
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import pathlib
import re
import subprocess
import sys

from verify_status_report import (
    EXCLUDED_MARKERS,
    FULL_TEST_SET_CMD,
    GP_WIRED_TEST,
    render_markdown,
)

ROOT = pathlib.Path(__file__).resolve().parent
PYTEST_BIN = pathlib.Path(
    os.environ.get("PYTEST_BIN", r"C:\Program Files\Python39\python.exe")
)
GP_PROBE = pathlib.Path(r"C:\Python27\ArcGIS10.4\python.exe")
GP_PROBE_SCRIPT = ROOT / "scratchpad" / "gp_probe_now.py"
FLAKY_REGISTRY = ROOT / "tests" / "FLAKY_REGISTRY.txt"
OUT_DIR = ROOT / ".tmp"

# re.M 不可省：pytest 的 "FAILED ..." 行在輸出字串中段，少了 MULTILINE 時 "^"
# 只錨定整段字串開頭，finditer 永遠抓不到 → failed_ids=[] → 分類結果變成
# 「確定性失敗：0」，把任何真實回歸洗成全綠（獨立審查 B-1，2026-10-27）。
_FAILED_RE = re.compile(r"^FAILED\s+(\S+)", re.M)
# pytest 只在有排除時才印 `N deselected`；沒印就是 0。
_DESELECTED_RE = re.compile(r"(\d+)\s+deselected")


def _parse_deselected(out: str) -> int:
    """讀 `N deselected`。排除項必須**可數**：marker 打錯字時 pytest 不報錯，
    只會 deselected=0 然後照跑真機腳本（卡死 900s）。快照看到 0 就要標紅。"""
    m = _DESELECTED_RE.search(out)
    return int(m.group(1)) if m else 0


def _parse_counts(out: str):
    """Parse pytest summary robustly.

    pytest omits zero-count categories from its final line (a fully green run
    prints '1043 passed, 3 skipped', with no 'failed' token), so each metric is
    matched independently instead of one combined regex.
    """
    if "passed" not in out and "failed" not in out:
        return -1, -1, -1  # pytest likely crashed before producing a summary

    def _n(word: str) -> int:
        m = re.search(r"(\d+)\s+" + word, out)
        return int(m.group(1)) if m else 0

    return _n("failed"), _n("passed"), _n("skipped")


def _run_pytest(args: list[str]) -> dict:
    """Run pytest, return counts + failed node ids + raw tail."""
    cmd = [str(PYTEST_BIN), "-m", "pytest", *args, "-q", "-p", "no:cacheprovider"]
    try:
        proc = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True,
                              timeout=900)
    except subprocess.TimeoutExpired:
        return {"cmd": " ".join(cmd), "error": "TIMEOUT", "failed": -1,
                "passed": -1, "skipped": -1, "failed_ids": [], "raw": ""}
    out = proc.stdout + proc.stderr
    failed, passed, skipped = _parse_counts(out)
    failed_ids = [mm.group(1) for mm in _FAILED_RE.finditer(out)]
    return {"cmd": " ".join(cmd), "failed": failed, "passed": passed,
            "skipped": skipped, "deselected": _parse_deselected(out),
            "failed_ids": failed_ids, "raw": out[-1500:]}


def _load_flaky() -> list[str]:
    if not FLAKY_REGISTRY.is_file():
        return []
    toks = []
    for line in FLAKY_REGISTRY.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        toks.append(line)
    return toks


def _parse_failed(result: dict) -> bool:
    """pytest 報有失敗、卻一個失敗 id 都解析不出來 → 解析壞了，不是 0 失敗。

    B-1 的核心不變式：**解析失敗不得等同 0 失敗**。少了這個判定，`_FAILED_RE`
    一旦退化（例如漏了 re.M），快照會把任何真實回歸洗成「確定性失敗：0」。
    """
    return result.get("failed", 0) > 0 and not result.get("failed_ids")


def _classify_failures(failed_ids: list[str], flaky: list[str]) -> dict:
    deterministic, flaky_hit = [], []
    for fid in failed_ids:
        if any(tok in fid for tok in flaky):
            flaky_hit.append(fid)
        else:
            deterministic.append(fid)
    return {"deterministic": deterministic, "flaky": flaky_hit}


def _probe_gp() -> dict:
    if not GP_PROBE.exists() or not GP_PROBE_SCRIPT.exists():
        return {"status": "SKIP", "reason": "probe binary or script missing"}
    try:
        proc = subprocess.run([str(GP_PROBE), str(GP_PROBE_SCRIPT)],
                              cwd=str(ROOT), capture_output=True,
                              timeout=150)
    except subprocess.TimeoutExpired:
        return {"status": "STUCK", "reason": "GP probe timed out (>150s) — engine hung"}
    raw = b""
    if proc.stdout:
        raw += proc.stdout
    if proc.stderr:
        raw += proc.stderr
    # ArcGIS Py2.7 probe prints in the system codepage (cp950 on 繁中 Windows);
    # decode defensively so the snapshot tool never crashes on non-UTF8 output.
    try:
        out = raw.decode("cp950", errors="replace")
    except Exception:
        out = raw.decode("utf-8", errors="replace")
    responsive = ("RESPONSIVE" in out) or (proc.returncode == 0)
    return {"status": "RESPONSIVE" if responsive else "ERROR",
            "returncode": proc.returncode, "tail": out[-600:]}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--probe-gp", action="store_true",
                    help="also attempt the GP probe (may time out if stuck)")
    ap.add_argument("--full", action="store_true",
                    help="run the FULL test set (no marker exclusion; will drive "
                         "the real-machine GP scripts and may hang)")
    args = ap.parse_args()

    ts = _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    flaky = _load_flaky()

    if args.full:
        full = _run_pytest([])
        excluded = False
    else:
        full = _run_pytest(["-m", " and ".join("not " + m for m in EXCLUDED_MARKERS)])
        excluded = True
    exe = _run_pytest(["tests/test_dist_exe_smoke.py"])
    gp = _probe_gp() if args.probe_gp else {"status": "NOT_PROBED",
        "reason": "omit --probe-gp to avoid hanging on a possibly-stuck GP engine"}

    full_cls = _classify_failures(full["failed_ids"], flaky)
    # 解析失敗 ≠ 0 失敗（B-1）：pytest 說有 failed，卻一個 id 都抓不到，代表
    # 解析本身壞了。這種情況必須讓快照標紅，不能渲染成「確定性失敗：0」。
    parse_failed = _parse_failed(full)

    # ---- render markdown（FINDING-004：渲染層已抽成 verify_status_report.py）----
    md = render_markdown(ts=ts, gp=gp, full=full, exe=exe, flaky=flaky,
                          full_cls=full_cls, parse_failed=parse_failed,
                          excluded=excluded)
    OUT_DIR.mkdir(exist_ok=True)
    stamp = _dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    md_path = OUT_DIR / f"status_snapshot_{stamp}.md"
    json_path = OUT_DIR / f"status_snapshot_{stamp}.json"
    md_path.write_text(md, encoding="utf-8")
    json_path.write_text(json.dumps({
        "generated_at": ts, "gp": gp, "pytest_full": full,
        "pytest_exe": exe, "flaky_tokens": flaky,
        # P1-9：排除項要可追溯，不能只留在 markdown 給人看。
        "full_test_set_cmd": FULL_TEST_SET_CMD,
        "excluded_markers": list(EXCLUDED_MARKERS) if excluded else [],
        "deselected": full.get("deselected", 0),
        "exclusion_effective": bool(full.get("deselected")) if excluded else True,
        "deterministic_failures": full_cls["deterministic"],
        "flaky_failures": full_cls["flaky"],
        # B-1：failed>0 但 failed_ids 為空 = 解析壞了，不是 0 失敗。
        "failed_ids_parse_failed": parse_failed,
    }, indent=2, ensure_ascii=False), encoding="utf-8")

    print(md)
    print(f"\n[written] {md_path}")
    print(f"[written] {json_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
