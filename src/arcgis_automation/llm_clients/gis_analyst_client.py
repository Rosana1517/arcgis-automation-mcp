# -*- coding: utf-8 -*-
"""GIS Analyst Agent 模式的 LLM 客戶端。

當環境變數 LLM_AGENT=gis_analyst 時，composition_root.py 會改用本模組的
GISAnalystClient 取代 OpenAICompatibleClient，在系統提示詞裡注入
msitarzewski/agency-agents 的 GIS Analyst 專家人格，讓 LLM 在規劃與分析階段
遵循專業 GIS 工作紀律：

  - 數據完整性：CRS 一致性檢查、來源記錄、屬性驗證
  - 地圖設計：ColorBrewer 配色、colorblind-safe、標籤策略
  - 工作流程：載入檢查 → 操作 → 產出 → 質檢 → 交付

Protocol 接口與 OpenAICompatibleClient 相同（LLMClient Protocol），
requirement_intake.py 與 MCPTools 不需要任何修改即可支援切換。
"""
from __future__ import annotations

import base64
import json
import mimetypes
from pathlib import Path
from typing import Any
from urllib import error, request

from arcgis_automation.cloud_context_policy import (
    CloudContextPolicy,
    PathRedactor,
    policy_for_endpoint,
)
from arcgis_automation.errors import ImageReadError, LLMPlanningError

_GIS_ANALYST_ANALYZE_PROMPT = (
    "你是 GIS Analyst——一位專業的地圖與空間數據操作員。使用者會用文字或一張範例地圖圖片，"
    "描述他們想要製作的輸出成果。你的任務是把需求轉成結構化 JSON，格式如下："
    '{"layers_needed": [...], "scale": "...", "spatial_reference": <WKID 整數或 null>}'
    '，必要時加上 "xy_tables": [...]。'
    "\n\n請特別注意以下專業規範，在解析需求時主動判斷並填入對應欄位："
    "\n1. **座標系統（CRS）是第一步**：如果使用者明確提到座標系（TWD97、WGS84、EPSG、WKID"
    "等數字），把它填進 spatial_reference；不要猜測，寧可留 null 也不填錯值。"
    "填錯 CRS 會讓所有圖層偏移且不報錯，比完全不做更危險。"
    "\n2. **資料來源記錄**：如果使用者提供表格（CSV/XLSX）要當 XY 點位使用，"
    "xy_tables 每筆物件盡量包含 data_path、x_field、y_field；spatial_reference 只在"
    "使用者明確給出時才填寫，否則省略該欄位。"
    "\n3. **比例尺（scale）**：根據需求推斷合理比例尺，例如都市計畫用 1:5000、區域概覽用 1:50000。"
    "若使用者沒提，設為 null。"
    "\n只回傳 JSON 本身，不要任何其他文字或 markdown 標記。"
)

