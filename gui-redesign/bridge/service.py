# -*- coding: utf-8 -*-
"""橋接服務的業務層：組裝 orchestrator、plan／執行／取消／查詢。

紅線（GUI_BACKEND_CONTRACTS.md §3）：只有這一層碰 RunStore 與 orchestrator；
前端（HTML/Alpine）永遠只看到這裡轉出來的 JSON。

安全官護欄落地（security-audit-2026-10-18.md，動工前置條件）：
- G-A1 兩段式執行：/api/execute 必須攜帶先前 plan/preview 得到的 digest，
  由 orchestrator.submit 比對 pending 預覽——單請求自動核准路徑已拆除；
- G-A2 真人核准：approved_by 不可為空；danger 級風險必須帶 typed confirmation
  （approve_text），在應用層收口，UI 捷徑與直接打 API 都繞不過；
- G-A8/C2 審計閉環：plan/execute 的角色、核准者、digest、風險等級與規則
  指徵寫入 bridge_audit.log（store_meta.MetaStore）。
"""
from __future__ import annotations

import os
import sys
import threading
import time
from pathlib import Path

BRIDGE_DIR = Path(__file__).resolve().parent
REPO_ROOT = BRIDGE_DIR.parent.parent          # .../ArcGIS自動化操控
SRC_ROOT = REPO_ROOT / "src"
sys.path.insert(0, str(SRC_ROOT))

RUN_STORE_PATH = BRIDGE_DIR / "runs.db"
LABELS_PATH = BRIDGE_DIR / "labels.json"
SPECS_PATH = BRIDGE_DIR / "run_specs.json"
AUDIT_PATH = BRIDGE_DIR / "bridge_audit.log"
TEMPLATES_PATH = BRIDGE_DIR / "workspace" / "templates" / "templates.json"
SEED_MXD = REPO_ROOT / "test_assets" / "blank_seed.mxd"

PORT = int(os.environ.get("ARCGIS_BRIDGE_PORT", "8765"))

# danger 級風險的 typed confirmation：操作者必須如實輸入這四個字。
DANGER_CONFIRM_TEXT = "確認執行"

sys.path.insert(0, str(BRIDGE_DIR))
from engines import (  # noqa: E402
    environment_snapshot, probe_qgis, qgis_root_from_config, resolve_engine)
from jobs import default_job, stage_workspace, stringify  # noqa: E402
from probes import MapStateProbe, layer_facts, probe_environment  # noqa: E402
from risk import assess_risk  # noqa: E402
from runs_view import list_runs  # noqa: E402
from store_meta import MetaStore  # noqa: E402
from templates import TemplateStore, TemplateValidationError  # noqa: E402,F401 — re-exported
from templates_api import list_templates, save_template  # noqa: E402
from tool_router import ToolRouter  # noqa: E402


class RiskNotAcknowledged(ValueError):
    """danger 級操作缺少 typed confirmation（G-A2）。"""

    def __init__(self, risk: dict):
        self.risk = risk
        super().__init__("危險級操作需輸入確認文字「%s」" % DANGER_CONFIRM_TEXT)


