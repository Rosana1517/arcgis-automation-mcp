# -*- coding: utf-8 -*-
"""KF-015/SA-01 工作區路徑邊界的 ArcMap 真機驗收；不納入一般 pytest suite。

（realmachine_ 前綴不會被 pytest 收集；風格對齊 realmachine_stdio_acceptance.py。）

以 ArcGIS-owned Python 逐案例 spawn arcmap_buffer_worker.py，完全比照
ArcGISWorkerProcess 的受控 transport：[python_exe, worker_script]、stdin/stdout
管線、env 只取 sanitized_worker_environment()（Py3 驅動端）或同一份允許清單
的內建回落（Py2.7 驅動端——那時匯入 worker_protocol 會 SyntaxError），再外加
ARCGIS_WORKSPACE_ROOT（案例 4 刻意不加）。

鐵律：任何案例都不准假造結果。XY 資產來源缺失或 arcpy 不可用→NOT_RUN 並附
原因；只有斷言失敗才算 FAIL。退出碼：任一 FAIL 即非 0。
"""
from __future__ import print_function

import json
import os
import shutil
import subprocess
import sys
import tempfile

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_PYTHON_EXE = r"C:\Python27\ArcGIS10.4\python.exe"
XY_SOURCE_DIR = os.path.join(REPO_ROOT, "test_assets", "_xy_converted")
# 與 worker_protocol.sanitized_worker_environment 的 allowed 保持一致（Py2.7 回落用）
_ALLOWED_ENV = ("SYSTEMROOT", "WINDIR", "COMSPEC", "TEMP", "TMP", "USERPROFILE",
                "ARCGIS_WORKSPACE_ROOT")
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _sanitized_env():
    """優先呼叫真的 sanitized_worker_environment()；匯入失敗（Py2.7）用同清單內建。"""
    src_root = os.path.join(REPO_ROOT, "src")
    sys.path.insert(0, src_root)
    try:
        from arcgis_automation.worker_protocol import sanitized_worker_environment
    except Exception:
        sanitized_worker_environment = None
    finally:
        try:
            sys.path.remove(src_root)
        except ValueError:
            pass
    if sanitized_worker_environment is not None:
        return sanitized_worker_environment()
    return {key: os.environ[key] for key in _ALLOWED_ENV if os.environ.get(key)}


def _request(arguments):
    message = {"protocol_version": "1.0", "event_type": "REQUEST", "run_id": "kf015",
               "sequence": 1,
               "payload": {"tool_id": "buffer", "arguments": arguments, "start_sequence": 1}}
    return (json.dumps(message, ensure_ascii=False) + "\n").encode("utf-8")


def _spawn(python_exe, worker_script, env, arguments):
    process = subprocess.Popen(
        [python_exe, worker_script], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, env=env, creationflags=_NO_WINDOW)
    stdout, stderr = process.communicate(_request(arguments))
    events = []
    for line in stdout.splitlines():
        line = line.strip()
        if line:
            events.append(json.loads(line.decode("utf-8")))
    return events, stderr.decode("utf-8", "replace"), process.returncode


def _event_types(events):
    return [event.get("event_type") for event in events]


def _error_code(events):
    for event in events:
        if event.get("event_type") == "ERROR":
            return event.get("payload", {}).get("normalized_error")
    return None


def _finished_status(events):
    for event in reversed(events):
        if event.get("event_type") == "FINISHED":
            return event.get("payload", {}).get("status")
    return None


def _copy_xy_assets(root):
    copied = []
    if not os.path.isdir(XY_SOURCE_DIR):
        return copied
    for name in sorted(os.listdir(XY_SOURCE_DIR)):
        if name.startswith("trace_points3."):
            shutil.copy2(os.path.join(XY_SOURCE_DIR, name), os.path.join(root, name))
            copied.append(name)
    return copied


