# -*- coding: utf-8 -*-
"""dev pin ↔ CI lock 一致性護欄（2026-11-07，#19 假綠燈）。

1A 之後 `ci.yml` 兩個 job 都吃 `requirements-ci.lock`，但
`requirements-dev.txt` 仍是 pip-compile 的輸入、也被
`dependency-audit.yml` 直接安裝。Dependabot #19 只把 dev.txt 的 mypy
改成 1.20.2，lock 沒同步 → CI log 逐字仍是
`Collecting mypy==1.19.1 (from -r requirements-ci.lock (line 48))`，
五條 checks 卻全 pass。「升級已驗證」是假的。

本護欄把「改 dev pin 卻沒重新 pip-compile」變成測試紅。刻意純文字比對：
不 import pip、不查已安裝環境、Py3.9 基準下也不需要 TOML 解析器
（沿用 `test_optional_extras.py` 的最小解析做法）。

邊界（R1／R7／R8）：只證明**宣告一致**；不證明 CI 真的裝到新版、
不證明該版本在 Py3.9 可裝、不證明 pip-audit 掃過 lock 本身、
也不等於真機驗收或 release-ready。
"""
from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DEV_PINS = REPO / "requirements-dev.txt"
CI_LOCK = REPO / "requirements-ci.lock"
PYPROJECT = REPO / "pyproject.toml"
CI_WORKFLOW = REPO / ".github/workflows/ci.yml"

# 頂格 `name==version`；lock 裡縮排的 `# via ...` 與檔頭註解都不算 pin。
_PIN_LINE = re.compile(r"^([A-Za-z0-9][A-Za-z0-9_.-]*)==([^\s#]+)\s*$")
_INSTALL_LOCK = re.compile(
    r"^\s+(?:python -m )?pip install -r requirements-ci\.lock\s*$", re.M)
_DEV_EXTRA_LINE = re.compile(r"^\s*dev\s*=\s*\[(.*?)\]\s*(?:#.*)?$", re.M)

KNOWN_DEV_PACKAGES = {"pytest", "ruff", "mypy", "flask", "psutil"}
RECOMPILE_HINT = (
    "請在 Windows／Py3.9 重新產出 lock：\n"
    "  pip-compile --extra=excel --output-file=requirements-ci.lock "
    "pyproject.toml requirements-dev.txt"
)


def _normalize(name: str) -> str:
    """PEP 503：大小寫與 `-_.` 視為同一套件名。"""
    return re.sub(r"[-_.]+", "-", name).lower()


def _read_pins(path: Path) -> dict[str, str]:
    """只收「頂格」的 `name==version`，縮排的 pip-compile 註解不收。"""
    pins: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        if not raw.strip() or raw[:1].isspace() or raw.lstrip().startswith("#"):
            continue
        match = _PIN_LINE.match(raw)
        if match:
            pins[_normalize(match.group(1))] = match.group(2)
    return pins


def _mismatches(dev: dict[str, str], lock: dict[str, str]) -> list[str]:
    """dev.txt 的每個 pin 都必須在 ci lock 裡，且版本逐字相同。"""
    problems = []
    for name in sorted(dev):
        if name not in lock:
            problems.append(
                "%s==%s 只存在於 requirements-dev.txt，ci lock 缺此 pin"
                % (name, dev[name]))
        elif dev[name] != lock[name]:
            problems.append("%s：dev=%s／ci lock=%s" % (name, dev[name], lock[name]))
    return problems


# ── 護欄自身 ────────────────────────────────────────────────────────
def test_parser_actually_found_the_known_pins():
    """解析若靜默失敗，下面每條都變成空集合的恆綠——先把這件事釘死。"""
    dev = _read_pins(DEV_PINS)
    lock = _read_pins(CI_LOCK)
    assert KNOWN_DEV_PACKAGES <= set(dev), (
        "已知的 dev pin 沒被解析出來，代表格式變了或解析器壞了：%r" % (sorted(dev),))
    assert len(lock) >= 20, (
        "ci lock 只解析出 %d 個 pin，解析器可能壞了：%r" % (len(lock), sorted(lock)))
    assert KNOWN_DEV_PACKAGES <= set(lock), (
        "ci lock 少了已知的 dev pin，解析結果異常：%r" % (sorted(lock),))


def test_mismatch_detector_catches_a_drifted_pin():
    """負向驗證：餵一份「dev 升級、lock 沒動」的資料，比對必須報差異。

    少了這條，把 `_mismatches` 改成永遠回空 list，上面的測試照樣全綠。
    """
    dev = {"mypy": "1.20.2", "pytest": "8.4.2"}
    lock = {"mypy": "1.19.1", "pytest": "8.4.2"}
    problems = _mismatches(dev, lock)
    assert len(problems) == 1 and "mypy" in problems[0], (
        "漂移沒被抓到，護欄已失效：%r" % (problems,))
    assert "1.20.2" in problems[0] and "1.19.1" in problems[0]
    assert not _mismatches(dev, {"mypy": "1.20.2", "pytest": "8.4.2"}), (
        "兩邊一致時不該報錯")
    assert len(_mismatches({"ghost": "9.9"}, lock)) == 1, (
        "lock 缺 pin 的狀況也要被抓到")


# ── 一致性本體 ──────────────────────────────────────────────────────
def test_every_dev_pin_matches_the_ci_lock():
    """改 requirements-dev.txt 卻沒重新 pip-compile → 此測試紅。"""
    problems = _mismatches(_read_pins(DEV_PINS), _read_pins(CI_LOCK))
    assert not problems, (
        "dev pin 與 requirements-ci.lock 不一致（CI 會裝到舊版，形成假綠燈）：\n"
        + "\n".join(problems) + "\n" + RECOMPILE_HINT)


def test_pyproject_dev_extra_names_match_dev_pins():
    """dev extra 的套件集合必須等於 dev pin 集合（#15 補宣告的那一類缺口）。"""
    match = _DEV_EXTRA_LINE.search(PYPROJECT.read_text(encoding="utf-8"))
    assert match, "解析不到 [project.optional-dependencies] 的 dev 陣列"
    extra = {_normalize(n) for n in re.findall(r'"([^"]*)"', match.group(1))}
    dev = set(_read_pins(DEV_PINS))
    assert extra == dev, (
        "dev extra 與 requirements-dev.txt 的套件集合不一致："
        "只在前者的 %r／只在後者的 %r" % (sorted(extra - dev), sorted(dev - extra)))


def test_ci_really_installs_from_the_ci_lock():
    """1A 不能倒退：ci.yml 兩個 job 的安裝指令都要吃 ci lock。

    只數「實際安裝指令行」，不數註解裡出現的檔名；`dependency-audit.yml`
    刻意直接裝 `.[excel,mcp]` 與 dev.txt，不在本測試範圍內。
    """
    workflow = CI_WORKFLOW.read_text(encoding="utf-8")
    assert len(_INSTALL_LOCK.findall(workflow)) >= 2, (
        "ci.yml 少於兩處 `pip install -r requirements-ci.lock`，"
        "可能有 job 退回吃未 pin 的相依（1A 倒退）")
    assert "pip install -r requirements-dev.txt" not in workflow, (
        "ci.yml 不該直接安裝 requirements-dev.txt（版本真相在 ci lock）")