class Bridge:
    def __init__(self) -> None:
        os.environ["ARCGIS_RUN_STORE"] = str(RUN_STORE_PATH)
        self.workspace = stage_workspace()
        os.environ["ARCGIS_WORKSPACE_ROOT"] = str(self.workspace)
        # P1-1：QGIS 安裝根走 P0-3 的檔案式慣例（qgis_root.txt），GUI 與 MCP
        # server 因此用同一套設定；probe 只讀事實、永不拋例外。
        qgis_root_from_config(REPO_ROOT)
        from arcgis_automation import composition_root
        from arcgis_automation.engine_router import AdapterNotFoundError

        # 雙棲（P1-1）：ArcGIS 引擎不在（未安裝或授權壞掉）時，橋接仍必須起得來
        # ——否則只想用 QGIS 的客戶端連 GUI 都開不了。此時主編排器換成 QGIS 版
        # （只借用它的 run store／事件流），arcmap 的請求會在 plan 階段明確報錯。
        try:
            self.orchestrator = composition_root.build_buffer_orchestrator(
                run_store_path=Path(RUN_STORE_PATH))
            self._arcmap_profile, self._arcmap_error = self.orchestrator._profile, None
        except AdapterNotFoundError as exc:
            from arcgis_automation.qgis_orchestration import (
                build_qgis_buffer_orchestrator,
            )
            self.orchestrator = build_qgis_buffer_orchestrator(
                run_store_path=Path(RUN_STORE_PATH))
            self._arcmap_profile = None
            self._arcmap_error = str(exc)
        # 依 (引擎, tool_id) 惰性建立的編排器（共用同一 run_store 與 workspace）。
        # ArcGIS 不在時 primary 傳 None：arcmap 請求改走惰性建立、由 composition_root
        # 拋出明確的「找不到引擎」錯誤，而不是誤用 QGIS 的編排器。
        self._router = ToolRouter(
            RUN_STORE_PATH, self.orchestrator if self._arcmap_profile else None)
        self._lock = threading.Lock()       # preview（含 _pending 記憶體）序列化
        self._exec_lock = threading.Lock()  # 單一 worker 實例，執行必須序列化
        self._meta = MetaStore(LABELS_PATH, SPECS_PATH, AUDIT_PATH)
        self._templates = TemplateStore(TEMPLATES_PATH)
        self.last_error: str | None = None
        self.last_cancel: str | None = None
        self.last_cancel_run: str | None = None
        self.cancel_log: list[dict] = []
        # 引擎事實：QGIS 只做「有沒有裝、在哪」的檔案級探測（快）；版本探測
        # 要起 qgis_process 子行程，延後到第一次讀 environment 才做。
        self._qgis = probe_qgis(with_version=False)
        self._environment = probe_environment(self.orchestrator._profile)
        self._mapstate = MapStateProbe(
            SEED_MXD, getattr(self.orchestrator._profile, "python_executable", None))
        self.reconciled = self._reconcile_orphans()

    # ── 環境快照（GUI 顯示用；QGIS 版本第一次讀取時才探測）───────────
    @property
    def environment(self) -> dict:
        if "engines" not in self._environment:
            if self._qgis.get("available") and not self._qgis.get("version"):
                self._qgis = probe_qgis(self._qgis.get("root"), with_version=True)
            environment_snapshot(self._arcmap_profile or self.orchestrator._profile,
                                 self._environment, self._qgis)
        return self._environment

    @property
    def qgis_available(self) -> bool:
        return bool(self._qgis.get("available"))

    # ── 作業標籤持久化（QA S7：reload 後標籤不應退回預設名）────────
    @property
    def labels(self) -> dict:
        return self._meta.labels

    def _reconcile_orphans(self) -> list[str]:
        """啟動期孤兒回收：本行程未執行的 running run 必是上個行程殘留；否則它會
        永久停在 running（GUI 顯示永遠「取消中」的殭屍）。"""
        store = self.orchestrator._run_store
        orphans = [s["run_id"] for s in store.list_runs(limit=200) if s["status"] == "running"]
        if not orphans:
            return []
        from arcgis_automation.execution_supervisor import ExecutionSupervisor

        supervisor = ExecutionSupervisor(store)
        for run_id in orphans:
            try:
                # 孤兒不確定是取消還是崩潰，一律記 failed + reconciled（輸出不可信）
                supervisor.ensure_terminal(run_id, cancelled=False)
            except Exception:  # 回收是盡力而為，不得阻止服務啟動
                pass
        return orphans

    # ── plan：零副作用預覽 + 風險分級（G-A1 第一段）──────────────
    def plan(self, text: str | None = None, arguments: dict | None = None,
             tool: str = "buffer", engine: str | None = None,
             project_path: str | None = None) -> dict:
        """自然語言（或直接給 arguments）→ 預覽 + 風險；不建 run、不寫事件。

        digest 由 orchestrator.preview 寫進記憶體 pending，是 /api/execute 的
        準入憑證——執行時 arguments 必須逐字相同。tool 決定 registry 合約與預設任務。
        engine：None／"auto" 時依引數副檔名推斷（.qgs→qgis、.mxd→arcmap），
        推不出來才用預設 arcmap——P1-1 的雙引擎入口。project_path 只作為
        「引擎判定 + 留痕」的專案依據，會併進 arguments（GUI 用它指定 .qgs）。
        """
        if arguments is None:
            if tool == "kml_export":
                # KML 需要真實 mxd + 圖層名，無法安全地自動生成預設任務；
                # 預設任務路徑只服務 buffer，kml 一律由呼叫端帶入完整引數。
                raise ValueError("kml_export 需要明確的 project_path/layer/output_path 引數")
            stem = "buffer_output_%s_%03d" % (
                time.strftime("%H%M%S"), int(time.time() * 1000) % 1000)
            arguments = default_job(stem)
        if project_path:
            arguments = dict(arguments, project_path=project_path)
        chosen = resolve_engine(engine, arguments, self.qgis_available)
        orch = self._router.get(tool, chosen)
        with self._lock:
            preview = orch.preview(arguments)
        risk = assess_risk(arguments, str(self.workspace), self.layer_facts(), tool=tool)
        default_label = "真機 KML 匯出 · 預設任務" if tool == "kml_export" else "真機 Buffer · 預設任務"
        label = (text or default_label).strip()
        self._meta.audit("plan", digest=preview["digest"], label=label,
                         risk_level=risk["level"], rules_version=risk["rules_version"],
                         rules_sha256=risk["rules_sha256"], engine=chosen)
        return {"digest": preview["digest"], "arguments": arguments,
                "risk": risk, "label": label, "tool": tool, "engine": chosen}

    # ── 執行（背景執行緒，HTTP 立即返回）──────────────────────
    def execute_async(self, arguments: dict, preview_digest: str,
                      approved_by: str, label: str, approve_text: str | None = None,
                      tool: str = "buffer", engine: str | None = None) -> dict:
        """G-A1 兩段式的第二段：digest 閘 + 真人核准 + danger typed confirmation。

        - preview_digest 必須是本實例先前 plan/preview 過且尚未執行的指紋
          （orchestrator.submit 比對 pending；arguments 亦須逐字相同）；
        - tool／engine 必須與 plan 時一致，否則 pending 落在另一個編排器上，
          submit 找不到（雙引擎下 engine 是 pending 的另一半鍵）；
        - risk 由服務端重算（前端送來的 risk 一律丟棄——零信任）；
        - danger 且未帶 typed confirmation → RiskNotAcknowledged，不建 run。
        """
        approver = (approved_by or "").strip()
        if not approver:
            raise ValueError("approved_by 不可為空——核准必須綁定真人")
        if not preview_digest:
            raise ValueError("preview_digest 不可為空——執行前必須先 plan/preview")
        chosen = resolve_engine(engine, arguments, self.qgis_available)
        orch = self._router.get(tool, chosen)
        risk = assess_risk(arguments, str(self.workspace), self.layer_facts(), tool=tool)
        if risk["level"] == "danger" and (approve_text or "").strip() != DANGER_CONFIRM_TEXT:
            raise RiskNotAcknowledged(risk)
        submitted = self._router.submit(chosen, tool, arguments, approver, preview_digest)
        run_id = submitted["run_id"]
        self._meta.remember_label(run_id, label)
        self._meta.remember_spec(run_id, tool, arguments, label)
        self._meta.audit("execute", run_id=run_id, approved_by=approver,
                         digest=preview_digest, label=label,
                         risk_level=risk["level"], rules_version=risk["rules_version"],
                         rules_sha256=risk["rules_sha256"], engine=chosen)

        def _run() -> None:
            with self._exec_lock:
                try:
                    orch.run_plan(submitted["plan"])
                except Exception as exc:  # 背景例外不吞，記下來供診斷
                    self.last_error = "%s: %s" % (type(exc).__name__, exc)

        threading.Thread(target=_run, daemon=True).start()
        return {"run_id": run_id, "status": "accepted",
                "digest": preview_digest, "risk": risk, "engine": chosen}

    def cancel(self, run_id: str) -> dict:
        """取消可能等到 worker 檢查點（ArcMap 啟動時可達十餘秒），故丟背景。

        雙引擎：取消必須送到「跑這一筆的那個引擎」的 runtime——run 的
        runtime_id 就是引擎，查不到才退回主編排器（舊行為）。
        """
        orch = self._orchestrator_for_run(run_id)

        def _run() -> None:
            started = time.time()
            try:
                self.last_cancel = orch.cancel(run_id)
            except Exception as exc:
                self.last_cancel = "%s: %s" % (type(exc).__name__, exc)
            self.last_cancel_run = run_id
            self.cancel_log.append({
                "run_id": run_id,
                "result": self.last_cancel,
                "elapsed_ms": int((time.time() - started) * 1000),
                "at": time.strftime("%H:%M:%S"),
            })
            del self.cancel_log[:-20]

        threading.Thread(target=_run, daemon=True).start()
        return {"run_id": run_id, "result": "sent"}

    # ── 地圖感知（GeoAIChat 能力②：圖層/要素數/坐標系快照）──────
    def mapstate(self) -> dict:
        """/api/mapstate 數據源。降級/不可用仍回結構化響應，永不拋出。"""
        return self._mapstate.snapshot()

    def layer_facts(self) -> dict:
        """風險判定用的圖層事實——只用既有新鮮快取，永不觸發取樣
        （plan 不該被 ArcMap 冷啟動拖慢）。"""
        return layer_facts(self._mapstate.facts_if_cached())

    # ── 範本（GeoAIChat 能力③：成功 run → 可復用，復走同一條鏈）──
    def templates_list(self) -> dict:
        return list_templates(self._templates)

    def templates_save(self, payload: dict) -> dict:
        """業務邏輯在 templates_api（自本檔拆出：單檔 300 行上限）。"""
        return save_template(self._templates, self._meta,
                             self.orchestrator._run_store, payload, stringify)

    def _orchestrator_for_run(self, run_id: str):
        """找出跑這筆 run 的編排器（雙引擎取消／診斷用）；查不到退回主編排器。"""
        try:
            run = self.orchestrator._run_store.get_run(run_id)
        except Exception:  # 查不到就當沒有——取消端點不得因查詢失敗而 500
            run = None
        runtime_id = (run or {}).get("runtime_id")
        if runtime_id in ("qgis", "arcmap"):
            try:
                return self._router.get("buffer", runtime_id)
            except Exception:
                pass
        return self.orchestrator

    def diagnostics(self) -> dict:
        """排障快照：最近一次取消的語義、背景例外、鎖與佇列狀態。"""
        runs = self.list_runs()
        return {
            "last_error": self.last_error,
            "last_cancel": self.last_cancel,
            "last_cancel_run": self.last_cancel_run,
            "cancel_log": self.cancel_log,
            "exec_busy": self._exec_lock.locked(),
            "queued": sum(1 for r in runs if r["status"] == "accepted"),
            "running": [r["run_id"] for r in runs if r["status"] == "running"],
            "run_count": len(runs),
            "reconciled_orphans": self.reconciled,
        }

    # ── 查詢（轉成 GUI 可直接渲染的形狀；轉換在 runs_view）──────────
    def list_runs(self) -> list[dict]:
        return list_runs(self.orchestrator._run_store, self._meta.specs(),
                         self.labels)
