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

ROOT = pathlib.Path(__file__).resolve().parent
PYTEST_BIN = pathlib.Path(
    os.environ.get("PYTEST_BIN", r"C:\Program Files\Python39\python.exe")
)
GP_PROBE = pathlib.Path(r"C:\Python27\ArcGIS10.4\python.exe")
GP_PROBE_SCRIPT = ROOT / "scratchpad" / "gp_probe_now.py"
FLAKY_REGISTRY = ROOT / "tests" / "FLAKY_REGISTRY.txt"
# 排除方式從 `--ignore=<file>` 改成 `-m "not <marker>"`（P1-9）：`--ignore` 讓整個
# 檔案從收集階段消失、摘要行不留痕跡，於是「全集」與「安全電池」的差額無人看得見。
# 用 marker 後 pytest 會報 `N deselected`，快照能把數字連同理由一起印出來。
# 清單刻意與 `scripts/precommit_gate.py` 的 EXCLUDED_MARKERS 一致——兩套排除清單
# 就是「同一件事兩個真相」的老問題。
EXCLUDED_MARKERS = ("realmachine", "gp", "dist_smoke")
GP_WIRED_TEST = "tests/test_realmachine_scripts_wired.py"
# 「測試全集」＝不帶路徑的 `pytest`。不帶路徑很重要：pyproject.toml 的 `testpaths`
# 同時含 `tests` 與 `arcmap_mcp_server/tests`，而 `pytest tests/` 只收前者——
# 2026-10-29 實測全集 1415 項、`pytest tests/` 1291 項，124 項巢狀測試長期不在快照裡。
FULL_TEST_SET_CMD = "pytest"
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

    # ---- render markdown ----
    lines = []
    lines.append("# 状态快照（verify_status.py 生成，严禁手改宣称）")
    lines.append("")
    lines.append(f"**生成时间**：{ts}（GMT+8）")
    lines.append("**取证工具**：`verify_status.py` 当场实跑，非人工断言")
    lines.append("")
    lines.append("## 机器运行时状态（GP / ArcGIS 响应性）")
    lines.append("")
    lines.append(f"- **GP 引擎**：`{gp.get('status')}`"
                 + (f" — {gp.get('reason','')}" if gp.get('reason') else ""))
    if gp.get("tail"):
        lines.append("  - 探针原始输出（证据）：")
        for ln in gp["tail"].splitlines()[-12:]:
            if ln.strip():
                lines.append(f"    ```{ln}```")
    lines.append("  - 规则：此项只报 `RESPONSIVE as of <ts>` 或 `STUCK/TIMED OUT`，"
                 "**永不**使用「已修复 / 已解决 / 自愈」等词。")
    lines.append("")
    lines.append("## 测试全集与本次排除项")
    lines.append("")
    lines.append(f"- **测试全集（一条命令）**：`{FULL_TEST_SET_CMD}`"
                 "（`verify_status.py --full` 跑的就是这条；"
                 "**不帶路徑**，才會吃到 `testpaths` 的兩個根目錄）")
    if excluded:
        markers = ", ".join(f"`{m}`" for m in EXCLUDED_MARKERS)
        lines.append(f"- **本次运行**：安全电池 = 全集 − {markers}")
        lines.append(f"  - `realmachine`：`{GP_WIRED_TEST}` 等以 subprocess 跑真机验收脚本，"
                     "会驱动可能卡死的 GP 引擎（整轮 900s 超时）")
        lines.append("  - `gp`：需要可用的 ArcGIS GP 引擎")
        lines.append("  - `dist_smoke`：EXE 新舊度護欄，改源碼後必然轉紅（AGENTS.md R6），"
                     "由下方獨立一節報告")
        lines.append(f"  - **实际 deselected：{full.get('deselected', 0)}**"
                     "（pytest 摘要行报的数字，不是本工具推算的）")
        if not full.get("deselected"):
            lines.append("  - 🔴 **排除项没有生效**：deselected=0 表示 marker 没匹配到任何"
                         "测试。要么标记被改掉了，要么 pytest 崩在收集阶段——"
                         "此快照的「全集」其实是残缺的，不可作为全绿依据。")
        lines.append("  - 要跑被排除的那些："
                     + " / ".join(f"`pytest -m {m} -q`" for m in EXCLUDED_MARKERS))
    else:
        lines.append("- **本次运行**：全集（`--full`，无任何排除；会驱动真机 GP，可能卡住）")
    lines.append("")
    lines.append("## 代码正确性状态（pytest）")
    lines.append("")
    lines.append(f"- 全量（{'安全电池' if excluded else '全集'}）："
                 f"**{full['failed']} failed / {full['passed']} passed / "
                 f"{full['skipped']} skipped / {full.get('deselected', 0)} deselected**")
    lines.append(f"  - 取证命令：`{full['cmd']}`")
    if parse_failed:
        lines.append(f"  - 🔴 **宣判不可信（解析失敗）**：pytest 報 `{full['failed']} failed`，"
                     "但一個失敗 id 都解析不出來。")
        lines.append("    - 解析失敗**不得**等同 0 失敗；此快照不可作為「全綠」依據。"
                     "請先修 `verify_status.py` 的 `_FAILED_RE`。")
    elif full_cls["deterministic"]:
        lines.append(f"  - 🔴 **确定性失败（{len(full_cls['deterministic'])}）**：")
        for fid in full_cls["deterministic"]:
            lines.append(f"    - `{fid}`")
    else:
        lines.append("  - 🟢 确定性失败：0（不含已知 flaky）")
    if full_cls["flaky"]:
        lines.append("  - 🟡 已知 flaky（已隔离，不计入全绿）：")
        for fid in full_cls["flaky"]:
            lines.append(f"    - `{fid}`")
    lines.append("")
    lines.append("## EXE 新鲜度护栏（dist_exe_smoke）")
    lines.append("")
    lines.append(f"- 结果：**{exe['failed']} failed / {exe['passed']} passed**")
    lines.append(f"  - 取证命令：`{exe['cmd']}`")
    if exe['failed'] and exe['failed'] > 0:
        lines.append("  - 若刚改过 src，此为**预期**（护栏要求 EXE 不落后于源码），"
                     "重建 EXE 即可，**不是回归**。")
    else:
        lines.append("  - EXE 与源码同步，无需重建。")
    lines.append("")
    lines.append("## 已知 flaky 注册表")
    lines.append("")
    if flaky:
        for t in flaky:
            lines.append(f"- `{t}`")
    else:
        lines.append("- （空）")
    lines.append("")
    lines.append("---")
    lines.append("> 本快照由脚本生成；任何「通过/解决」结论必须可追溯至此文件的时间戳与命令。"
                 "GP 响应性为瞬态，不代表代码已修复。")

    md = "\n".join(lines)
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
