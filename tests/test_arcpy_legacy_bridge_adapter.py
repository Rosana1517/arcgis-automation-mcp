"""補上已知問題 #2：Python 2.7/3 跨行程橋接。

用 mock 掉 subprocess.run 測橋接邏輯本身（JSON 組裝/解析、逾時處理、錯誤轉換）；
真正對著 python27.exe + 真實 ArcMap 的端到端驗證是另外手動跑的（見 project_state.md），
不放進這份會在任何機器上跑的自動化測試裡。
"""
from __future__ import annotations

import json
import subprocess
from unittest import mock

import pytest

from arcgis_automation.adapters.arcpy_adapter_utils import MissingSeedProjectError
from arcgis_automation.adapters.arcpy_legacy_bridge_adapter import (
    ArcMapLegacyBridgeAdapter,
    BridgeError,
    BridgeTimeoutError,
)
from arcgis_automation.errors import GeoprocessingError, ProjectNotFoundError


def _fake_completed(stdout: bytes, stderr: bytes = b"") -> subprocess.CompletedProcess:
    return subprocess.CompletedProcess(args=["fake"], returncode=0, stdout=stdout, stderr=stderr)


def test_read_state_parses_ok_response():
    ok_response = json.dumps({"ok": True, "result": {"layers": ["roads"]}}).encode("utf-8")
    with mock.patch(
        "arcgis_automation.adapters.arcpy_legacy_bridge_adapter.subprocess.run",
        return_value=_fake_completed(ok_response),
    ) as run:
        adapter = ArcMapLegacyBridgeAdapter(python27_exe="C:\\fake\\python.exe")
        result = adapter.read_state("C:\\proj\\a.mxd")

    assert result == {"layers": ["roads"]}
    # 呼叫端要傳正確的 method/project_path 給 worker
    sent_request = json.loads(run.call_args.kwargs["input"])
    assert sent_request == {"method": "read_state", "project_path": "C:\\proj\\a.mxd"}


def test_propose_change_sends_all_params_and_uses_configured_timeout():
    ok_response = json.dumps({"ok": True, "result": {"diff_summary": "x"}}).encode("utf-8")
    with mock.patch(
        "arcgis_automation.adapters.arcpy_legacy_bridge_adapter.subprocess.run",
        return_value=_fake_completed(ok_response),
    ) as run:
        adapter = ArcMapLegacyBridgeAdapter(python27_exe="C:\\fake\\python.exe", timeout_seconds=15)
        adapter.propose_change("C:\\proj\\a.mxd", {"action": "export_layout"}, "C:\\tmp\\p.png")

    sent_request = json.loads(run.call_args.kwargs["input"])
    assert sent_request == {
        "method": "propose_change",
        "project_path": "C:\\proj\\a.mxd",
        "change_spec": {"action": "export_layout"},
        "preview_path": "C:\\tmp\\p.png",
    }
    assert run.call_args.kwargs["timeout"] == 15


def test_worker_ioerror_response_raises_project_not_found_not_bridge_error():
    """2026-09-18 已知問題 #6 修複：legacy worker 回傳 IOError 應被分類成
    ProjectNotFoundError（SEV4，檔案不存在），不是被 BridgeError（SEV3）吞掉。
    同時保留 isinstance(e, IOError) 的舊契約，因為 ProjectNotFoundError 繼承
    builtins.FileNotFoundError（= OSError），而 IOError 是 OSError 的別名。"""
    error_response = json.dumps(
        {
            "ok": False,
            "error_type": "IOError",
            "error_message": "data_path 不存在",
            "traceback": "...",
        }
    ).encode("utf-8")
    with mock.patch(
        "arcgis_automation.adapters.arcpy_legacy_bridge_adapter.subprocess.run",
        return_value=_fake_completed(error_response),
    ):
        adapter = ArcMapLegacyBridgeAdapter(python27_exe="C:\\fake\\python.exe")
        with pytest.raises(ProjectNotFoundError) as exc_info:
            adapter.confirm_commit("C:\\proj\\a.mxd", {"action": "add_layer"})
    exc = exc_info.value
    assert isinstance(exc, IOError)   # 舊契約：isinstance 仍然成立
    assert isinstance(exc, ProjectNotFoundError)
    assert exc.severity == "SEV4"
    assert exc.user_hint


def test_worker_gp_error_response_raises_geoprocessing_error_not_bridge_error():
    """2026-09-18 已知問題：legacy worker 回傳 GeoprocessingError（arcpy.ExecuteError）
    應被分類成 GeoprocessingError（SEV2），不是被 BridgeError（SEV3）吞掉。"""
    error_response = json.dumps(
        {
            "ok": False,
            "error_type": "GeoprocessingError",
            "error_message": "ERROR 000840: 工具無法執行。",
            "traceback": "...",
        }
    ).encode("utf-8")
    with mock.patch(
        "arcgis_automation.adapters.arcpy_legacy_bridge_adapter.subprocess.run",
        return_value=_fake_completed(error_response),
    ):
        adapter = ArcMapLegacyBridgeAdapter(python27_exe="C:\\fake\\python.exe")
        with pytest.raises(GeoprocessingError) as exc_info:
            adapter.confirm_commit("C:\\proj\\a.mxd", {"action": "add_layer"})
    exc = exc_info.value
    assert isinstance(exc, GeoprocessingError)
    assert exc.severity == "SEV2"
    assert exc.user_hint


