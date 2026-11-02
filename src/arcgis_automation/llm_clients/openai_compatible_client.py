"""OpenAI-compatible chat/completions 端點的 LLMClient 實作。

spec: arcgis-automation-v1-spec.md Child Issue #6，補上已知問題 #1（LLM 具體串接未實作）。

⚠️ 廠商選擇：不是 GPT-4V 也不是 Claude 官方 API，而是使用者提供的一個
OpenAI-compatible 第三方端點（agnes-2.0-flash，走標準 /v1/chat/completions 格式）。
LLMClient 是廠商無關的 Protocol（見 llm_client.py），這支實作只是眾多可能實作之一——
換供應商只要再寫一個實作同一個 Protocol 的類別插進來，requirement_intake.py 不用改。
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

_ANALYZE_SYSTEM_PROMPT = (
    "你是 GIS 專案需求分析助手。使用者會用文字描述、或提供一張範例地圖圖片，"
    "說明想要製作的地圖。請把需求轉成結構化 JSON，至少包含 layers_needed"
    '（字串陣列，需要哪些圖層）跟 scale（字串，比例尺，例如 "1:5000"）。'
    "2026-08-29 補充：如果需求提到用座標表格（Excel/CSV，裡面是 X/Y 或經緯度欄位）"
    "當資料來源，額外整理出 xy_tables（陣列，每筆物件盡量包含 data_path、x_field、"
    "y_field、spatial_reference 這幾個你能從需求文字裡確實找到的資訊，找不到的"
    "欄位就省略，不要自己編造內容，尤其是 spatial_reference——沒看到使用者明確"
    "講座標系統（例如 TWD97、WGS84、EPSG/WKID 數字）就不要填這個欄位，寧可留白"
    "讓下一步知道還缺這項資訊，也不要猜一個可能是錯的值）。"
    "只回傳 JSON 本身，不要任何其他文字或 markdown 標記。"
)

_TRANSLATE_SYSTEM_PROMPT = (
    "你是 GIS 地圖編輯助手。使用者會用自然語言描述想對目前地圖做的續改，"
    "你會拿到目前專案狀態（JSON）。請把續改指令轉成可直接執行的 change_spec JSON，"
    "至少包含 action（字串，如 set_symbology / set_label / add_layer / export_layout / definition_query）。"
    "只回傳 JSON 本身，不要任何其他文字或 markdown 標記。"
)

# 2026-08-22：套用 agency-agents/gis/gis-geoprocessing-specialist.md 的工作流程紀律
# （步驟依賴順序要正確、不做需求以外的多餘操作）到這份 Prompt——這是 v1 目前唯一會產出
# 多步驟操作序列的 LLM 呼叫，順序錯誤（例如先 export_layout 才 add_layer）會讓匯出的
# 版面缺圖層，是實際會發生的規劃錯誤，不是假設性風險。
_PLAN_SYSTEM_PROMPT = (
    "你是 GIS 操作規劃助手。使用者會給你一份結構化的地圖需求 spec（layers_needed、scale 等）"
    "跟目前專案狀態（現有圖層、資料框），請規劃一串依序可執行的 ArcGIS 操作步驟。"
    "每個步驟是一個 change_spec 物件。"
    "【action 欄位只能使用「目前專案狀態」JSON 裡 supported_actions 陣列所列出的值】——"
    "那份清單是本機實際偵測到的 ArcGIS 引擎（ArcMap 或 ArcGIS Pro）真正做得到的操作，"
    "兩種引擎的能力不同（例如版面元素 set_legend / set_north_arrow / set_scale_bar "
    "只有 ArcMap 有）。不在 supported_actions 裡的 action 會被直接拒絕，"
    "遇到需求需要清單外的能力時，改用清單內的 action 達成近似目標，或乾脆不規劃該步驟。"
    "以下是所有 action 的欄位規格（實際可用哪些以 supported_actions 為準）"
    "【欄位一律放在物件最外層，不要包在 params 底下】："
    "add_layer 需要 layer（字串）跟 data_path（字串，接受 .lyr/.lyrx/.shp/.kml/.kmz，"
    "副檔名要對應實際檔案格式）；"
    "add_xy_table 需要 layer、data_path（座標表格路徑，.xlsx/.xls/.csv，Excel 多分頁"
    '要用 "檔案路徑\\分頁名稱$" 這種格式，例如 "C:\\\\data\\\\座標.xlsx\\\\Sheet1$"）、'
    "x_field（字串，X 或經度欄位名稱）、y_field（字串，Y 或緯度欄位名稱）、"
    "spatial_reference（整數，WKID，例如 4326=WGS84、3826=TWD97 TM2）——"
    "【spatial_reference 絕對不能自己猜】，只有 requirement spec 裡的 xy_tables 明確"
    "提供這個欄位時才能規劃 add_xy_table 步驟，沒有就完全不要規劃這個 action，"
    "猜錯座標系統會讓每個點位偏移到錯的地方，而且不會報錯，比不做這步更危險；"
    "set_symbology 需要 layer 跟 params（物件，內含 symbology_layer_file 欄位）；"
    "set_label 需要 layer 跟 params（物件）；"
    "export_layout 只需要 output_path（字串，直接放在物件最外層，不要包在 params 裡）；"
    "calibrate_raster 用於為有 world file（.jgw/.tfw）但缺少投影定義的底圖影像"
    "（JPEG/TIFF 等）補上座標系統，僅做 DefineProjection，不做任何幾何校正。"
    "需要 layer（字串，該底圖圖層的名稱，必須已經在專案狀態的圖層清單中存在）"
    "跟 spatial_reference（整數，WKID，例如 4326=WGS84、3826=TWD97 TM2）。"
    "只有當需求提到某張底圖照片/掃描圖需要定位校準、且已知其座標系統時才規劃此 action；"
    "spatial_reference 同樣絕對不能自己猜，必須來自使用者明確提供的資訊。"
    "⚠️ 重要前提：底圖影像必須已經存在對應的 world file（.jgw / .tfw）記錄像素與"
    "地面座標的對應關係。若底圖是完全沒有 world file 的純掃描照片，此 action 執行後"
    "圖層位置仍然錯誤且不報錯；此情況需先進行 georeferencing（設定 GCP）才能使用。"
    "definition_query 用於篩選圖層顯示的內容（不刪除資料，只改變可見範圍），"
    "需要 layer（字串，該圖層名稱，必須已經在專案狀態的圖層清單中存在）"
    "跟 where_clause（字串，SQL WHERE 條件，例如 \"area > 1000\"、\"type = '住宅'\"）。"
    "常見使用情境：只顯示某一類用地、只顯示面積大於某值的區劃、只顯示特定類別的地物。"
    "buffer 需要 input_layer（字串，圖層名稱）、output_path（字串，輸出的 .shp 路徑）、"
    "distance（字串，含單位，例如 \"500 Meters\"）；"
    "clip 需要 input_features（被裁切的圖層名稱）、clip_features（作為裁切範圍的圖層名稱）、output_path；"
    "intersection 需要 input_features、join_features（兩個圖層名稱）、output_path，"
    "輸出的圖層會帶有兩者的屬性，重疊面積可從輸出圖層的面積欄位取得——"
    "「計算兩圖層重疊區域」這類需求就用 intersection，不需要別的 action；"
    "polygon_to_point 用於把面圖層轉成代表點圖層，需要 input_layer（面圖層名稱）、"
    "output_path（輸出的 .shp 路徑），可選 point_location（\"CENTROID\" 幾何質心，"
    "預設值，點可能落在面外；或 \"INSIDE\" 保證點落在面內）；"
    "kml_export 用於把圖層匯出成 Google Earth 可讀的 KML/KMZ，需要 layer（圖層名稱）"
    "跟 output_path（副檔名必須是 .kml 或 .kmz）。"
    "set_legend / set_north_arrow / set_scale_bar 用於調整版面元素，"
    "【⚠️ 這三個只能修改 .mxd 版面中「已經存在」的元素，不能新增】——"
    "ArcMap 的 arcpy 沒有新增版面元素的能力（2026-09-03 在真實 ArcMap 10.3 上驗證："
    "arcpy.mapping.AddElement 不存在），元素必須事先在 ArcMap 裡放進版面。"
    "需要 params（物件），可用的鍵是 x、y（位置，單位為版面的頁面單位）、"
    "width、height（尺寸），set_legend 另外可用 title（圖例標題）；"
    "可選 element_name（字串，要調整的元素名稱）——指北針與比例尺在 ArcMap 裡"
    "同屬 MAPSURROUND_ELEMENT，版面若有多個就要靠名稱指定，沒給的話會用關鍵字猜。"
    "若版面裡沒有對應元素，該步驟會回報 unsupported 而不是自動建立。"
    "create_feature_class 用於從零建立一個新的 shapefile 圖層，需要 output_path（.shp 路徑）、"
    "geometry_type（POINT/POLYLINE/POLYGON/LINE，預設 POLYGON）；"
    "spatial_reference（WKID 整數，可選）；"
    "fields（欄位陣列，每筆含 name 與 type，type 為 TEXT/DOUBLE/LONG/SHORT，可選）；"
    "建立後會自動加入地圖；"
    "start_editing 用於開啟現有圖層的編輯模式，需要 layer（已在地圖中的圖層名稱）；"
    "add_feature 用於向圖層加入新要素（需先 start_editing，但本系統會自動管理編輯會話）；"
    "需要 layer（圖層名稱）、points（座標陣列：Point=[x,y]、Polygon=[[x,y],...]）、"
    "geometry_type（POINT/POLYGON，預設 POLYGON）、可選 attributes（屬性字典）；"
    "add_field 用於在既有圖層上新增欄位，需要 layer（圖層名稱）跟 fields（陣列，每筆含 name/type，type 為 TEXT/DOUBLE/LONG/SHORT）；"
    "calculate_field 用於計算欄位值，需要 layer（圖層名稱）、field（欄位名）、expression（arcpy 表達式字串，如 !SHAPE.area!）、可選 expression_type（預設 PYTHON_9.3）；"
    "export_to_excel 用於把圖層匯出成 Excel，需要 layer（圖層名稱）、output_path（必須是 .xls 路徑——ArcMap 10.4.1 的 TableToExcel 不支援 .xlsx，會回 ERROR 000814）、可選 where_clause（SQL WHERE 條件）；"
    "add_legend 目前兩個引擎都不支援（arcpy.mapping 無 AddLegend API），"
    '規劃此 action 時會回報 unsupported_options：["arcpy_mapping_no_add_legend"]，'
    "使用者需手動在 ArcMap/ArcGIS Pro 裡插入圖例。"
    "步驟順序規則（依賴關係，違反會讓整條流程失敗）："
    "對某個圖層做 set_symbology 或 set_label 之前，那個圖層名稱必須已經存在於目前專案狀態的"
    "圖層清單裡，或是規劃序列中更早的一個 add_layer/add_xy_table 步驟已經加進去；"
    "calibrate_raster 必須排在所有依賴該底圖的 set_symbology/set_label 之前（底圖要先有座標"
    "系統，後續符號化才能正確對齊）；"
    "buffer / clip / intersection / polygon_to_point / kml_export 引用的每一個輸入圖層"
    "（input_layer / input_features / clip_features / join_features / layer）都必須已經存在於"
    "目前專案狀態的圖層清單裡，或由序列中更早的 add_layer / add_xy_table 步驟加入；"
    "export_layout 一定是整串步驟的最後一步，確保匯出時所有圖層都已經就緒；"
    "只規劃需求真正需要的步驟，不要為了看起來完整而多加不影響達成需求的操作。"
    "範例（僅供格式參考，不代表真實內容）：\n"
    '{"operations": ['
    '{"action": "calibrate_raster", "layer": "aerial_photo.jpg", "spatial_reference": 3826}, '
    '{"action": "add_layer", "layer": "roads", "data_path": "C:\\\\data\\\\roads.lyr"}, '
    '{"action": "add_xy_table", "layer": "sites", "data_path": "C:\\\\data\\\\coords.xlsx\\\\Sheet1$", '
    '"x_field": "X", "y_field": "Y", "spatial_reference": 3826}, '
    '{"action": "set_label", "layer": "roads", "params": {}}, '
    '{"action": "export_layout", "output_path": "C:\\\\output\\\\map.pdf"}'
    "]}\n"
    "規劃 add_layer 時的資產查閱規則："
    "請先看目前專案狀態裡的 disk_available_layers 欄位（裡面是這台機器上實際存在的 .lyr/.lyrx 路徑）；"
    "若需求要求加入某個圖層，優先從 disk_available_layers 挑選相符的檔案路徑（比對副檔名與檔名關鍵字），"
    "不要忽略這個欄位直接編造路徑。"
    "若 disk_available_layers 為空或找不到符合需求的檔案，才回傳空 operations 陣列「[]」表示無法執行，"
    "不要自行編造不存在的路徑。"
    "只回傳一個 JSON 物件，格式為 {operations 陣列放在最外層}，不要任何其他文字或 markdown 標記。"
)


class LLMRequestError(LLMPlanningError):
    """呼叫 LLM API 失敗（網路錯誤、非 2xx 回應、回應格式不是 chat/completions 形狀）。"""


class LLMResponseParseError(LLMPlanningError):
    """LLM 回應內容不是預期的合法 JSON 物件，帶上原始內容方便除錯。"""


class OpenAICompatibleClient:
    """走標準 OpenAI /v1/chat/completions 協定的通用 LLM 客戶端。

    只依賴標準函式庫（urllib），不新增第三方 HTTP 依賴——這個專案目前零第三方套件，
    一個 HTTP client 不值得為它破例。
    """

    def __init__(self, base_url: str, api_key: str, model: str, timeout: float = 60.0,
                 policy: CloudContextPolicy | None = None) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._model = model
        self._timeout = timeout
        # §39：送雲端前把絕對路徑換成可逆 token。端點是迴環位址時自動改用
        # LOCAL_ONLY（資料沒離開這台機器，遮了只會讓模型變笨）。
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

        return self.chat_json(_ANALYZE_SYSTEM_PROMPT, content)

    def translate_revision(self, instruction: str, current_state: dict[str, Any]) -> dict[str, Any]:
        user_payload = {"目前專案狀態": current_state, "續改指令": instruction}
        return self.chat_json(_TRANSLATE_SYSTEM_PROMPT, user_payload)

    def plan_operations(
        self, requirement_spec: dict[str, Any], current_state: dict[str, Any]
    ) -> list[dict[str, Any]]:
        # 傳結構、不傳先 json.dumps 好的字串：脫敏必須早於序列化（見 chat_json）。
        user_payload = {"需求 spec": requirement_spec, "目前專案狀態": current_state}
        result = self.chat_json(_PLAN_SYSTEM_PROMPT, user_payload)
        operations = result.get("operations")
        if not isinstance(operations, list) or not all(isinstance(op, dict) for op in operations):
            raise LLMResponseParseError(
                f"LLM 回應的 operations 不是 change_spec 物件陣列：{result!r}"
            )
        return operations

    def chat_json(
        self, system_prompt: str, user_content: str | list[dict[str, Any]] | dict[str, Any]
    ) -> dict[str, Any]:
        # §39：redactor 每次請求一份。絕對路徑換成 `@pN:檔名`，回應再換回來
        # ——LLM 看得到檔名（挑檔案需要），看不到磁碟與使用者名。
        redactor = PathRedactor(self._policy)
        content = redactor.redact(user_content)
        if isinstance(content, dict):
            # 先脫敏再序列化；反過來會把 `\\` 轉義收進 token，還原後打不開。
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
            raise LLMRequestError(f"LLM API 回應非 2xx（{exc.code}）：{detail}") from exc
        except error.URLError as exc:
            raise LLMRequestError(f"LLM API 連線失敗：{exc.reason}") from exc

        try:
            return str(response_body["choices"][0]["message"]["content"])
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMRequestError(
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
    # 模型偶爾還是會用 ```json ... ``` 包住，或在 JSON 前後補充說明，
    # 即使 prompt 明講不要。先剝掉 code fence，再用 JSONDecoder 的 raw_decode
    # 從第一個物件開始解析；不做欄位猜測或字串修補，避免把錯誤回覆誤當成合法資料。
    if text.startswith("```"):
        lines = text.splitlines()
        lines = lines[1:] if lines else lines
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        text = "\n".join(lines).strip()

    try:
        parsed = json.loads(text)
    except json.JSONDecodeError as exc:
        decoder = json.JSONDecoder()
        start = text.find("{")
        parsed = None
        while start >= 0:
            try:
                parsed, _ = decoder.raw_decode(text[start:])
                break
            except json.JSONDecodeError:
                start = text.find("{", start + 1)
        if parsed is None:
            raise LLMResponseParseError(f"LLM 回應不是合法 JSON：{raw_content!r}") from exc

    if not isinstance(parsed, dict):
        raise LLMResponseParseError(f"LLM 回應 JSON 不是物件（dict）：{raw_content!r}")
    return parsed
