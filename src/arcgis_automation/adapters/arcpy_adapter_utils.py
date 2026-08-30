# -*- coding: utf-8 -*-
"""兩個 Adapter 共用的路徑前置處理邏輯。

從 arcpy_legacy_adapter.py / arcpy_pro_adapter.py 拆出來維持各自 300 行上限
（ARCH.md 第 11 節檔案上限規則）。
"""
import os


def ensure_legacy_mxd_path(arcpy_module, project_path):
    """專案 .mxd 不存在時自動建空白：使用者沒起手專案就能直接跑。

    父目錄不存在時會自動建立（os.makedirs），避免 saveACopy 因為路徑缺級而失敗。
    """
    if os.path.exists(project_path):
        return
    parent = os.path.dirname(project_path)
    if parent and not os.path.exists(parent):
        os.makedirs(parent)
    mxd = arcpy_module.mapping.MapDocument("NEW")
    mxd.saveACopy(project_path)
    del mxd


def ensure_pro_aprx_path(arcpy_module, project_path):
    """專案 .aprx 不存在時自動建空白：使用者沒起手專案就能直接跑。

    父目錄不存在時會自動建立（os.makedirs），避免 saveACopy 因為路徑缺級而失敗。
    """
    if os.path.exists(project_path):
        return
    parent = os.path.dirname(project_path)
    if parent and not os.path.exists(parent):
        os.makedirs(parent)
    project = arcpy_module.mp.ArcGISProject("NEW")
    project.saveACopy(project_path)
    del project