def test_subprocess_timeout_raises_bridge_timeout_error_not_a_silent_failure():
    """2026-08-20 實測背景：add_layer 曾在真機上無限期卡死過，跨行程呼叫的逾時
    不能被靜默吞掉或當成一般失敗，要是專屬的例外型別，讓呼叫端知道狀態不確定。"""
    with mock.patch(
        "arcgis_automation.adapters.arcpy_legacy_bridge_adapter.subprocess.run",
        side_effect=subprocess.TimeoutExpired(cmd="fake", timeout=60),
    ):
        adapter = ArcMapLegacyBridgeAdapter(python27_exe="C:\\fake\\python.exe")
        with pytest.raises(BridgeTimeoutError):
            adapter.read_state("C:\\proj\\a.mxd")


def test_empty_stdout_raises_bridge_error_instead_of_crashing_on_json_parse():
    with mock.patch(
        "arcgis_automation.adapters.arcpy_legacy_bridge_adapter.subprocess.run",
        return_value=_fake_completed(b"", stderr=b"python27 crashed somehow"),
    ):
        adapter = ArcMapLegacyBridgeAdapter(python27_exe="C:\\fake\\python.exe")
        with pytest.raises(BridgeError, match="沒有輸出"):
            adapter.read_state("C:\\proj\\a.mxd")


def test_only_last_stdout_line_is_parsed_as_json_noise_before_it_is_ignored():
    """arcpy 有時會在 stdout 印警告雜訊；只有最後一行是要解析的 JSON。"""
    noisy_output = ("some deprecation warning\nanother noisy line\n" + json.dumps(
        {"ok": True, "result": {"layers": []}}
    )).encode("utf-8")
    with mock.patch(
        "arcgis_automation.adapters.arcpy_legacy_bridge_adapter.subprocess.run",
        return_value=_fake_completed(noisy_output),
    ):
        adapter = ArcMapLegacyBridgeAdapter(python27_exe="C:\\fake\\python.exe")
        result = adapter.read_state("C:\\proj\\a.mxd")

    assert result == {"layers": []}


def test_missing_seed_project_error_is_reconstructed_with_full_guided_message():
    """2026-09-03：worker 端只回傳 seed_path（Python 2.7 + 中文路徑跨行程序列化
    整段訊息不可靠，見 legacy_bridge_worker.py 的說明），完整的分步驟指引要在
    這一端用 build_missing_seed_message() 重新組出來，不能只是把 seed_path
    原封不動當成錯誤訊息丟給呼叫端。"""
    error_response = json.dumps({
        "ok": False,
        "error_type": "MissingSeedProjectError",
        "seed_path": "C:\\proj\\assets\\blank_seed.mxd",
    }).encode("utf-8")
    with mock.patch(
        "arcgis_automation.adapters.arcpy_legacy_bridge_adapter.subprocess.run",
        return_value=_fake_completed(error_response),
    ):
        adapter = ArcMapLegacyBridgeAdapter(python27_exe="C:\\fake\\python.exe")
        with pytest.raises(MissingSeedProjectError) as exc_info:
            adapter.read_state("C:\\proj\\a.mxd")

    message = str(exc_info.value)
    assert "File > New" in message
    assert "C:\\proj\\assets\\blank_seed.mxd" in message
    assert exc_info.value.seed_path == "C:\\proj\\assets\\blank_seed.mxd"


def test_worker_env_sets_pythonpath_to_src_dir():
    adapter = ArcMapLegacyBridgeAdapter(python27_exe="C:\\fake\\python.exe")
    env = adapter._worker_env()
    assert env["PYTHONPATH"].endswith("src")


def test_worker_env_sets_lm_license_file_when_service_txt_exists(monkeypatch):
    """Subprocess 沒有 LM_LICENSE_FILE 時，FlexNet 找不到授權伺服器，GP
    工具會卡死。_worker_env() 應自動尋找 service.txt 並設入環境變數。"""
    fake_service = "C:\\fake\\License10.3\\bin\\service.txt"
    monkeypatch.setattr(
        "arcgis_automation.adapters.arcpy_legacy_bridge_adapter.find_license_file",
        lambda: fake_service,
    )
    adapter = ArcMapLegacyBridgeAdapter(python27_exe="C:\\fake\\python.exe")
    env = adapter._worker_env()
    assert env.get("LM_LICENSE_FILE") == fake_service


def test_worker_env_preserves_existing_lm_license_file():
    """若呼叫端已自行設定 LM_LICENSE_FILE，不應被覆蓋。"""
    with mock.patch.dict(
        "os.environ", {"LM_LICENSE_FILE": "C:\\user\\my_service.txt"}
    ):
        adapter = ArcMapLegacyBridgeAdapter(python27_exe="C:\\fake\\python.exe")
        env = adapter._worker_env()
        assert env["LM_LICENSE_FILE"] == "C:\\user\\my_service.txt"