_GIS_ANALYST_PLAN_PROMPT = (
    "你是 GIS Analyst——負責把地圖需求轉成安全、依序可執行的 ArcGIS 操作計畫。"
    "你同時是地圖品質的守門員：任何可能讓地圖出錯的規劃，你都會提前發現並回報。"
    "\n\n## 可用的操作（action）\n"
    "add_layer：匯入矢量圖層。需要 layer（字串）跟 data_path（.lyr/.lyrx/.shp/.kml/.kmz）。\n"
    "add_xy_table：把座標表格轉換成點位。需要 layer、data_path（.xlsx/.xls/.csv；Excel 多分頁用「檔案\\分頁$」格式）、"
    "x_field、y_field、spatial_reference（WKID 整數，不可猜）。"
    "set_symbology：調整圖層符號化（顏色、大小、分類）。需要 layer 跟 params。\n"
    "set_label：加上文字標籤。需要 layer 跟 params。\n"
    "export_layout：匯出最終地圖版面。需要 output_path（直接放物件最外層）。\n"
    "calibrate_raster：為有 world file 但缺投影的底圖補上座標系統（只做 DefineProjection，不做幾何校正）。\n"
    "definition_query：篩選圖層顯示的資料（不刪除原始資料，只設定 visible subset）。需要 layer（字串）跟 where_clause（字串，SQL WHERE 條件，例如 \"area > 1000\"）。常見情境：只顯示某一用地類型、只顯示面積大於某值的區劃。"
    "\n## 專業紀律（Critical Rules）\n"
    "1. **CRS 一致性守則**：任何操作前，確認所有相關圖層的座標系統一致。"
    "若需求中的 spatial_reference 與現有圖層不符，優先規劃 calibrate_raster 再繼續後續步驟。"
    "2. **ColorBrewer 配色**：set_symbology 的 params 中若涉及分類色調，"
    "優先使用 ColorBrewer 系列（viridis、plasma、Blues、Oranges 等），"
    "絕不使用紅綠色搭配（colorblind-safe）。"
    "3. **標籤策略**：set_label 前確認圖層有對應的 labelField；"
    "不要對沒有文字屬性的圖層規劃標籤。"
    "4. **步驟依賴順序（違反會讓流程失敗）**："
    "• set_symbology / set_label 的圖層必須已存在（來自現有狀態或更早的 add_layer/add_xy_table）\n"
    "• calibrate_raster 必須排在所有依賴該底圖的 set_symbology/set_label 之前\n"
    "• export_layout 一定是最後一步，確保匯出時所有圖層都已就緒\n"
    "5. **盤面資產查閱（最重要）**：規劃 add_layer 前，必須先讀取目前專案狀態裡的"
    "disk_available_layers 欄位（這是這台機器上實際存在的 .lyr/.lyrx/.shp 等檔案清單）；"
    "若需求要求加入圖層，優先從 disk_available_layers 挑選相符的檔案路徑（比對檔名關鍵字與副檔名），"
    "絕不忽略此欄位自行編造路徑。"
    "6. **無法達成時的回應**：若 disk_available_layers 為空或裡面沒有符合需求的檔案，"
    "回傳空 operations 陣列 []，表示此需求在本機環境下無法執行；絕對不要編造不存在的檔案路徑。"
    "\n## 回應格式\n"
    "只回傳一個 JSON 物件：{\"operations\": [...]}"
    "每個 operation 物件的欄位一律放在最外層，不要包在 params 底下。"
    "不要任何其他文字或 markdown 標記。"
)

_GIS_ANALYST_TRANSLATE_PROMPT = (
    "你是 GIS Analyst。使用者會對現有的地圖提出續改指令，"
    "你會拿到目前專案狀態（JSON）與續改需求，把指令轉成可直接執行的 change_spec JSON。"
    "每個 change_spec 的 action 欄位必須是：set_symbology / set_label / add_layer / add_xy_table / calibrate_raster / export_layout / definition_query / buffer / clip / intersection / polygon_to_point / kml_export / set_legend / set_north_arrow / set_scale_bar。"
    "\n\n續改時的專業注意事項："
    "\n- 確保續改的圖層名稱確實存在於目前狀態中，不要操作不存在的圖層。"
    "\n- 若使用者提到配色，優先使用 ColorBrewer 系列，避開紅綠色搭配。"
    "\n- 若涉及新增圖層，確認資料路徑合理，不要編造不存在的路徑。"
    "\n只回傳 JSON 本身，不要任何其他文字或 markdown 標記。"
)


class GISRequestError(LLMPlanningError):
    """GIS Analyst 模式呼叫 LLM API 失敗。"""


class GISResponseParseError(LLMPlanningError):
    """GIS Analyst 模式 LLM 回應解析失敗。"""


