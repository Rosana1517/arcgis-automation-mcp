# -*- coding: utf-8 -*-
"""兩份 runtime lock 的「頂層 pin ↔ 來源宣告」保鮮護欄（2026-11-07，D-037）。

D-036 幫 CI 的版本真相 `requirements-ci.lock` 補了 dev pin 一致性護欄，但另外
兩份**沒有任何安裝流程消費**的稽核快照仍會靜默過期：

  - `requirements.lock`（Py3.9，`excel` + `console`）
  - `arcmap_mcp_server/requirements.lock`（Py3.13，`mcp[cli]` + `openpyxl`）

兩者都是「來源宣告 → pip-compile → 鎖檔」的產物。來源改了套件名或版本範圍卻
沒重新 compile，過去沒有任何測試會紅；直到有人照著舊快照裝環境才會發現。
本護欄把這種漂移變成測試紅，與 D-036 對稱。刻意純文字比對：只讀檔案、只用
`re` / `pathlib`，不 import pip 或 packaging、不查已裝環境、不連網、不跑
pip-compile（CI 離線，且全集要快）。

**覆蓋邊界（R1／R8）**：本類護欄只比對**頂層 pin 文字**與來源宣告（名稱集合
＋精確版本是否落在宣告範圍），**不涵蓋 transitive**；transitive 那層由
dependabot + pip-audit 守。它不證明 lock 可安裝、不證明該版本在對應 Python
基準可解析、不證明 pip-audit 掃過 lock 檔本身，不等於真機驗收或 release-ready。
"""
from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
ROOT_LOCK = REPO / "requirements.lock"
ROOT_PYPROJECT = REPO / "pyproject.toml"
ARCMAP_LOCK = REPO / "arcmap_mcp_server" / "requirements.lock"
ARCMAP_PYPROJECT = REPO / "arcmap_mcp_server" / "pyproject.toml"

# 頂格 `name==version`；容許 extras（`mcp[cli]==1.30.0`）。縮排的 `# via ...`
# 與檔頭治理註記都不算 pin（沿用 test_dev_pin_lock_consistency.py 的做法）。
_PIN_LINE = re.compile(r"^([A-Za-z0-9][A-Za-z0-9_.\[\]-]*)==([^\s#]+)\s*$")
_EXTRA_ARRAY = re.compile(r"^\s*(excel|console)\s*=\s*\[(.*?)\]\s*(?:#.*)?$", re.M)
# arcmap 的 dependencies 是多行陣列，且內容含 `mcp[cli]` 的 `]`；用「行首的 ]」
# 收尾才不會被 extras 括號截斷。
_DEPS_ARRAY = re.compile(r"^dependencies\s*=\s*\[(.*?)^\]", re.M | re.S)
_QUOTED = re.compile(r'"([^"]*)"')
_REQ_SPLIT = re.compile(r"^([A-Za-z0-9][A-Za-z0-9_.\[\]-]*)\s*(.*)$")
_SPEC_PART = re.compile(r"^(>=|<=|==|!=|>|<)\s*([0-9][0-9A-Za-z.+-]*)$")

# 護欄自身：解析器若靜默失敗，下面的一致性測試會變成空集合恆綠。
KNOWN_ROOT_DIRECT = {"openpyxl", "pywebview"}
KNOWN_ARCMAP_DIRECT = {"mcp[cli]", "openpyxl"}
MIN_ROOT_PINS = 10
MIN_ARCMAP_PINS = 30

RECOMPILE_HINT_ROOT = (
    "請在 Windows／Py3.9 重新產出快照：\n"
    "  pip-compile --extra=console --extra=excel "
    "--output-file=requirements.lock pyproject.toml"
)
RECOMPILE_HINT_ARCMAP = (
    "請在 Py3.13 重新產出快照：\n"
    "  pip-compile --output-file=arcmap_mcp_server/requirements.lock "
    "arcmap_mcp_server/pyproject.toml"
)


def _normalize(name: str) -> str:
    """PEP 503：大小寫與 `-_.` 視為同一套件名（extras 後綴保留）。"""
    return re.sub(r"[-_.]+", "-", name).lower()


