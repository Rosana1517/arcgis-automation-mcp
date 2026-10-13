from pathlib import Path


WORKER = Path("src/arcgis_automation/legacy_bridge_worker.py").read_text(encoding="utf-8")


def test_worker_reads_until_eof_with_bounded_chunks() -> None:
    assert "def _read_request_bytes" in WORKER
    assert "while True:" in WORKER
    assert "chunk_size=64 * 1024" in WORKER
    assert "request exceeds maximum size" in WORKER
    assert "raw = _read_request_bytes()" in WORKER