def _arcpy_available(python_exe):
    try:
        process = subprocess.Popen([python_exe, "-c", "import arcpy"],
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        process.communicate()
        return process.returncode == 0
    except OSError:
        return False


def _happy_case(python_exe, worker_script, root):
    """案例 1：工作區內真實 Buffer——RESULT + succeeded + 輸出落盤。"""
    result = {"case": "case1_real_buffer_inside_workspace", "status": "NOT_RUN", "reason": ""}
    copied = _copy_xy_assets(root)
    if not copied:
        result["reason"] = "XY 資產來源缺失：%s" % XY_SOURCE_DIR
        return result
    if not _arcpy_available(python_exe):
        result["reason"] = "arcpy 不可用（%s -c 'import arcpy' 失敗）" % python_exe
        return result
    output = os.path.join(root, "boundary_out.shp")
    env = _sanitized_env()
    env["ARCGIS_WORKSPACE_ROOT"] = root
    events, stderr, returncode = _spawn(python_exe, worker_script, env, {
        "input_layer": os.path.join(root, "trace_points3.shp"),
        "output_path": output,
        "distance": {"value": 100, "unit": "meter"}})
    types_ = _event_types(events)
    ok = ("RESULT" in types_ and _finished_status(events) == "succeeded"
          and os.path.exists(output))
    result["status"] = "PASS" if ok else "FAIL"
    if not ok:
        result["reason"] = "events=%s output_exists=%s rc=%s stderr=%s" % (
            types_, os.path.exists(output), returncode, stderr[-300:])
    return result


def _denial_case(name, python_exe, worker_script, env, arguments, expected_code, must_not_exist):
    """共用拒絕斷言：序列恰為 ACCEPTED→ERROR→FINISHED、錯誤碼相符、無檔案外洩。"""
    result = {"case": name, "status": "FAIL", "reason": ""}
    try:
        events, stderr, returncode = _spawn(python_exe, worker_script, env, arguments)
    except OSError as exc:
        result["reason"] = "spawn failed: %r" % (exc,)
        return result
    leaked = [path for path in must_not_exist if os.path.exists(path)]
    types_ = _event_types(events)
    if (types_ == ["ACCEPTED", "ERROR", "FINISHED"]
            and _error_code(events) == expected_code
            and _finished_status(events) == "failed"
            and not leaked):
        result["status"] = "PASS"
    else:
        result["reason"] = ("events=%s code=%s status=%s leaked=%s rc=%s stderr=%s"
                            % (types_, _error_code(events), _finished_status(events),
                               leaked, returncode, stderr[-300:]))
    return result


def main(argv):
    python_exe = argv[0] if argv else DEFAULT_PYTHON_EXE
    worker_script = argv[1] if len(argv) > 1 else os.path.join(
        REPO_ROOT, "src", "arcgis_automation", "arcmap_buffer_worker.py")
    results = []
    workdir = tempfile.mkdtemp(prefix="kf015_boundary_")
    try:
        root = os.path.join(workdir, "workspace")
        os.makedirs(root)
        results.append(_happy_case(python_exe, worker_script, root))

        env = _sanitized_env()
        env["ARCGIS_WORKSPACE_ROOT"] = root

        results.append(_denial_case(
            "case2_input_layer_outside_root", python_exe, worker_script, env,
            {"input_layer": "C:/Windows/System32/x.shp",
             "output_path": os.path.join(root, "out2.shp"),
             "distance": {"value": 100, "unit": "meter"}},
            "INPUT_PATH_OUTSIDE_WORKSPACE",
            [os.path.join(root, "out2.shp")]))

        results.append(_denial_case(
            "case3_output_path_outside_root", python_exe, worker_script, env,
            {"input_layer": os.path.join(root, "trace_points3.shp"),
             "output_path": os.path.join(workdir, "escape3.shp"),
             "distance": {"value": 100, "unit": "meter"}},
            "OUTPUT_PATH_OUTSIDE_WORKSPACE",
            [os.path.join(workdir, "escape3.shp")]))

        env_without_root = _sanitized_env()
        env_without_root.pop("ARCGIS_WORKSPACE_ROOT", None)
        results.append(_denial_case(
            "case4_workspace_root_absent_from_env", python_exe, worker_script,
            env_without_root,
            {"input_layer": os.path.join(root, "trace_points3.shp"),
             "output_path": os.path.join(root, "out4.shp"),
             "distance": {"value": 100, "unit": "meter"}},
            "WORKSPACE_ROOT_UNSET",
            [os.path.join(root, "out4.shp")]))

        results.append(_denial_case(
            "case5_traversal_escape_output", python_exe, worker_script, env,
            {"input_layer": os.path.join(root, "trace_points3.shp"),
             "output_path": os.path.join(root, "..", "escape5.shp"),
             "distance": {"value": 100, "unit": "meter"}},
            "OUTPUT_PATH_OUTSIDE_WORKSPACE",
            [os.path.join(workdir, "escape5.shp")]))
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
    report = {"python_exe": python_exe, "worker_script": worker_script,
              "results": results}
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 1 if any(item["status"] == "FAIL" for item in results) else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
