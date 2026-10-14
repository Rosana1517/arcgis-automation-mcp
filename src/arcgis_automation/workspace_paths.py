# -*- coding: utf-8 -*-
"""工作區路徑邊界政策（SA-01 / KF-015 / D-018）的共用 helper。

⚠️ Python 2/3 相容語法（不用 f-string、型別註解、pathlib、dataclasses）——
這個模組會被跑在 ArcMap 內建 Python 2.7.14 的 arcmap_buffer_worker.py 與
arcpy_adapter_utils.py 匯入，語法上一違規就是真機 SyntaxError。

政策根（單一來源）：

    環境變數 ARCGIS_WORKSPACE_ROOT 指向唯一允許的 workspace 根目錄
    （WORKSPACE_ROOT_ENV_VAR）。

預設拒絕（fail closed）：

    ARCGIS_WORKSPACE_ROOT 未設定或為空白時，任何路徑都以
    WorkspaceBoundaryError(reason="root_unset") 拒絕——不是放行。設定遺漏
    必須是營運者看得懂、可採取行動的錯誤，而不是靜靜繞過邊界。

包含判斷演算法（沿用 recovery.py:27 的慣用語，repo 內唯一寫法正確處）：

    兩側都以 os.path.normcase + os.path.realpath（無法取用時退回
    os.path.abspath）正規化後，候選路徑等於根目錄、或以
    「根目錄去除尾端分隔錨定 + os.sep」為前綴，才視為包含。realpath 先把
    ".."／多餘分隔符／其他拼寫的同等路徑解析殆盡，使 C:\\ws\\..\\escape
    這類詞法穿越在比對前就現形；normcase 讓 Windows 大小寫與 / \\ 混寫
    不會成為逃逸通道。刻意不用裸 startswith／commonpath 比對，就是為了
    避開 "C:\\wsx" 冒充 "C:\\ws" 這類同磁碟字首陷阱。

已盤點、可改變寫入位置但尚未接線的環境變數（D-018；本模組只做清單盤點，
把這些 consumer 納入政策根約束是追蹤中的後續項——刻意不在 P0 修補裡一併
接線，避免不可驗證的大 diff 混入）：

    ARCGIS_PREVIEW_DIR、ARCGIS_WORKFLOW_DIR、ARCGIS_JOBS_DB、
    ARCGIS_XY_STAGING_DIR、ARCGIS_BLANK_MXD_SEED、
    ARCGIS_LEGACY_DIAGNOSTIC_LOG

殘留限制（如實記錄，不假裝不存在）：

    Python 2.7 的 os.path.realpath 在 Windows 上不解析 symlink／junction
    reparse point。因此本包含判斷對詞法穿越（..）、UNC 路徑、其他磁碟機、
    大小寫變體是精確的；對 reparse point 則是最佳努力（best-effort）。
    能在本機建立 symlink 的使用者，本就等價擁有對解析目標的寫入權限；
    這道控制的目的是擋掉意外操作與 LLM 驅動的路徑逃逸，不是對抗已經
    具備權限的本機攻擊者。
"""
import os
import sys

WORKSPACE_ROOT_ENV_VAR = "ARCGIS_WORKSPACE_ROOT"
CONFIGURED_ROOT_ENV_VARS = (
    "ARCGIS_PREVIEW_DIR",
    "ARCGIS_WORKFLOW_DIR",
    "ARCGIS_JOBS_DB",
    "ARCGIS_XY_STAGING_DIR",
    "ARCGIS_BLANK_MXD_SEED",
    "ARCGIS_LEGACY_DIAGNOSTIC_LOG",
)

if sys.version_info[0] < 3:
    _STRING_TYPES = (str, unicode)  # noqa: F821 -- Python 2.7 相容：unicode 只在 Py2 存在
else:
    _STRING_TYPES = (str,)


if sys.version_info[0] < 3:
    def _decode_bytes(value):
        """Py2 的 os.environ 是位元組 str（fs 編碼，Windows 上是 cp950 之類）；
        解碼成 unicode 才能與 JSON 來的 unicode 路徑比對。解碼失敗退回
        replace——寧可拿到近似字串讓邊界判斷拒絕，也不是 Crash。"""
        try:
            return value.decode(sys.getfilesystemencoding() or "utf-8")
        except (UnicodeDecodeError, LookupError):
            return value.decode("utf-8", "replace")
else:
    def _decode_bytes(value):
        """Py3 防禦：bytes 路徑值統一轉 str，讓比對兩側型別永遠一致。"""
        return value.decode("utf-8", "replace")


