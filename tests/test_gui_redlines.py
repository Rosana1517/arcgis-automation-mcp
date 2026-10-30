# -*- coding: utf-8 -*-
"""P1-8：GUI 八條紅線的機械掃描（`GUI_BACKEND_CONTRACTS.md §3`）。

契約把八條「禁止的整合」寫成散文，散文擋不住重構——這支測試把它們變成 AST
掃描。**它不假裝紅線已經乾淨**：現況確實有違規，所以採「棘輪（ratchet）」策略：

  1. `test_no_unregistered_violation` —— 出現**新的**違規就紅。
  2. `test_baseline_is_not_stale` —— 已登記的違規被修掉了也紅，逼人把登記表
     刪掉，避免登記表變成永久的藉口。
  3. `test_scanner_detects_each_rule` —— 用合成片段證明每條規則真的會觸發，
     防止掃描器退化成永遠綠的空殼。

登記表用 `(規則, 檔名, 最外層作用域名)` 當鍵，**不用行號**：行號每次編輯就飄，
會逼人無腦更新登記表，那就失去意義了。

第 8 條（把 AI 建議渲染成可執行按鈕）是**渲染**問題，AST 掃不到按鈕的語意，
`REDLINES["R8"]` 因此標記 `mechanized=False`，只能人工審。這點寫在這裡而不是
藏起來——`test_all_eight_redlines_are_declared` 會確保沒有人默默把它刪掉。

⚠️ **讀這支測試的輸出時請注意**：`N passed` 只代表「沒有**新增**違規」，
**不代表紅線已合規**。現況紅線仍有違規（欠帳與理由見
`GUI_BACKEND_CONTRACTS.md §3.1`）。`test_green_is_not_compliance` 會發一個
warning 把這句話帶進每一份 pytest 輸出，就是為了不讓人只看摘要行就誤判。
"""
from __future__ import annotations

import ast
import io
import os
import warnings

import pytest

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 八條紅線：(說明, 是否機械化)。R8 只能人工審，理由見模組 docstring。
REDLINES = {
    "R1": ("停用 _StructuredLog，進度只從有序事件衍生", True),
    "R2": ("不得存取 worker 記憶體或 worker 內部物件", True),
    "R3": ("GUI 不得 import arcpy 或持有 ArcPy object", True),
    "R4": ("不得直讀 SQLite / Run Store / jobs_store / WorkflowStore", True),
    "R5": ("不得自行呼叫 detect_environment() 或任何 probe", True),
    "R6": ("GUI 不得兼任 Orchestrator", True),
    "R7": ("不得繞過 preview/approval 直接觸發執行", True),
    "R8": ("不得把 AI 建議渲染成可執行按鈕或已執行狀態", False),
}

# 模組級禁止（Import / ImportFrom 的 module 完全比對）
_FORBIDDEN_MODULES = {
    "arcpy": "R3",
    "sqlite3": "R4",
    "arcgis_automation.jobs_store": "R4",
    "arcgis_automation.run_store": "R4",
    "arcgis_automation.workflow.store": "R4",
    "arcgis_automation.workflow.executor": "R6",
    "arcgis_automation.qgis_worker": "R2",
    "arcgis_automation.execution_runtime": "R2",
    "arcgis_automation.execution_supervisor": "R2",
    "arcgis_automation.worker_transport": "R2",
}

# `from arcgis_automation import jobs_store` 這種形態（module 是套件根）
_FORBIDDEN_PACKAGE_NAMES = {
    "jobs_store": "R4",
    "run_store": "R4",
    "qgis_worker": "R2",
    "execution_runtime": "R2",
    "execution_supervisor": "R2",
    "worker_transport": "R2",
}

# 名稱級禁止（Name / Attribute / import alias / 定義名都算）
_FORBIDDEN_SYMBOLS = {
    "_StructuredLog": "R1",
    "detect_environment": "R5",
    "collect_diagnostics": "R5",
}

# 呼叫級禁止：只抓 `x.confirm_commit(...)` 這種真呼叫。`mcp.confirm_commit.return_value
# = ...` 是 mock 設定，不算繞過閘門。
_FORBIDDEN_CALLS = {"confirm_commit": "R7", "propose_change": "R7"}