def _read_pins(path: Path) -> dict[str, str]:
    """lock 裡所有頂格 pin（含 transitive），供解析器自證用。"""
    pins: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        match = _PIN_LINE.match(raw)
        if match:
            pins[_normalize(match.group(1))] = match.group(2)
    return pins


def _read_direct_pins(path: Path) -> dict[str, str]:
    """只收「來源是專案 pyproject」的頂層 pin。

    pip-compile 會在直接相依底下標 `# via <專案> (…pyproject.toml)`；transitive
    的 `# via` 只列上游套件名。注意兩份 lock 的寫法不同：根 lock 是
    `(pyproject.toml)`，arcmap lock 是 `(arcmap_mcp_server/pyproject.toml)`，
    所以用 `pyproject.toml)` 收尾判斷，不能逐字比對整段括號。
    """
    direct: dict[str, str] = {}
    pending: tuple[str, str] | None = None
    for raw in path.read_text(encoding="utf-8").splitlines():
        match = _PIN_LINE.match(raw)
        if match:
            pending = (_normalize(match.group(1)), match.group(2))
            continue
        if raw[:1].isspace() and raw.lstrip().startswith("#"):
            if pending and "pyproject.toml)" in raw:
                direct[pending[0]] = pending[1]
    return direct


def _split_req(text: str) -> tuple[str, str]:
    """`mcp[cli]>=1.9.4,<2` → (`mcp[cli]`, `>=1.9.4,<2`)；無約束 → 空字串。"""
    match = _REQ_SPLIT.match(text.strip())
    if not match:
        raise AssertionError("來源需求無法解析：%r" % (text,))
    return _normalize(match.group(1)), match.group(2).strip()


def _root_source() -> dict[str, str]:
    """根 pyproject 的 excel + console extras（runtime lock 的兩個 --extra）。"""
    blocks = _EXTRA_ARRAY.findall(ROOT_PYPROJECT.read_text(encoding="utf-8"))
    return dict(_split_req(req) for _label, block in blocks
                for req in _QUOTED.findall(block))


def _arcmap_source() -> dict[str, str]:
    """MCP server 的 [project].dependencies（其 lock 的唯一輸入）。"""
    match = _DEPS_ARRAY.search(ARCMAP_PYPROJECT.read_text(encoding="utf-8"))
    if match is None:
        raise AssertionError("解析不到 arcmap_mcp_server/pyproject.toml 的 dependencies")
    return dict(_split_req(req) for req in _QUOTED.findall(match.group(1)))


def _version_key(text: str) -> tuple[int, ...]:
    return tuple(int(n) for n in re.findall(r"\d+", text))


def _satisfies(version: str, spec: str) -> bool:
    """精確 pin 是否落在來源宣告範圍；來源只宣告名稱（無約束）視為相容。

    只認本專案目前用到的比較子。認不得的約束回 False（不靜默放行）——
    日後 pyproject 改用新語法時，護欄會紅，請順手補解析，別拔掉檢查。
    """
    if not spec:
        return True
    ver = _version_key(version)
    for part in spec.split(","):
        match = _SPEC_PART.match(part.strip())
        if match is None:
            return False
        op, bound = match.group(1), _version_key(match.group(2))
        if op == ">=" and not ver >= bound:
            return False
        if op == "<=" and not ver <= bound:
            return False
        if op == ">" and not ver > bound:
            return False
        if op == "<" and not ver < bound:
            return False
        if op == "==" and not ver == bound:
            return False
        if op == "!=" and not ver != bound:
            return False
    return True


def _compare(snapshot: dict[str, str], source: dict[str, str]) -> list[str]:
    """頂層 pin ↔ 來源宣告；每條差異都印「套件 快照版 vs 來源版」。"""
    problems = []
    for name in sorted(set(snapshot) | set(source)):
        snap = snapshot.get(name, "<缺 pin>")
        spec = source.get(name)
        if spec is None:
            problems.append("%s 快照版 %s vs 來源版 <未宣告>" % (name, snap))
        elif name not in snapshot:
            problems.append("%s 快照版 <缺 pin> vs 來源版 %s"
                            % (name, spec or "<僅宣告名稱>"))
        elif not _satisfies(snap, spec):
            problems.append("%s 快照版 %s vs 來源版 %s（未落在宣告範圍）"
                            % (name, snap, spec or "<僅宣告名稱>"))
    return problems


