# -*- coding: utf-8 -*-
"""兩個 Adapter 共用的路徑前置處理邏輯。

從 arcpy_legacy_adapter.py / arcpy_pro_adapter.py 拆出來維持各自 300 行上限
（ARCH.md 第 11 節檔案上限規則）。

⚠️ 這支檔案必須是 Python 2/3 相容語法（不用 f-string、不用型別註解、不用
pathlib）——它會被 arcpy_legacy_adapter.py 匯入，而後者最終要跑在 ArcMap
內建的 Python 2.7 環境下，見該檔案的模組說明。
"""
import locale
import os
import shutil

from arcgis_automation.workspace_paths import ensure_path_within_workspace

# 種子檔案的預設位置：跟本檔案放在同一個目錄下的 assets/ 子目錄。
# ⚠️ 這裡刻意用 os.path.dirname(__file__) 而不是寫死路徑或用 sys.frozen 特判——
# PyInstaller 打包時 build_exe.ps1 用 --add-data 把同目錄的檔案攤平到
# arcgis_automation/adapters/ 底下，跟開發機 src/arcgis_automation/adapters/
# 是同一種相對關係，兩種情境下 __file__ 所在目錄都會是這份種子檔案的正確
# 基準點，不需要另外處理。
SEED_MXD_ENV_VAR = "ARCGIS_BLANK_MXD_SEED"
_SEED_MXD_RELATIVE_PATH = os.path.join("assets", "blank_seed.mxd")


def _to_text(value):
    """在 Python 2 上把可能是 cp950 位元組字串的路徑轉成 unicode。

    ⚠️ 這支模組會跑在 ArcMap 內建的 Python 2.7 環境下。__file__ 在 Python 2
    對含中文的路徑（這個專案本身放在「ArcGIS自動化操控」這種含中文的資料夾下）
    給的是位元組字串，不是 unicode。這份路徑之後會被 legacy_bridge_worker.py
    用 json.dumps() 序列化跨行程傳遞——json 模組會假設收到的 str 是 UTF-8，
    但實際的位元組是 cp950，直接餵給 json.dumps() 會在那一步炸開
    UnicodeDecodeError（跟 realmachine_check_mxd_open.py 踩到的是同一個坑）。
    Python 3 沒有這個區分，原樣回傳即可。
    """
    if isinstance(value, bytes):
        return value.decode(locale.getpreferredencoding() or "cp950", "replace")
    return value


def build_missing_seed_message(seed_path):
    """組出「找不到種子檔案」的完整指引文字。

    抽成獨立函式而不是寫死在 MissingSeedProjectError.__init__ 裡，是因為這段
    訊息要在兩個地方组出完全一樣的內容：Legacy adapter 直接呼叫時（本機
    Python 3 或本模組被 Python 2.7 worker 匯入時），以及透過
    arcpy_legacy_bridge_adapter.py 跨行程呼叫、worker 端只回傳 seed_path、
    由 Python 3 這端重新組訊息時（見該檔案的說明：Python 2.7 + 繁體中文
    Windows 上，把這整段中文訊息直接塞進例外物件再跨行程序列化不可靠，
    只傳最基本的路徑字串比較安全，訊息文字用同一份邏輯在雙邊各自組出來）。
    """
    seed_path = _to_text(seed_path)
    return (
        u"找不到「自動建立空白專案」需要的種子檔案：%s\n"
        u"ArcMap 的 arcpy 沒有從零生成空白 .mxd 的能力，這個檔案要由你"
        u"自己準備：\n"
        u"  1. 打開 ArcMap（你的授權安裝），File > New，選一個空白範本\n"
        u"  2. File > Save As，另存到上面那個路徑\n"
        u"（或設定環境變數 %s 指到你放種子檔案的其他位置）\n"
        u"※ 若你還沒安裝 ArcGIS，可先切到上方「工作流」分頁點「開始執行」，"
        u"那是測試模式的完整流程示範，不需要 ArcGIS 也不消耗 API。"
        % (seed_path, SEED_MXD_ENV_VAR)
    )


