"""verify_status.py 的 markdown 渲染層（FINDING-004，2026-10-30）。

`verify_status.py` 是 AGENTS.md R3 指定的唯一狀態真相來源。原本它恰好 300 行、
零行餘裕——下一個人加一行就撞上 `tests/test_file_size_limit.py` 的 300 行硬上限。
卡住這支腳本等於卡住所有宣判，所以必須留出餘裕。

本模組把「渲染」抽成**純函式**：輸入是幾個 dict，輸出是 markdown 字串。不碰
subprocess、不碰檔案系統、不讀環境變數，所以好測、好重用。

刻意只搬「呈現」不搬「取證」：subprocess 執行與輸出解析留在 `verify_status.py`。
兩者混在一起時最容易出的 bug 是「解析壞了卻仍渲染成 0 失敗」——那是 B-1 的教訓，
渲染層必須拿到**已解析好的結構**才動手，不能自己再去猜摘要行。
"""
from __future__ import annotations

# 排除清單刻意與 `scripts/precommit_gate.py` 的 EXCLUDED_MARKERS 一致——
# 兩邊各有一套排除清單，就是「同一件事兩個真相」的老問題（AGENTS.md 明載）。
EXCLUDED_MARKERS = ("realmachine", "gp", "dist_smoke")
GP_WIRED_TEST = "tests/test_realmachine_scripts_wired.py"
# 「測試全集」＝不帶路徑的 `pytest`。不帶路徑很重要：pyproject.toml 的 `testpaths`
# 同時含 `tests` 與 `arcmap_mcp_server/tests`，而 `pytest tests/` 只收前者——
# 2026-10-29 實測全集 1415 項、`pytest tests/` 1291 項，那 124 項巢狀測試曾長期
# 不在任何狀態快照裡。
FULL_TEST_SET_CMD = "pytest"


def render_markdown(*, ts: str, gp: dict, full: dict, exe: dict, flaky: list[str],
                    full_cls: dict, parse_failed: bool, excluded: bool) -> str:
    """把一次快照的資料渲染成 markdown。

    純函式：同樣輸入必得同樣輸出。回傳不含結尾換行（由呼叫端決定）。
    """
    lines: list[str] = []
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
    if exe["failed"] and exe["failed"] > 0:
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
    return "\n".join(lines)