# 已登記的現況違規（棘輪基線）。修掉一條就必須同步刪一行。
# 鍵 -> 為什麼還在（不寫理由的基線會變成永久藉口，`test_baseline_is_documented` 會擋）。
_BASELINE = {
    # ── R1：`_StructuredLog` 尚未停用 ──────────────────────────────────────
    ("R1", "gui_widgets.py", "_StructuredLog"):
        "定義本身還在；停用要先把 tkinter 進度改成吃 RunState 有序事件（GUI 目前無事件源）",
    ("R1", "real_flow_gui_main.py", "<module>"):
        "import _StructuredLog，與下面同一件事",
    ("R1", "real_flow_gui_main.py", "__init__"):
        "建立 _StructuredLog 實例並接上 log queue",
    # ── R4：GUI 直接開 store ──────────────────────────────────────────────
    ("R4", "gui_handlers.py", "run_demo_background"):
        "離線示範刻意 mock 掉 jobs_store.open_or_restore，不碰真庫（掃描器分不出 mock 與真呼叫）",
    ("R4", "gui_workflow.py", "run_workflow_real_bg"):
        "工作流真跑自建 job（store.create_job），未走 REST；待三閘門統一",
    ("R4", "gui_workflow_logic.py", "<module>"):
        "工作流編輯器直接讀寫 WorkflowStore，尚無對應 REST 端點",
    ("R4", "gui_workflow_tabs.py", "<module>"):
        "同上：分頁載入／刪除工作流直接碰 store",
    # ── R5：GUI 自行 probe ────────────────────────────────────────────────
    ("R5", "gui_handlers.py", "demo_project_path"):
        "為挑 .mxd/.aprx 副檔名直接偵測環境，未走 EnvironmentStatus 查詢",
    ("R5", "gui_workflow.py", "run_workflow_real_bg"):
        "自組 mcp_tools 前先偵測環境（detect_environment 同時被當成參數傳入）",
    ("R5", "real_flow_gui_main.py", "<module>"):
        "import collect_diagnostics，與下面同一件事",
    ("R5", "real_flow_gui_main.py", "_create_diagnostics"):
        "診斷按鈕直接跑探針，未走 /api/diagnostics",
    # ── R6：GUI 兼任 Orchestrator ─────────────────────────────────────────
    ("R6", "gui_workflow.py", "run_workflow_bg"):
        "示範路徑直接呼叫 execute_workflow",
    ("R6", "gui_workflow.py", "run_workflow_real_bg"):
        "真跑路徑直接呼叫 execute_workflow",
}


def _gui_files():
    """GUI 層的 Python 檔。`gui-redesign/` 是單檔 Alpine.js 前端，另有測試覆蓋。"""
    return sorted(
        n for n in os.listdir(_ROOT)
        if n.endswith(".py") and (n.startswith("gui_") or n.startswith("real_flow_gui"))
    )


def _scan_source(source: str, filename: str = "<mem>") -> list[tuple]:
    """回傳 [(規則, 檔名, 作用域, 行號, 說明)]。作用域＝最外層 def/class 名。"""
    tree = ast.parse(source, filename=filename)
    found: list[tuple] = []

    def hit(rule, scope, lineno, detail):
        found.append((rule, filename, scope, lineno, detail))

    def walk(node, stack):
        scope = stack[-1] if stack else "<module>"

        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            rule = _FORBIDDEN_SYMBOLS.get(node.name)
            if rule:  # `class _StructuredLog:` 的定義本身也要抓
                hit(rule, node.name, node.lineno, "定義 " + node.name)
            stack = stack + [node.name]
            scope = node.name

        elif isinstance(node, ast.Import):
            for alias in node.names:
                rule = _FORBIDDEN_MODULES.get(alias.name)
                if rule:
                    hit(rule, scope, node.lineno, "import " + alias.name)

        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            rule = _FORBIDDEN_MODULES.get(module)
            if rule:
                hit(rule, scope, node.lineno, "from " + module)
            for alias in node.names:
                name = alias.name
                if module == "arcgis_automation" and name in _FORBIDDEN_PACKAGE_NAMES:
                    hit(_FORBIDDEN_PACKAGE_NAMES[name], scope, node.lineno,
                        "from arcgis_automation import " + name)
                if name in _FORBIDDEN_SYMBOLS:
                    hit(_FORBIDDEN_SYMBOLS[name], scope, node.lineno, "import " + name)

        elif isinstance(node, ast.Name):
            rule = _FORBIDDEN_SYMBOLS.get(node.id)
            if rule:
                hit(rule, scope, node.lineno, node.id)

        elif isinstance(node, ast.Attribute):
            rule = _FORBIDDEN_SYMBOLS.get(node.attr)
            if rule:
                hit(rule, scope, node.lineno, "." + node.attr)

        elif isinstance(node, ast.Call):
            func = node.func
            attr = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
            rule = _FORBIDDEN_CALLS.get(attr)
            if rule:
                hit(rule, scope, node.lineno, "呼叫 " + attr + "()")

        for child in ast.iter_child_nodes(node):
            walk(child, stack)

    walk(tree, [])
    return found


def _scan_all() -> set[tuple]:
    """掃描所有 GUI 檔，回傳 (規則, 檔名, 作用域) 集合。"""
    out: set[tuple] = set()
    for name in _gui_files():
        source = io.open(os.path.join(_ROOT, name), encoding="utf-8").read()
        out |= {(rule, fn, scope) for rule, fn, scope, _ln, _d in _scan_source(source, name)}
    return out