class MissingSeedProjectError(Exception):
    """找不到「自動建立空白專案」需要的種子 .mxd，且無法用 arcpy 生成一份。

    2026-09-03 在真實 ArcMap 10.3 上實測發現：arcpy.mapping.MapDocument("NEW")
    在 ArcMap 的 arcpy 裡【不合法】——建構子的 assert 只接受既存檔案路徑或
    "CURRENT" 這個關鍵字（見 arcpy 原始碼 arcobjects/mixins.py 的
    MapDocumentMethods.__init__），"NEW" 不在允許範圍內，實測直接
    AssertionError: Invalid MXD filename。

    修法本來想直接複製 ArcGIS 安裝目錄裡 MapTemplates/ 底下的官方範本，但讀過
    Esri EULA（Desktop10.3/Documentation/Eula.pdf）Article 4.2 後放棄這條路：
    條款明文禁止 distribute 或 unbundle Software 的 component（4.2.c、4.2.i），
    範本檔案屬於 ArcGIS Desktop 這個 Software 的一部分，不能複製進版控或隨
    我們的程式散布。也試過直接用 Windows 內建 WSH／VBScript 驅動底層
    ArcObjects COM 幫使用者自動生成一份：CreateObject 成功但物件只暴露
    IUnknown（TypeName 回傳 "Unknown"），VBScript 只支援晚期繫結（IDispatch），
    碰不到 ArcObjects 給 VBA／VB6 用的早期繫結介面，結構性地走不通。

    因此「空白種子 .mxd」必須由使用者自己在自己的授權 ArcMap 上用
    File > New 建立、另存成一份專案自己的資產（性質上等同於使用授權軟體的
    輸出內容，不是 Esri 軟體元件本身），不隨這個專案的原始碼一起發布。
    找不到時明確報這個錯，而不是讓 MapDocument("NEW") 丟出看不懂的
    AssertionError。

    seed_path 另外存成屬性（不只是塞進訊息字串裡），讓
    arcpy_legacy_bridge_adapter.py 能在跨行程序列化時只傳遞這個純路徑欄位，
    不必冒險序列化整段中文訊息文字。
    """

    def __init__(self, seed_path):
        self.seed_path = _to_text(seed_path)
        message = build_missing_seed_message(self.seed_path)
        super(MissingSeedProjectError, self).__init__(message)


def _seed_mxd_path():
    override = os.environ.get(SEED_MXD_ENV_VAR, "").strip()
    if override:
        return override
    here = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(here, _SEED_MXD_RELATIVE_PATH)


def ensure_legacy_mxd_path(arcpy_module, project_path):
    """專案 .mxd 不存在時，從種子檔案複製出一份空白專案。

    arcpy.mapping.MapDocument("NEW") 在 ArcMap 上不合法（見
    MissingSeedProjectError 的說明），所以這裡改成複製使用者自備的種子
    .mxd，而不是嘗試用 arcpy 生成。父目錄不存在時會自動建立。

    SA-01/KF-015：project_path 必須位於 ARCGIS_WORKSPACE_ROOT 政策根內
    （未設定即預設拒絕）；違規拋 WorkspaceBoundaryError，不做任何建目錄或
    複製。檢查放在 exists 捷徑之前——邊界是位置政策，與檔案是否存在無關。
    """
    ensure_path_within_workspace(project_path, role="project_path")
    if os.path.exists(project_path):
        return
    seed_path = _seed_mxd_path()
    if not os.path.isfile(seed_path):
        raise MissingSeedProjectError(seed_path)
    parent = os.path.dirname(project_path)
    if parent and not os.path.exists(parent):
        os.makedirs(parent)
    shutil.copy2(seed_path, project_path)


def find_layer_assets(project_path):
    """掃描專案目錄及其直接子目錄，回傳可加入地圖的資料檔案絕對路徑列表。

    ⚠️ Python 2/3 相容（不用 pathlib、f-string、型別註解）。

    project_path 可以是專案檔（.mxd/.aprx）或目錄：傳專案檔時掃它的父目錄——
    read_state 就是傳專案檔路徑進來的（2026-10-23 修：此前直接 os.path.isdir
    判斷，檔案路徑恆為 False，disk_available_layers 永遠是空列表，LLM 看不到
    磁碟上任何可加入的資料，保守規劃出 0 步驟、整條流程空轉）。
    副檔名涵蓋 add_layer 實際接受的格式：.lyr/.lyrx/.shp/.kml/.kmz。
    project_path 若不存在，回傳空列表而不報錯；只掃一層子目錄（不遞歸）。
    """
    if os.path.isfile(project_path):
        scan_root = os.path.dirname(os.path.abspath(project_path))
    elif os.path.isdir(project_path):
        scan_root = os.path.abspath(project_path)
    else:
        return []
    result = []
    seen = set()
    _extensions = (".lyr", ".lyrx", ".shp", ".kml", ".kmz")
    subdirs = []
    try:
        for entry in os.listdir(scan_root):
            full = os.path.join(scan_root, entry)
            if os.path.isdir(full):
                subdirs.append(full)
    except OSError:
        return []
    for d in [scan_root] + subdirs:
        try:
            entries = os.listdir(d)
        except OSError:
            continue
        for entry in entries:
            full = os.path.join(d, entry)
            if (os.path.isfile(full)
                    and os.path.splitext(entry)[1].lower() in _extensions
                    and full not in seen):
                seen.add(full)
                result.append(full)
    return result


