"""Adapter 必須實作的介面。spec: arcgis-automation-v1-spec.md Child Issue #3。

mcp_tools 只依賴這個介面 dispatch，不直接匯入 arcpy_pro_adapter 或 arcpy_legacy_adapter，
兩個 Adapter 也不必先存在才能寫、測 mcp_tools（解掉先前規劃裡的循環依賴）。
"""
from __future__ import annotations

from typing import Any, Protocol


class GISAdapter(Protocol):
    def read_state(self, project_path: str) -> dict[str, Any]:
        """回傳目前專案狀態：圖層清單、版面設定等。"""

    def propose_change(
        self, project_path: str, change_spec: dict[str, Any], preview_path: str
    ) -> dict[str, Any]:
        """依 change_spec 產出預覽，寫到呼叫端指定的 preview_path，不修改 project_path 本身。

        preview_path 由呼叫端（mcp_tools）決定並傳入，Adapter 只負責寫，
        這樣「檔名依 job_id 隔離」這條規則只需要在 mcp_tools 一處維護。
        回傳至少含 {"diff_summary": str}。

        若 Adapter 有「整包失敗、部分選項不支援」的概念（例如
        ArcMapLegacyAdapter 的 set_symbology），額外回傳 success（bool）跟
        unsupported_options（list[str]）——mcp_tools.propose_change 會檢查這兩個
        欄位，任一個顯示失敗就不會發 change_token、不會宣稱 preview_path 有效。
        沒有這個概念的 Adapter（失敗一律直接 raise）明確回傳 success=True、
        unsupported_options=[]，不要省略這兩個欄位讓呼叫端只能依賴預設值猜測
        （2026-08-22 code review 抓到：省略這兩個欄位是隱含契約，不是型別保證）。
        """

    def confirm_commit(self, project_path: str, change_spec: dict[str, Any]) -> dict[str, Any]:
        """實際套用變更並寫入 project_path。回傳至少含 {"success": bool}。"""
