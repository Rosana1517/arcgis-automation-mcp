"""reset_gp_engine 的進程識別邏輯單元測試。

重點驗證安全邊界：只清 ArcGIS 自帶的 python 殘留進程，絕不誤殺專案 venv、
授權守護進程（lmgrd/ARCGIS.exe）或使用者開著的 ArcMap GUI。
"""
from __future__ import annotations

import reset_gp_engine as r


class FakeProc:
    def __init__(self, name: str, exe: str):
        self._name = name
        self._exe = exe

    def name(self) -> str:
        return self._name

    def exe(self) -> str:
        return self._exe


def test_detects_arcmap_python27_worker():
    p = FakeProc("python.exe", r"C:\Python27\ArcGIS10.4\python.exe")
    assert r._is_arcgis_owned(p)


def test_detects_arcgis_desktop_python():
    p = FakeProc("python.exe",
                 r"C:\Program Files\ArcGIS\Desktop10.4\bin\Python\envs\arcgis10.4\python.exe")
    assert r._is_arcgis_owned(p)


def test_excludes_project_venv_python():
    """關鍵安全邊界：專案虛擬環境路徑含資料夾名「ArcGIS自動化操控」，
    但路徑不命中 python27 / arcgis\\desktop / arcgis\\pro，必須被排除。"""
    p = FakeProc("python.exe",
                 r"C:\Users\Tong\Desktop\Project 2\ArcGIS自動化操控\.venv-mcp\Scripts\python.exe")
    assert not r._is_arcgis_owned(p)


def test_excludes_license_daemon():
    p = FakeProc("ARCGIS.exe",
                 r"C:\Program Files\ArcGIS\LicenseManager\bin\ARCGIS.exe")
    assert not r._is_arcgis_owned(p)


def test_excludes_lmgrd():
    p = FakeProc("lmgrd.exe", r"C:\Program Files\ArcGIS\LicenseManager\bin\lmgrd.exe")
    assert not r._is_arcgis_owned(p)


def test_excludes_arcmap_gui():
    """誤殺使用者開著的 ArcMap GUI 會丟工作，必須排除。"""
    p = FakeProc("ArcMap.exe",
                 r"C:\Program Files\ArcGIS\Desktop10.4\bin\ArcMap.exe")
    assert not r._is_arcgis_owned(p)


def test_excludes_random_system_python():
    p = FakeProc("python.exe", r"C:\Python39\python.exe")
    assert not r._is_arcgis_owned(p)
