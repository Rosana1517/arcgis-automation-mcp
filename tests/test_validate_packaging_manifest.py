from validate_packaging_manifest import validate


def test_build_manifest_references_existing_sources():
    report = validate()
    assert report["ready"] is True
    assert report["missing_sources"] == []
    assert report["missing_expected"] == []
