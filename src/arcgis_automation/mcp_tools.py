"""action-guard 化的 MCP 工具：read_state / propose_change / confirm_commit。

spec: arcgis-automation-v1-spec.md Child Issue #3。
只依賴 adapters.protocol.GISAdapter，不知道底層是 arcpy.mp 還是 arcpy.mapping
（見 ARCH.md 第 6 節分層原則）。
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from arcgis_automation.adapters.protocol import GISAdapter
from arcgis_automation.jobs_store import JobsStore

# spec 明訂 15 分鐘：太短會讓使用者看預覽的時間不夠就過期，太長會讓「已經不是這個意思了」
# 的舊變更還能被誤 commit——15 分鐘是覆蓋一般人工審查節奏的折衷值。
PENDING_CHANGE_TTL = timedelta(minutes=15)


class JobNotFoundError(Exception):
    """指定的 job_id 不存在。"""


class NoPendingChangeError(Exception):
    """confirm_commit 前沒有對應的待確認變更（沒呼叫過 propose_change，或已被清除）。"""


class ChangeTokenMismatchError(Exception):
    """帶入的 change_token 跟目前待確認的變更不符，可能已被新的 propose_change 取代。"""


class ChangeExpiredError(Exception):
    """待確認變更已超過 TTL，需重新呼叫 propose_change。"""


class MCPTools:
    def __init__(
        self,
        store: JobsStore,
        adapters: dict[str, GISAdapter],
        preview_dir: Path,
    ) -> None:
        self._store = store
        self._adapters = adapters
        self._preview_dir = preview_dir
        self._preview_dir.mkdir(parents=True, exist_ok=True)

    def _get_job_or_raise(self, job_id: str) -> dict[str, Any]:
        job = self._store.get_job(job_id)
        if job is None:
            raise JobNotFoundError(f"job_id 不存在：{job_id}")
        return job

    def _adapter_for(self, job: dict[str, Any]) -> GISAdapter:
        return self._adapters[job["adapter_used"]]

    def read_state(self, job_id: str) -> dict[str, Any]:
        job = self._get_job_or_raise(job_id)
        return self._adapter_for(job).read_state(job["project_path"])

    def propose_change(self, job_id: str, change_spec: dict[str, Any]) -> dict[str, Any]:
        job = self._get_job_or_raise(job_id)
        adapter = self._adapter_for(job)

        # add_xy_table 的 Excel 路徑（含 \SheetN$ 分頁語法）可能需要在送出前
        # 先轉成 CSV——橋接器（ArcMapLegacyBridgeAdapter）會覆寫此方法來處理；
        # 純 Legacy Adapter 或 Pro Adapter 的預設實作是 no-op，直接回傳原始 spec。
        # 這裡在 adapter.propose_change 與 store.set_pending_change 兩處都用
        # 預處理後的 spec，避免 BridgesStore 的 JSON round-trip 把 mutation 吞掉。
        change_spec = getattr(adapter, "preprocess_change_spec", lambda cs: cs)(change_spec)

        # 固定依 job_id 命名、每次覆蓋——多個 job 交錯操作時彼此的預覽互不影響，
        # 也不會在磁碟上累積歷史截圖檔案。
        preview_path = self._preview_dir / f"preview_{job_id}.png"
        result = adapter.propose_change(job["project_path"], change_spec, str(preview_path))

        # 2026-08-22 code review 抓到：這裡原本只看 unsupported_options，沒看
        # success——兩者目前剛好同步（unsupported_options 非空則 success 必為
        # False），但這是隱含不變式而非型別保證的契約，任一 Adapter 未來只改
        # 其中一個欄位就會悄悄失效。兩個欄位都查，任一個代表失敗就視為失敗。
        unsupported_options = result.get("unsupported_options") or []
        if unsupported_options or not result.get("success", True):
            # 2026-08-22 抓到的真 bug：Adapter 回報 unsupported_options 時完全沒套用
            # 變更、也沒匯出預覽（見各 Adapter 的提早回傳邏輯），但這裡原本還是照樣發
            # change_token、照樣宣稱 preview_path 有效——preview_path 那個檔案其實
            # 可能是前一次成功 propose 留下的舊圖，會誤導使用者。不能發 token 讓
            # confirm_commit 之後去確認一個從未真的被提出的變更。
            return {
                "preview_path": None,
                "diff_summary": result.get("diff_summary", ""),
                "change_token": None,
                "unsupported_options": unsupported_options,
            }

        change_token = self._store.set_pending_change(job_id, change_spec)
        # add_xy_table 的 Excel 路徑經 preprocess 後會變成 temp CSV 路徑，
        # 輸出 shapefile 的位置跟着 CSV 所在目錄走（不再是原始 Excel 同目錄）。
        # 讓呼叫端（驗證腳本等）能從回傳值拿到真實 data_path，進而算出輸出路徑。
        preprocessed_data_path = change_spec.get("data_path")
        return {
            "preview_path": str(preview_path),
            "diff_summary": result["diff_summary"],
            "change_token": change_token,
            "unsupported_options": [],
            "preprocessed_data_path": preprocessed_data_path,
        }

    def confirm_commit(self, job_id: str, change_token: str) -> dict[str, Any]:
        job = self._get_job_or_raise(job_id)

        pending = self._store.get_pending_change(job_id)
        if pending is None:
            raise NoPendingChangeError(f"job {job_id} 沒有待確認的變更，請先呼叫 propose_change。")
        if pending["change_token"] != change_token:
            raise ChangeTokenMismatchError(
                f"change_token 不符，可能已被新的 propose_change 取代（job {job_id}）。"
            )

        proposed_at = datetime.fromisoformat(pending["proposed_at"])
        if datetime.now(timezone.utc) - proposed_at > PENDING_CHANGE_TTL:
            raise ChangeExpiredError(
                f"變更已過期（超過 {PENDING_CHANGE_TTL}），請重新 propose_change。"
            )

        adapter = self._adapter_for(job)
        result = adapter.confirm_commit(job["project_path"], pending["change_spec"])

        if not result.get("success", True):
            # 2026-08-22 抓到的真 bug：Adapter 回報失敗（例如 unsupported_options
            # 導致整包沒寫入）時，這裡原本還是照樣 record_revision——等於在稽核紀錄裡
            # 留下一筆「已提交」的修訂，但專案檔其實完全沒被改過。失敗就不能假裝有
            # 提交；pending change 對應的內容已確定不會成功，清掉逼使用者重新
            # propose_change，而不是留著一個注定會再次失敗的 token。
            self._store.clear_pending_change(job_id)
            return {"success": False, "unsupported_options": result.get("unsupported_options", [])}

        revision_id = self._store.record_revision(
            job_id, change_summary=str(pending["change_spec"])
        )
        self._store.clear_pending_change(job_id)

        return {"success": True, "revision_id": revision_id}
