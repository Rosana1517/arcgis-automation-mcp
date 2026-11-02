# -*- coding: utf-8 -*-
"""SPEC v2.5 §49/§50/§67 Phase 2：Ollama 真跑 Golden 評測（real_machine 等級）。

這支是 §67 Phase 2 Gate 缺的「Ollama 真跑 + §50 跑分」。它**真的連本機 Ollama**，
把 `src/arcgis_automation/eval` 的 golden 任務餵進 `plan_operations`，產出 §49 指標，
並把結果以 R2 三件套回寫 §40 `ProviderModelProfile`。

鐵律（對齊 realmachine_buffer_orchestrator_acceptance.py 與 AGENTS.md R1/R2/R7）：
- Ollama 不可用（沒裝 / 沒開 / 非迴環）→ 印 `NOT_RUN` 並附原因，**不寫 profile**、
  **不宣稱**任何模型能力；退出碼 0（可用性是機器狀態，不是程式碼對錯，R1/R7）。
- 只有真的連上、真的跑完，才落一筆帶**取證時間 + 取證命令 + 原始輸出**的快照
  （R2 三件套），並把 eval_dataset_version + 模型 digest 蓋進 profile。
- `realmachine_` 前綴不會被 pytest 收集；本檔不是 unit 測試，不證明程式碼正確性，
  只在有機器時產出可復現的真模型分數。

用法：
    "C:/Program Files/Python39/python.exe" tests/realmachine_golden_eval.py \
        [--runs 3] [--model llama3] [--out <snapshot.json>]
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

from arcgis_automation.eval import run_eval  # noqa: E402
from arcgis_automation.eval.runner import record_to_profile  # noqa: E402
from arcgis_automation.llm_clients.ollama_client import (  # noqa: E402
    DEFAULT_BASE_URL,
    PROVIDER,
    OllamaClient,
    OllamaNotLocalError,
    ollama_profile,
)
from arcgis_automation.provider_profile import ProviderProfileStore  # noqa: E402

_DEFAULT_OUT = REPO_ROOT / "deliverables" / "engineering-assurance" / "evals"


def _tags_url(base_url: str) -> str:
    """由 OpenAI 相容 base_url（…/v1）推得 Ollama 原生 /api/tags 探活端點。"""
    origin = base_url.rstrip("/")
    if origin.endswith("/v1"):
        origin = origin[: -len("/v1")]
    return origin + "/api/tags"


def _probe_ollama(base_url: str) -> tuple[list[dict[str, Any]] | None, str]:
    """回傳 (models, reason)。models 為 None＝不可用，reason 說明原因。"""
    url = _tags_url(base_url)
    try:
        with urllib.request.urlopen(url, timeout=5) as resp:  # noqa: S310 本機迴環
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.URLError as exc:
        return None, "連不上 Ollama（%s）：%r" % (url, exc.reason)
    except (ValueError, OSError) as exc:
        return None, "探活回應無法解析（%s）：%r" % (url, exc)
    models = payload.get("models") if isinstance(payload, dict) else None
    if not models:
        return None, "Ollama 可連但未安裝任何模型（%s）——先 `ollama pull`" % url
    return models, "ok"


def _pick_model(models: list[dict[str, Any]], wanted: str) -> dict[str, Any] | None:
    for entry in models:
        name = str(entry.get("name", ""))
        if name == wanted or name.split(":")[0] == wanted:
            return entry
    return None


def _not_run(reason: str) -> int:
    print("[NOT_RUN] golden_eval：%s" % reason)
    print("依 R1/R7：可用性屬機器狀態，不宣稱已驗證；profile 未寫入。")
    return 0


def _write_snapshot(out_dir: Path, snapshot: dict[str, Any]) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = snapshot["captured_at"].replace(":", "").replace("-", "")
    path = out_dir / ("golden-eval-%s.json" % stamp[:15])
    path.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2),
                    encoding="utf-8")
    return path


def main() -> int:
    parser = argparse.ArgumentParser(description="Ollama 真跑 Golden 評測")
    parser.add_argument("--runs", type=int, default=3, help="每 case 重複次數")
    parser.add_argument("--model", default="llama3", help="Ollama 模型名")
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL)
    parser.add_argument("--out", default=str(_DEFAULT_OUT), help="快照輸出目錄")
    args = parser.parse_args()

    models, reason = _probe_ollama(args.base_url)
    if models is None:
        return _not_run(reason)
    entry = _pick_model(models, args.model)
    if entry is None:
        available = ", ".join(str(m.get("name", "")) for m in models)
        return _not_run("指定模型 %r 未安裝（現有：%s）" % (args.model, available))

    model_name = str(entry.get("name", args.model))
    # 模型版本綁真實 digest/modified_at，供應商換版時 §40 digest 自動失配（R2）。
    model_version = str(entry.get("digest", "") or entry.get("modified_at", ""))

    try:
        client = OllamaClient(base_url=args.base_url, model=model_name)
    except OllamaNotLocalError as exc:
        return _not_run("端點非迴環，拒絕外洩：%s" % exc)

    command = ("python tests/realmachine_golden_eval.py --runs %d --model %s"
               % (args.runs, model_name))
    report = run_eval(client, provider=PROVIDER, model=model_name,
                      runs=args.runs, model_version=model_version,
                      prompt_version="llm_client.plan_operations",
                      policy_version="LOCAL_ONLY")

    store = ProviderProfileStore()
    verified = record_to_profile(
        store, report, base_profile=ollama_profile(model_name, args.base_url))

    snapshot = {
        "captured_at": datetime.now(timezone.utc).isoformat(),  # R2 取證時間
        "capture_command": command,                              # R2 取證命令
        "evidence_level": "real_machine",
        "report": report.to_dict(),                              # R2 原始輸出
        "profile_store": str(store.path),
        "profile_verified_at": verified.verified_at,
        "profile_eval_dataset_version": verified.eval_dataset_version,
        "profile_model_digest": verified.model_digest,
    }
    out_path = _write_snapshot(Path(args.out), snapshot)

    print("[DONE] golden_eval real_machine：%s runs=%d" % (model_name, args.runs))
    print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
    print("snapshot: %s" % out_path)
    print("profile:  %s （eval_dataset_version=%s）"
          % (store.path, verified.eval_dataset_version))
    return 0


if __name__ == "__main__":
    sys.exit(main())