# ── 棘輪守門 ────────────────────────────────────────────────────────────────

class RedlineBaselineOutstandingWarning(UserWarning):
    """紅線基線仍有欠帳——提醒只看重點摘要行的人：綠燈 ≠ 合規。"""


def test_green_is_not_compliance():
    """本檔全綠**不等於**紅線已合規——這條測試讓語意出現在測試輸出裡。

    為什麼需要它：`pytest tests/test_gui_redlines.py` 的摘要行寫「N passed」，
    只看這行的人很容易以為「八條紅線都守住了」。實際上綠燈只代表
    「**沒有新增**違規」；紅線**現況仍有違規**，欠帳與理由登記在
    `GUI_BACKEND_CONTRACTS.md §3.1`。

    所以這條測試做兩件事：

    1. 發一個 warning，把上面那句話帶進每一份 pytest 輸出（摘要行會變成
       「N passed, 1 warning」，warning 內容在 warnings summary 裡）。
    2. 斷言基線**非空**——基線清空代表紅線真的乾淨了，此時這條會轉紅，
       逼人同步刪掉 §3.1 的欠帳表、更新本檔 docstring、並把審查報告的
       FINDING-001 標為已關閉。與 `test_baseline_is_not_stale` 是同一個棘輪的
       兩端：一頭守「別新增」，另一頭守「修好了要更新登記」。
    """
    warnings.warn(
        "test_gui_redlines 全綠只代表「沒有新增紅線違規」，不代表紅線已合規；"
        "現況違規與欠帳理由見 GUI_BACKEND_CONTRACTS.md §3.1。",
        RedlineBaselineOutstandingWarning,
        stacklevel=2,
    )
    assert _BASELINE, (
        "紅線基線已清空——紅線現在真的合規了。請同步：刪除 "
        "GUI_BACKEND_CONTRACTS.md §3.1 的欠帳表、更新本檔 docstring、"
        "並把審查報告的 FINDING-001 標為已關閉。"
    )


def test_gui_files_are_found():
    """掃不到檔案時後面全部會空轉變綠——先擋住這種假綠。"""
    files = _gui_files()
    assert "gui_workflow.py" in files and "real_flow_gui_main.py" in files
    assert len(files) >= 10


def test_no_unregistered_violation():
    """出現基線以外的新違規就紅。"""
    new = sorted(_scan_all() - set(_BASELINE))
    assert not new, "新增 GUI 紅線違規（GUI_BACKEND_CONTRACTS.md §3）：\n" + "\n".join(
        "  %s %s::%s" % (rule, fn, scope) for rule, fn, scope in new
    )


def test_baseline_is_not_stale():
    """已登記的違規若被修掉，必須同步從基線刪除，否則基線會變成永久藉口。"""
    stale = sorted(set(_BASELINE) - _scan_all())
    assert not stale, "這些基線已不存在，請從 _BASELINE 刪除：\n" + "\n".join(
        "  %s %s::%s" % (rule, fn, scope) for rule, fn, scope in stale
    )


def test_baseline_is_documented():
    """每條基線都要寫「為什麼還在」——沒有理由的 allowlist 等於默許。"""
    undocumented = sorted(k for k, why in _BASELINE.items() if len(why.strip()) < 10)
    assert not undocumented, "基線缺理由：%r" % (undocumented,)


def test_all_eight_redlines_are_declared():
    assert set(REDLINES) == {"R%d" % i for i in range(1, 9)}
    assert all(desc.strip() for desc, _ in REDLINES.values())


# ── 掃描器自檢：證明每條規則真的會觸發 ───────────────────────────────────────

_SAMPLES = {
    "R1": "class _StructuredLog:\n    pass\n",
    "R2": "from arcgis_automation import execution_runtime\n",
    "R3": "import arcpy\n",
    "R4": "from arcgis_automation import jobs_store\n",
    "R5": "def f(env):\n    return env.detect_environment()\n",
    "R6": "from arcgis_automation.workflow.executor import execute_workflow\n",
    "R7": "def f(mcp):\n    return mcp.confirm_commit({})\n",
}


@pytest.mark.parametrize("rule", sorted(_SAMPLES))
def test_scanner_detects_each_rule(rule):
    """合成片段必須被抓到——否則規則等於沒有。"""
    hits = _scan_source(_SAMPLES[rule])
    assert any(h[0] == rule for h in hits), "掃描器漏抓 %s：%r" % (rule, hits)


def test_mock_assignment_is_not_a_bypass():
    """`mcp.confirm_commit.return_value = ...` 是 mock 設定，不是繞過閘門。"""
    src = "def f(mcp):\n    mcp.confirm_commit.return_value = {'success': True}\n"
    assert _scan_source(src) == []