def _as_text(value):
    """把路徑值轉成一致的字串形態（Py2 unicode／Py3 str）。

    型別不一致是硬傷：Py2 拿 env 的位元組根目錄與 JSON 的 unicode 候選路徑
    比對，會觸發隱式 ASCII 解碼——中文路徑直接 UnicodeDecodeError，邊界
    檢查在真機上是 Crash 而不是拒絕（realmachine case2 抓到的就是這個）。
    """
    if isinstance(value, bytes):
        return _decode_bytes(value)
    if isinstance(value, _STRING_TYPES):
        return value
    if value is None:
        return ""
    fspath = getattr(os, "fspath", None)
    if fspath is not None:
        try:
            return fspath(value)
        except TypeError:
            return str(value)
    return str(value)


def _normalize(path):
    """normcase + realpath（解析失敗或取用不到時退回 abspath）正規化。

    Py3.9 的 realpath 對連不到的 UNC 路徑會拋 OSError（Py2.7 與 Py3.10+ 不
    會）；「無法解析」就退回詞法正規化，比把 OSError 洩漏給呼叫端更符合邊界
    政策的意圖——這道控制要擋路，不是在本機當機。
    """
    text = _as_text(path)
    real = getattr(os.path, "realpath", None)
    absolute = None
    if real is not None:
        try:
            absolute = real(text)
        except (OSError, ValueError):
            absolute = None
    if absolute is None:
        absolute = os.path.abspath(text)
    return os.path.normcase(absolute)


def resolve_workspace_root(env=None):
    """讀取並正規化政策根；未設定／空白／非字串皆回 None（呼叫端負責拒絕）。"""
    source = os.environ if env is None else env
    raw = source.get(WORKSPACE_ROOT_ENV_VAR)
    if not isinstance(raw, _STRING_TYPES):
        return None
    raw = raw.strip()
    if not raw:
        return None
    return _normalize(raw)


def _has_parent_component(value):
    for part in value.replace("\\", "/").split("/"):
        if part == "..":
            return True
    return False


def is_path_like(value):
    """值是否為「路徑形態」：絕對路徑、含路徑分隔符、或任一路徑元件是 ".."。

    Bare layer name（例如 "roads"）回 False——它不指向檔案系統的任何位置，
    無從逃逸；這是 input_layer 寬容（carve-out）的依據。非字串回 False。
    """
    if not isinstance(value, _STRING_TYPES):
        return False
    if os.path.isabs(value):
        return True
    if "/" in value or "\\" in value:
        return True
    return _has_parent_component(value)


def is_path_within(root, candidate):
    """candidate 正規化後是否包含於 root（相等，或 root 的後代路徑）。"""
    if not root or not candidate:
        return False
    root_norm = _normalize(root)
    candidate_norm = _normalize(candidate)
    if root_norm == candidate_norm:
        return True
    return candidate_norm.startswith(root_norm.rstrip(os.sep) + os.sep)


class WorkspaceBoundaryError(ValueError):
    """路徑違反工作區邊界政策。

    屬性 reason 為 "root_unset"（政策根未設定，預設拒絕）或
    "outside_workspace"（路徑在政策根之外）；path／role 記錄被拒絕的
    路徑與它的角色（input_layer／output_path／project_path／path）。
    """

    def __init__(self, reason, path, role, message=None):
        self.reason = reason
        self.path = path
        self.role = role
        if message is None:
            if reason == "root_unset":
                message = (
                    u"工作區路徑邊界政策：環境變數 %s 未設定，依預設拒絕（fail closed）。"
                    u"請先將 %s 設定為允許的工作區根目錄後再重試。被拒絕的%s：%s"
                    % (WORKSPACE_ROOT_ENV_VAR, WORKSPACE_ROOT_ENV_VAR, role, path)
                )
            else:
                message = (
                    u"工作區路徑邊界政策：%s 不在 %s 設定的工作區內，已拒絕。"
                    u"請將檔案移進工作區，或調整 %s。被拒絕的%s：%s"
                    % (role, WORKSPACE_ROOT_ENV_VAR, WORKSPACE_ROOT_ENV_VAR, role, path)
                )
        self.message = message
        super(WorkspaceBoundaryError, self).__init__(message)


def ensure_path_within_workspace(path, root=None, role="path", require_path_like=False):
    """通過邊界檢查時回傳 path 的字串形態，否則拋 WorkspaceBoundaryError。

    root 為 None 時改用 ARCGIS_WORKSPACE_ROOT；設定遺漏→root_unset 拒絕。
    require_path_like=True 且 path 不是路徑形態（bare layer name）時直接
    放行並原樣回傳——名稱不指向檔案系統位置，無從構成逃逸。
    非字串路徑（Path 等）走 _as_text 轉換後參與正規化比對。
    """
    if require_path_like and not is_path_like(path):
        return _as_text(path)
    if root is None:
        root = resolve_workspace_root()
    if root is None:
        raise WorkspaceBoundaryError("root_unset", _as_text(path), role)
    if not is_path_within(root, path):
        raise WorkspaceBoundaryError("outside_workspace", _as_text(path), role)
    return _as_text(path)