def ensure_pro_aprx_path(arcpy_module, project_path):
    """專案 .aprx 不存在時自動建空白：使用者沒起手專案就能直接跑。

    父目錄不存在時會自動建立（os.makedirs），避免 saveACopy 因為路徑缺級而失敗。

    ⚠️ 跟 ensure_legacy_mxd_path 不同：ArcGIS Pro 的 arcpy.mp.ArcGISProject
    文件記載 "NEW" 是合法值，會用 Pro 內建（不是從 MapTemplates 目錄額外
    載入）的預設範本生成空白專案，這是 arcpy.mp 這個模組自己的行為，不是
    我們要另外供應範本檔案。本機沒有 ArcGIS Pro 授權可驗證，這個假設尚未
    在真機上實測過——如果之後有 Pro 授權的機器，這裡也該比照 Legacy 補上
    真機驗證。

    SA-01/KF-015：與 ensure_legacy_mxd_path 同樣在 exists 捷徑前先做
    project_path 工作區邊界檢查（同一支檔案、同一種 mkdir+寫入型態）。
    """
    ensure_path_within_workspace(project_path, role="project_path")
    if os.path.exists(project_path):
        return
    parent = os.path.dirname(project_path)
    if parent and not os.path.exists(parent):
        os.makedirs(parent)
    project = arcpy_module.mp.ArcGISProject("NEW")
    project.saveACopy(project_path)
    del project


# ---- 圖形與座標工具（Legacy / Pro 共用） ----

_GEOM_COORD_RE = __import__("re")


def _normalize_coordinates(points, geometry_type):
    """Normalize coordinates to [(x,y),...] or (x,y). Handles [x,y], [[x,y]], [[[x,y],...]]."""
    if not isinstance(points, (list, tuple)):
        return points
    if len(points) == 0:
        return []
    first = points[0]
    if isinstance(first, (list, tuple)):
        if geometry_type == "POINT":
            return (float(first[0]), float(first[1]))
        if len(first) == 2 and all(isinstance(v, (int, float)) for v in first):
            return [(float(x), float(y)) for x, y in points]
        normalized = [_normalize_coordinates(segment, geometry_type) for segment in points]
        flat = []
        for seg in normalized:
            flat.extend(seg)
        return flat
    if geometry_type == "POINT":
        return (float(points[0]), float(points[1]))
    return [(float(points[0]), float(points[1]))]


def _make_geometry(coords, geometry_type, arcpy_module):
    """從座標陣列建立 arcpy geometry 物件。polygon 會自動補回起點使多邊形閉合。"""
    if geometry_type == "POINT":
        if not (-1e9 <= coords[0] <= 1e9 and -1e9 <= coords[1] <= 1e9):
            raise ValueError("coordinate out of bounds")
    elif geometry_type in ("POLYGON", "POLYLINE"):
        for x, y in coords:
            if not (-1e9 <= x <= 1e9 and -1e9 <= y <= 1e9):
                raise ValueError("coordinate out of bounds")
    if geometry_type == "POLYGON":
        if len(coords) > 0 and coords[0] != coords[-1]:
            coords = coords + [coords[0]]
        return arcpy_module.Polygon(
            arcpy_module.Array([arcpy_module.Point(float(x), float(y)) for x, y in coords])
        )
    if geometry_type == "POINT":
        return arcpy_module.Point(float(coords[0]), float(coords[1]))
    raise ValueError("不支持的 geometry_type：%s" % geometry_type)


# ---- 安全性驗證工具 ----


def _validate_calc_expression(expr):
    """Reject Python code-injection patterns in CalculateField expression."""
    if _GEOM_COORD_RE.search(r'__import__|exec\s*\(|eval\s*\(|open\s*\(|\bimport\b', str(expr)):
        raise ValueError("calculate_field expression contains disallowed Python pattern")


def _validate_where_clause(clause):
    """Reject SQL injection patterns in where_clause / definitionQuery.

    Accepts ordinary SQL fragments (field comparisons, string literals, etc.)
    but rejects dangerous DDL/DML keywords that would indicate injection.
    """
    if clause is None:
        return
    s = str(clause).upper()
    # Block common SQL injection / destructive DDL & DML keywords
    if _GEOM_COORD_RE.search(
        r'\b(DROP\s+TABLE|DELETE\s+FROM|INSERT\s+INTO|UPDATE\s+\w+\s+SET|'
        r'ALTER\s+TABLE|CREATE\s+TABLE|TRUNCATE\s+TABLE|EXEC\s+\w+\s*\(|'
        r'EXEC\s*\(|EXECUTE\s|\bGO\b|\bUNION\s+ALL?\s)'
        , s
    ):
        raise ValueError("where_clause contains disallowed SQL pattern")


def _ensure_output_dir(output_path):
    """arcpy 對不存在的輸出目錄只會丟語意不明的錯，先自己建好。"""
    parent = os.path.dirname(output_path)
    if parent and not os.path.exists(parent):
        os.makedirs(parent)


_require_output_dir = _ensure_output_dir


def _warm_up_arcpy(arcpy_module, probe_path):
    """Py2.7 arcpy 冷啟動地雷：`da.*Cursor` 若是該行程「第一個」arcpy 呼叫，
    會回 `RuntimeError: cannot open <path>`（真機 ArcMap 10.4.1 實證
    2026-10-18，同路徑先跑 Exists/ListFields 就正常）。開游標前先碰一次
    Exists 完成惰性初始化。探測失敗不影響主流程，交由呼叫端自己報錯。"""
    try:
        arcpy_module.Exists(probe_path)
    except Exception:
        pass
