from arcmap_mcp_server.server_doctor import _xls_provider_check


def test_xls_provider_check_is_non_destructive_and_never_claims_verified(monkeypatch):
    monkeypatch.setattr("arcmap_mcp_server.server_doctor.shutil.which", lambda _name: None)
    result = _xls_provider_check()
    assert result["name"] == "xls_provider_hint"
    assert result["status"] == "warn"
    assert "xls" in result["message"]
    assert isinstance(result["details"]["pywin32"], bool)
