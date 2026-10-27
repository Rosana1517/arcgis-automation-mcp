# -*- coding: utf-8 -*-
"""範本端點的業務邏輯（自 service.py 拆出：單檔 300 行上限，ARCH.md 第 11 節）。

兩種來源（業務語義與拆檔前完全一致）：
① run_id——只綁 accepted/succeeded 的 run，steps 由服務端從該 run 自身規格
   重建（客戶端送的 steps 一律丟棄，杜絕串改，C3）；
② steps——手動工作流／新增工作流，過純資料契約校驗（TemplateStore）。
"""
from __future__ import annotations

from templates import TemplateValidationError


def list_templates(store) -> dict:
    return {"templates": store.list()}


def save_template(store, meta, run_store, payload: dict, stringify) -> dict:
    run_id = payload.get("run_id")
    if run_id:
        run = run_store.get_run(str(run_id))
        if not run or run.get("status") not in ("accepted", "succeeded"):
            raise TemplateValidationError(
                "run 不存在或狀態不允許存為範本（需 accepted/succeeded）")
        spec = meta.spec_for(str(run_id))
        if not spec or not isinstance(spec.get("arguments"), dict):
            raise TemplateValidationError("找不到該 run 的規格（run_specs 側表無記錄）")
        args = spec["arguments"]
        steps = [{
            "name": "緩衝分析 Buffer_analysis",
            "tool": "Buffer_analysis",
            "params": [{"k": k, "v": stringify(v)} for k, v in args.items()],
        }]
        doc = {
            "name": (payload.get("name") or spec.get("label") or "Buffer 範本").strip(),
            "trigger": payload.get("trigger") or "manual",
            "agent": payload.get("agent") or "",
            "steps": steps,
            "job": args,
        }
        return store.save(doc)
    doc = {
        "name": payload.get("name"),
        "trigger": payload.get("trigger") or "manual",
        "agent": payload.get("agent") or "",
        "steps": payload.get("steps"),
        "job": payload.get("job"),
    }
    return store.save(doc)


__all__ = ["list_templates", "save_template"]
