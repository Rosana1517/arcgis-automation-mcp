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
        u"（或設定環境變數 %s 指到你放種子檔案的其他位置）"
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
    """
    if os.path.exists(project_path):
        return
    seed_path = _seed_mxd_path()
    if not os.path.isfile(seed_path):
        raise MissingSeedProjectError(seed_path)
    parent = os.path.dirname(project_path)
    if parent and not os.path.exists(parent):
        os.makedirs(parent)
    shutil.copy2(seed_path, project_path)


def ensure_pro_aprx_path(arcpy_module, project_path):
    """專案 .aprx 不存在時自動建空白：使用者沒起手專案就能直接跑。

    父目錄不存在時會自動建立（os.makedirs），避免 saveACopy 因為路徑缺級而失敗。

    ⚠️ 跟 ensure_legacy_mxd_path 不同：ArcGIS Pro 的 arcpy.mp.ArcGISProject
    文件記載 "NEW" 是合法值，會用 Pro 內建（不是從 MapTemplates 目錄額外
    載入）的預設範本生成空白專案，這是 arcpy.mp 這個模組自己的行為，不是
    我們要另外供應範本檔案。本機沒有 ArcGIS Pro 授權可驗證，這個假設尚未
    在真機上實測過——如果之後有 Pro 授權的機器，這裡也該比照 Legacy 補上
    真機驗證。
    """
    if os.path.exists(project_path):
        return
    parent = os.path.dirname(project_path)
    if parent and not os.path.exists(parent):
        os.makedirs(parent)
    project = arcpy_module.mp.ArcGISProject("NEW")
    project.saveACopy(project_path)
    del project
