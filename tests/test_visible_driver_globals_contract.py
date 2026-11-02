# -*- coding: utf-8 -*-
"""driver 與 actions 之間的「隱式 globals 契約」必須機械化釘住。

為什麼需要這條測試：`visible_qgis_driver.py` 用 `--code` 載入後，會把
`visible_qgis_driver_actions.py` 的原始碼 `exec` 進**自己的 module globals**。
於是 actions 裡那些看起來是「自由變數」的名字（`_state`、`_write`、`PROJECT`…）
其實全部來自 driver 的模組級定義。

問題是這件事**沒有任何靜態檢查**：`pyproject.toml` 對 actions 關閉了 ruff 的
F821（undefined name），因為它本來就會把 driver 的 globals 當成已定義。所以
driver 那邊改個變數名、或刪掉一個常數，actions 照樣 import 得進來、單元測試
照樣全綠——**只有真的在 QGIS 裡跑起來才會 NameError**，而那是本專案最難重現
的一類失敗（要真機、要 QGIS 視窗、要等 20 秒啟動）。

所以這裡用 AST 直接比對：actions 載入（Load）但沒有在自己檔案裡綁定的名字，
每一個都必須能在 driver 的模組級 globals 裡找到。
"""
from __future__ import annotations

import ast
import builtins
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DRIVER_PATH = PROJECT_ROOT / "src" / "arcgis_automation" / "visible_qgis_driver.py"
ACTIONS_PATH = PROJECT_ROOT / "src" / "arcgis_automation" / "visible_qgis_driver_actions.py"


def _parse(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def _target_names(node: ast.AST) -> set[str]:
    """把賦值目標（含 tuple 解包）攤平成名字集合。"""
    if isinstance(node, ast.Name):
        return {node.id}
    if isinstance(node, (ast.Tuple, ast.List)):
        names: set[str] = set()
        for element in node.elts:
            names |= _target_names(element)
        return names
    return set()


def _module_level_names(tree: ast.Module) -> set[str]:
    """模組層級的綁定；`if` / `try` / `with` 區塊內的也算（那些常是條件式定義）。"""
    names: set[str] = set()

    def visit(body: list[ast.stmt]) -> None:
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                names.add(node.name)
            elif isinstance(node, ast.Assign):
                for target in node.targets:
                    names.update(_target_names(target))
            elif isinstance(node, (ast.AnnAssign, ast.AugAssign)):
                names.update(_target_names(node.target))
            elif isinstance(node, (ast.Import, ast.ImportFrom)):
                for alias in node.names:
                    names.add(alias.asname or alias.name.split(".")[0])
            elif isinstance(node, (ast.If, ast.Try, ast.With, ast.For, ast.While)):
                for field in ("body", "orelse", "finalbody"):
                    nested = getattr(node, field, None)
                    if nested:
                        visit(nested)
                for handler in getattr(node, "handlers", []) or []:
                    visit(handler.body)

    visit(tree.body)
    return names


def _free_names(tree: ast.Module) -> set[str]:
    """模組內被讀取、但沒有在自己檔案裡綁定的名字（＝預期來自 driver 的 globals）。"""
    bound: set[str] = set()
    loaded: set[str] = set()

    for node in ast.walk(tree):
        if isinstance(node, ast.arg):                       # 函式與 lambda 的參數
            bound.add(node.arg)
        elif isinstance(node, ast.Name):
            (bound if isinstance(node.ctx, ast.Store) else loaded).add(node.id)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            bound.add(node.name)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                bound.add(alias.asname or alias.name.split(".")[0])
        elif isinstance(node, ast.ExceptHandler) and node.name:
            bound.add(node.name)
        # 刻意不處理 `ast.Global`：`global X` 的語義就是「X 來自 driver 的 globals」，
        # 不該算成本檔案的綁定——它正是這條測試要驗的東西。

    return loaded - bound - set(dir(builtins))


def test_actions_free_names_exist_in_driver_globals():
    """actions 用到的每一個外部名字，都必須在 driver 的模組級 globals 裡。"""
    driver_names = _module_level_names(_parse(DRIVER_PATH))
    actions_tree = _parse(ACTIONS_PATH)
    free = _free_names(actions_tree) - _module_level_names(actions_tree)

    missing = sorted(free - driver_names)
    assert not missing, (
        "visible_qgis_driver_actions.py 使用了以下名字，但 "
        "visible_qgis_driver.py 的模組級 globals 沒有它們：\n  %s\n"
        "actions 是被 exec 進 driver 的 globals 的，所以這些名字在匯入時不會報錯、"
        "單元測試也不會紅——只會在 QGIS 裡真的跑到那一行時 NameError。\n"
        "修法：在 driver 補上定義，或改掉 actions 裡的引用。" % "\n  ".join(missing)
    )


def test_the_scan_actually_finds_shared_names():
    """防止這條測試變成空轉：解析若壞掉、一個名字都沒收到，上面那條會假綠。"""
    free = _free_names(_parse(ACTIONS_PATH)) - _module_level_names(_parse(ACTIONS_PATH))
    # 這幾個是 driver/actions 之間最核心的共用狀態，缺一不可
    for expected in ("_state", "_write"):
        assert expected in free, (
            "AST 掃描沒有把 %r 認成自由變數——掃描邏輯本身可能壞了，"
            "上一個測試的綠燈不可信。" % expected
        )
    assert len(free) >= 5, "只掃到 %d 個自由變數，明顯少於預期，掃描邏輯可疑。" % len(free)
