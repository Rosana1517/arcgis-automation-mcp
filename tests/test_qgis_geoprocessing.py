"""qgis_geoprocessing 後端單元測試（雙棲 Phase 2）：argv 建構純函式 + 可注入 runner，
不需安裝 QGIS。"""
from __future__ import annotations

import subprocess

import pytest

from arcgis_automation.adapters import qgis_geoprocessing as gp
from arcgis_automation.adapters.qgis_geoprocessing import (
    QgisBackendError,
    build_buffer_argv,
    build_clip_argv,
    build_intersection_argv,
    build_reproject_argv,
    build_run_argv,
    resolve_qgis_process,
    run_algorithm,
)


def test_build_reproject_argv():
    argv = build_reproject_argv(_EXE, "in.shp", "out.shp", "EPSG:3826")
    assert "native:reprojectlayer" in argv
    assert "TARGET_CRS=EPSG:3826" in argv
    assert "INPUT=in.shp" in argv and "OUTPUT=out.shp" in argv

_EXE = r"C:\QGIS\bin\qgis_process.bat"


def test_build_buffer_argv_has_core_params():
    argv = build_buffer_argv(_EXE, "in.shp", "out.shp", 300)
    assert argv[:3] == [_EXE, "run", "native:buffer"]
    assert "INPUT=in.shp" in argv
    assert "DISTANCE=300" in argv
    assert "OUTPUT=out.shp" in argv


def test_build_run_argv_generic():
    argv = build_run_argv(_EXE, "native:dissolve", {"INPUT": "a.shp", "OUTPUT": "o.shp"})
    assert argv[:4] == [_EXE, "run", "native:dissolve", "--"]
    assert "INPUT=a.shp" in argv and "OUTPUT=o.shp" in argv


def test_build_clip_and_intersection_argv():
    clip = build_clip_argv(_EXE, "a.shp", "b.shp", "o.shp")
    assert "native:clip" in clip and "OVERLAY=b.shp" in clip and "INPUT=a.shp" in clip
    inter = build_intersection_argv(_EXE, "a.shp", "c.shp", "o.shp")
    assert "native:intersection" in inter and "OVERLAY=c.shp" in inter


def test_resolve_qgis_process_finds_candidate():
    got = resolve_qgis_process(
        qgis_root=r"C:\QGIS",
        isfile=lambda p: p.endswith("qgis_process-qgis.bat"),
    )
    assert got.endswith("qgis_process-qgis.bat")


def test_resolve_qgis_process_no_install_raises():
    with pytest.raises(QgisBackendError):
        resolve_qgis_process(qgis_root=None, detect_root=lambda: None)


def test_resolve_qgis_process_root_without_exe_raises():
    with pytest.raises(QgisBackendError):
        resolve_qgis_process(qgis_root=r"C:\QGIS", isfile=lambda p: False)


def test_run_algorithm_success_uses_devnull_stdin():
    calls = {}

    def fake_run(argv, **kwargs):
        calls.update(kwargs)
        return subprocess.CompletedProcess(argv, 0, stdout="ok", stderr="")

    result = run_algorithm([_EXE, "run", "native:buffer"], runner=fake_run)
    assert result["success"] is True
    assert calls["stdin"] is subprocess.DEVNULL


def test_run_algorithm_nonzero_raises():
    def fake_run(argv, **kwargs):
        return subprocess.CompletedProcess(argv, 1, stdout="", stderr="boom")

    with pytest.raises(QgisBackendError):
        run_algorithm([_EXE], runner=fake_run)


def test_run_algorithm_oserror_raises():
    def fake_run(argv, **kwargs):
        raise OSError("not found")

    with pytest.raises(QgisBackendError):
        run_algorithm([_EXE], runner=fake_run)