# ── 護欄自身 ──────────────────────────────────────────────────────────────
def test_parsers_found_the_known_pins():
    """解析若靜默失敗，下面兩條一致性測試會變成空集合恆綠——先釘死。"""
    root_all, root_direct = _read_pins(ROOT_LOCK), _read_direct_pins(ROOT_LOCK)
    arcmap_all = _read_pins(ARCMAP_LOCK)
    arcmap_direct = _read_direct_pins(ARCMAP_LOCK)
    assert len(root_all) >= MIN_ROOT_PINS, (
        "根 lock 只解析出 %d 個 pin：%r" % (len(root_all), sorted(root_all)))
    assert KNOWN_ROOT_DIRECT <= set(root_direct), (
        "根 lock 的直接來源 pin 解析異常：%r" % (sorted(root_direct),))
    assert len(arcmap_all) >= MIN_ARCMAP_PINS, (
        "MCP lock 只解析出 %d 個 pin：%r" % (len(arcmap_all), sorted(arcmap_all)))
    assert KNOWN_ARCMAP_DIRECT <= set(arcmap_direct), (
        "MCP lock 的直接來源 pin 解析異常：%r" % (sorted(arcmap_direct),))
    # 來源端只自證「解析沒靜默失敗」；套件名或範圍漂移交給下面兩條一致性
    # 測試用「套件 快照版 vs 來源版」的標準訊息回報，別讓自證先搶著紅。
    root_source, arcmap_source = _root_source(), _arcmap_source()
    assert len(root_source) >= 2, (
        "pyproject 的 excel/console 宣告解析異常：%r" % (sorted(root_source),))
    assert len(arcmap_source) >= 2, (
        "arcmap pyproject 的 dependencies 解析異常：%r" % (sorted(arcmap_source),))


def test_mismatch_detector_bites_on_a_drifted_snapshot():
    """負向自證：故意塞不一致資料，比對函式必須報差異，不能恆綠。"""
    source = {"openpyxl": ">=3.2,<4"}
    problems = _compare({"openpyxl": "3.1.5"}, source)
    assert len(problems) == 1 and "openpyxl" in problems[0], (
        "漂移沒被抓到，護欄已失效：%r" % (problems,))
    assert "快照版 3.1.5 vs 來源版 >=3.2,<4" in problems[0]
    assert not _compare({"openpyxl": "3.2.1"}, source), "兩邊相容時不該報錯"
    assert len(_compare({}, {"openpyxl": ">=3.1,<4"})) == 1, "lock 缺 pin 要被抓到"
    assert len(_compare({"ghost": "9.9"}, {})) == 1, "來源未宣告的頂層 pin 要被抓到"


# ── 一致性本體 ────────────────────────────────────────────────────────────
def test_root_runtime_lock_top_level_pins_match_pyproject_extras():
    """改 pyproject 的 excel/console 宣告卻沒重新 pip-compile → 此測試紅。"""
    problems = _compare(_read_direct_pins(ROOT_LOCK), _root_source())
    assert not problems, (
        "requirements.lock 頂層 pin 與 pyproject 的 excel/console 宣告不一致：\n"
        + "\n".join(problems) + "\n" + RECOMPILE_HINT_ROOT)


def test_arcmap_runtime_lock_top_level_pins_match_source():
    """改 arcmap_mcp_server/pyproject.toml 卻沒重新 pip-compile → 此測試紅。"""
    problems = _compare(_read_direct_pins(ARCMAP_LOCK), _arcmap_source())
    assert not problems, (
        "arcmap_mcp_server/requirements.lock 頂層 pin 與其來源宣告不一致：\n"
        + "\n".join(problems) + "\n" + RECOMPILE_HINT_ARCMAP)
