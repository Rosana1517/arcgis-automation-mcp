from arcgis_automation.contracts import CapabilityProfile, ToolRequest
from arcgis_automation.tool_registry import ToolRegistry


def ready_arcmap() -> CapabilityProfile:
    return CapabilityProfile(
        backend="arcmap",
        product="ArcGIS Desktop",
        version="10.4.1",
        runtime_type="arcmap",
        arcpy_available=True,
        license_status="available",
        status="ready",
        evidence_level="real_machine",
    )


def test_registry_exposes_first_wave_tools() -> None:
    names = {tool.name for tool in ToolRegistry().list_tools()}
    assert names == {"add_layer", "buffer", "clip", "intersection", "export_layout", "kml_export"}


def test_tool_request_requires_declared_arguments() -> None:
    request = ToolRequest("buffer", {"input_layer": "roads"}, "req-1")
    errors = ToolRegistry().validate_tool_call(request, ready_arcmap())
    assert "missing required argument: output_path" in errors
    assert "missing required argument: distance" in errors


def test_kml_export_requires_project_layer_output() -> None:
    request = ToolRequest("kml_export", {"layer": "roads"}, "req-kml")
    errors = ToolRegistry().validate_tool_call(request, ready_arcmap())
    assert "missing required argument: project_path" in errors
    assert "missing required argument: output_path" in errors


def test_unknown_tool_is_rejected() -> None:
    request = ToolRequest("execute_python", {}, "req-2")
    assert ToolRegistry().validate_tool_call(request, ready_arcmap()) == [
        "unknown tool: execute_python"
    ]


def test_unready_profile_is_rejected() -> None:
    profile = CapabilityProfile(backend="arcmap", status="unknown")
    request = ToolRequest("export_layout", {"output_path": "out.pdf"}, "req-3")
    assert "ArcGIS capability profile is not ready" in ToolRegistry().validate_tool_call(
        request, profile
    )