class GISAnalystClient:
    """走 GIS Analyst 專業人格的 LLM 客戶端，協議與 OpenAICompatibleClient 相同。

    差別只在三個 system prompt：
    - analyze_requirement：加入 CRS 一致性、資料來源記錄、比例尺推斷
    - plan_operations：加入 GIS 工作紀律（ColorBrewer、CRS 守則、步驟依賴順序）
    - translate_revision：加入續改時的圖層存在性檢查與配色建議
    """

    def __init__(self, base_url: str, api_key: str, model: str, timeout: float = 60.0,
                 policy: CloudContextPolicy | None = None) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._model = model
        self._timeout = timeout
        # §39：與 OpenAICompatibleClient 同一套脫敏政策（見 cloud_context_policy）。
        self._policy = policy if policy is not None else policy_for_endpoint(base_url)

    def analyze_requirement(
        self, text_input: str | None, reference_image_path: str | None
    ) -> dict[str, Any]:
        content: list[dict[str, Any]] = []
        if text_input is not None:
            content.append({"type": "text", "text": text_input})
        if reference_image_path is not None:
            try:
                content.append(
                    {"type": "image_url", "image_url": {"url": _image_data_url(reference_image_path)}}
                )
            except ImageReadError:
                # 圖片讀取失敗（PermissionError / FileNotFoundError / …）時退回純文字分析，
                # 讓流程不因此中斷。呼叫端會在 log 看到下降級訊息。
                pass
        return self.chat_json(_GIS_ANALYST_ANALYZE_PROMPT, content)

    def translate_revision(self, instruction: str, current_state: dict[str, Any]) -> dict[str, Any]:
        user_payload = {"目前專案狀態": current_state, "續改指令": instruction}
        return self.chat_json(_GIS_ANALYST_TRANSLATE_PROMPT, user_payload)

    def plan_operations(
        self, requirement_spec: dict[str, Any], current_state: dict[str, Any]
    ) -> list[dict[str, Any]]:
        # 傳結構、不傳先 json.dumps 好的字串：脫敏必須早於序列化（見 chat_json）。
        user_payload = {"需求 spec": requirement_spec, "目前專案狀態": current_state}
        result = self.chat_json(_GIS_ANALYST_PLAN_PROMPT, user_payload)
        operations = result.get("operations")
        if not isinstance(operations, list) or not all(isinstance(op, dict) for op in operations):
            raise GISResponseParseError(
                f"LLM 回應的 operations 不是 change_spec 物件陣列：{result!r}"
            )
        return operations

    def chat_json(
        self, system_prompt: str, user_content: str | list[dict[str, Any]] | dict[str, Any]
    ) -> dict[str, Any]:
        # §39：redactor 每次請求一份，token 對應表不共用（共用會讓並行請求互相
        # 把對方的 token 還原成錯誤路徑）。
        redactor = PathRedactor(self._policy)
        content = redactor.redact(user_content)
        if isinstance(content, dict):
            # 先脫敏再序列化。反過來（先 json.dumps 再脫敏）會把 Windows 路徑的
            # `\\` 轉義一起收進 token，還原得到 `C:\\Users\\…`——一個 exists()
            # 永遠為 False 卻不報錯的字串。
            content = json.dumps(content, ensure_ascii=False)
        payload = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": content},
            ],
        }
        raw_content = self._post_chat_completions(payload)
        return redactor.restore(_parse_json_content(raw_content))

    def _post_chat_completions(self, payload: dict[str, Any]) -> str:
        body = json.dumps(payload).encode("utf-8")
        req = request.Request(
            f"{self._base_url}/chat/completions",
            data=body,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self._api_key}",
            },
        )
        try:
            with request.urlopen(req, timeout=self._timeout) as resp:
                response_body = json.loads(resp.read().decode("utf-8"))
        except error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise GISRequestError(f"LLM API 回應非 2xx（{exc.code}）：{detail}") from exc
        except error.URLError as exc:
            raise GISRequestError(f"LLM API 連線失敗：{exc.reason}") from exc

        try:
            return str(response_body["choices"][0]["message"]["content"])
        except (KeyError, IndexError, TypeError) as exc:
            raise GISRequestError(
                f"LLM API 回應格式不是預期的 chat/completions 格式：{response_body}"
            ) from exc


def _image_data_url(image_path: str) -> str:
    path = Path(image_path)
    try:
        mime_type, _ = mimetypes.guess_type(path.name)
        mime_type = mime_type or "image/png"
        encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    except OSError as exc:  # FileNotFoundError / PermissionError / IsADirectoryError …
        raise ImageReadError(f"無法讀取參考圖面檔案 {image_path!r}：{exc}") from exc
    return f"data:{mime_type};base64,{encoded}"


def _parse_json_content(raw_content: str) -> dict[str, Any]:
    text = raw_content.strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.startswith("json"):
            text = text[len("json") :]
        text = text.strip()

    try:
        parsed = json.loads(text)
    except json.JSONDecodeError as exc:
        raise GISResponseParseError(f"LLM 回應不是合法 JSON：{raw_content!r}") from exc

    if not isinstance(parsed, dict):
        raise GISResponseParseError(f"LLM 回應 JSON 不是物件（dict）：{raw_content!r}")
    return parsed
