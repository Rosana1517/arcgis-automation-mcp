# -*- coding: utf-8 -*-
"""工作流範本存儲——「成功 run → 可復用範本」的最小可行版。

安全官護欄（security-audit-2026-10-18.md · C3/G-A10）：
- **純資料 JSON，無可執行欄位**：只允許 str/int/float/bool/null 標量，
  程式化字串（import/exec/arcpy/…）一律拒絕，「錄製」也不許落腳本；
- 落盤位置固定於 workspace/templates/templates.json，副檔名收斂為 .json；
- 每筆範本帶 content_sha256，reload 時重新校驗+重跑校驗，被手改壞的條目丟棄；
- 上限 50 筆（超出丟最舊）；原子寫（tmp + replace），寫失敗不影響執行。
"""
from __future__ import annotations

import hashlib
import json
import threading
import time
import uuid
from pathlib import Path

MAX_TEMPLATES = 50
MAX_STEPS = 20
MAX_PARAMS = 30
MAX_STR = 200

# 程式化字串黑名單（大小寫不敏感命中即拒）。工具名 Buffer_analysis 之類不受影響。
_CODE_MARKERS = (
    "import", "exec", "eval", "compile", "arcpy", "subprocess", "os.system",
    "popen", "__", "${", "$(", "open(", "getattr", "setattr", "lambda",
    "execfile", "system(", "eval(",
)
_SCALAR_TYPES = (str, int, float, bool, type(None))


class TemplateValidationError(ValueError):
    """範本內容違反純資料契約。"""


def _screen(text: str, what: str) -> str:
    low = text.lower()
    for marker in _CODE_MARKERS:
        if marker in low:
            raise TemplateValidationError("%s 含程式化字串（%r），違反純資料契約" % (what, marker))
    return text


def _scalar(value, what: str):
    if not isinstance(value, _SCALAR_TYPES):
        raise TemplateValidationError("%s 只允許字串/數值/布林/null，收到 %s" % (what, type(value).__name__))
    if isinstance(value, str):
        if len(value) > MAX_STR:
            raise TemplateValidationError("%s 超過 %d 字元" % (what, MAX_STR))
        _screen(value, what)
    return value


def _normalize_job(job) -> dict:
    """範本可攜帶的原始任務引數（job）——純資料、值標量化（dict/list 轉 JSON 字串）。"""
    if job is None:
        return None
    if not isinstance(job, dict) or not job or len(job) > 10:
        raise TemplateValidationError("job 必須是 ≤10 鍵的 object")
    out = {}
    for key, value in job.items():
        if not isinstance(key, str) or not key.strip() or len(key) > 40 or key.startswith("$"):
            raise TemplateValidationError("job 鍵不合法：%r" % (key,))
        _screen(key, "job 鍵")
        if isinstance(value, (dict, list)):
            value = json.dumps(value, ensure_ascii=False)
        out[key] = _scalar(value, "job[%s]" % key)
    return out


def validate_template(doc: dict) -> dict:
    """校驗並正規化一筆範本；不符合純資料契約即拋 TemplateValidationError。"""
    if not isinstance(doc, dict):
        raise TemplateValidationError("範本必須是 JSON object")
    name = doc.get("name")
    if not isinstance(name, str) or not name.strip() or len(name) > 80:
        raise TemplateValidationError("範本名稱必填（1–80 字元）")
    _screen(name, "範本名稱")
    trigger = doc.get("trigger") or "manual"
    agent = doc.get("agent") or ""
    for field, value in (("trigger", trigger), ("agent", agent)):
        if not isinstance(value, str) or len(value) > 40:
            raise TemplateValidationError("%s 必須是 ≤40 字元的字串" % field)
        _screen(value, field)
    steps = doc.get("steps")
    if not isinstance(steps, list) or not steps or len(steps) > MAX_STEPS:
        raise TemplateValidationError("steps 必須是 1–%d 個步驟的陣列" % MAX_STEPS)
    norm_steps = []
    for i, step in enumerate(steps):
        if not isinstance(step, dict):
            raise TemplateValidationError("步驟 %d 必須是 object" % (i + 1))
        s_name = step.get("name")
        s_tool = step.get("tool")
        for label, value in (("步驟名", s_name), ("工具名", s_tool)):
            if not isinstance(value, str) or not value.strip() or len(value) > 80:
                raise TemplateValidationError("步驟 %d 的%s必填（1–80 字元）" % (i + 1, label))
            _screen(value, "步驟 %d 的%s" % (i + 1, label))
        params = step.get("params") or []
        if not isinstance(params, list) or len(params) > MAX_PARAMS:
            raise TemplateValidationError("步驟 %d 的 params 必須是 ≤%d 項的陣列" % (i + 1, MAX_PARAMS))
        norm_params = []
        for j, p in enumerate(params):
            if not isinstance(p, dict) or "k" not in p or "v" not in p:
                raise TemplateValidationError("步驟 %d 參數 %d 必須是 {k, v}" % (i + 1, j + 1))
            key = p["k"]
            if not isinstance(key, str) or not key.strip() or len(key) > 40 or key.startswith("$"):
                raise TemplateValidationError("步驟 %d 參數 %d 的鍵不合法" % (i + 1, j + 1))
            _screen(key, "步驟 %d 參數鍵" % (i + 1))
            norm_params.append({"k": key, "v": _scalar(p["v"], "步驟 %d 參數 %s" % (i + 1, key))})
        norm_steps.append({"name": s_name, "tool": s_tool, "params": norm_params})
    return {"name": name, "trigger": trigger, "agent": agent, "steps": norm_steps,
            "job": _normalize_job(doc.get("job"))}


def _content_sha256(template: dict) -> str:
    basis = json.dumps(template, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(basis.encode("utf-8")).hexdigest()[:16]


class TemplateStore:
    """templates.json 的原子讀寫（仿 labels.json 模式 + 純資料契約）。"""

    def __init__(self, path: Path):
        self._path = path
        self._lock = threading.Lock()
        path.parent.mkdir(parents=True, exist_ok=True)

    def _load(self) -> list:
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        docs = data.get("templates") if isinstance(data, dict) else None
        return docs if isinstance(docs, list) else []

    def _revalidated(self, docs: list) -> list:
        """reload 重新校驗：sha256 不符或純資料契約被破壞的條目直接丟棄。"""
        kept = []
        for doc in docs:
            try:
                if doc.get("content_sha256") and doc["content_sha256"] != _content_sha256(
                        {k: doc.get(k) for k in ("name", "trigger", "agent", "steps", "job")}):
                    continue
                validate_template(doc)
                kept.append(doc)
            except TemplateValidationError:
                continue
        return kept

    def list(self) -> list:
        with self._lock:
            docs = self._revalidated(self._load())
        docs.sort(key=lambda d: str(d.get("created_at") or ""), reverse=True)
        return docs

    def save(self, doc: dict) -> dict:
        normalized = validate_template(doc)
        with self._lock:
            docs = self._revalidated(self._load())
            record = dict(normalized)
            record["id"] = uuid.uuid4().hex[:8]
            record["created_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            record["content_sha256"] = _content_sha256(normalized)
            docs.insert(0, record)
            del docs[MAX_TEMPLATES:]
            self._atomic_write(docs)
        return {"id": record["id"], "ok": True}

    def _atomic_write(self, docs: list) -> None:
        tmp = self._path.with_suffix(".tmp")
        try:
            tmp.write_text(json.dumps({"templates": docs}, ensure_ascii=False, indent=1),
                           encoding="utf-8")
            tmp.replace(self._path)
        except OSError:
            try:
                tmp.unlink()
            except OSError:
                pass
            raise
