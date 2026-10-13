import subprocess
from unittest import mock

import pytest

from arcgis_automation.worker_process import ArcGISWorkerProcess, WorkerProcessError
from arcgis_automation.worker_protocol import encode_message


def _process(stdout=b"", stderr=b"", returncode=0):
    process = mock.Mock()
    process.communicate.return_value = (stdout, stderr)
    process.returncode = returncode
    return process


def test_worker_process_yields_only_valid_jsonl_events():
    lines = encode_message("ACCEPTED", "run", 1, {}) + encode_message("FINISHED", "run", 2, {})
    with mock.patch("arcgis_automation.worker_process.subprocess.Popen", return_value=_process(lines)) as popen:
        events = list(ArcGISWorkerProcess("arcmap-python", "worker.py").run(ArcGISWorkerProcess.request("run", {})))
    assert [event["event_type"] for event in events] == ["ACCEPTED", "FINISHED"]
    assert "PATH" not in popen.call_args.kwargs["env"]


def test_worker_process_rejects_non_protocol_output_and_timeout():
    with mock.patch("arcgis_automation.worker_process.subprocess.Popen", return_value=_process(b"log noise\n")):
        with pytest.raises(WorkerProcessError, match="non-protocol"):
            list(ArcGISWorkerProcess("x", "w").run(b"{}"))
    process = _process()
    process.communicate.side_effect = [subprocess.TimeoutExpired("x", 1), (b"", b"")]
    with mock.patch("arcgis_automation.worker_process.subprocess.Popen", return_value=process):
        with pytest.raises(WorkerProcessError, match="timeout"):
            list(ArcGISWorkerProcess("x", "w", 1).run(b"{}"))
    process.kill.assert_called_once()
