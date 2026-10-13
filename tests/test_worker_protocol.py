import pytest

from arcgis_automation.worker_protocol import (
    WorkerProtocolError, decode_message, encode_message, sanitized_worker_environment,
)


def test_protocol_round_trips_utf8_chinese_payload():
    raw = encode_message("PROGRESS", "run-1", 2, {"message": "處理中", "completed": 1})
    assert decode_message(raw)["payload"]["message"] == "處理中"


def test_protocol_rejects_unknown_event_and_invalid_input():
    with pytest.raises(WorkerProtocolError):
        encode_message("RAW_CODE", "run-1", 1, {})
    with pytest.raises(WorkerProtocolError):
        decode_message(b"not json\n")


def test_sanitized_environment_does_not_forward_path_or_gdal_variables():
    clean = sanitized_worker_environment({"SYSTEMROOT": "C:/Windows", "PATH": "bad", "GDAL_DATA": "bad"})
    assert clean == {"SYSTEMROOT": "C:/Windows"}
