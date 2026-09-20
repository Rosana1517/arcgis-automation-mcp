"""驗證 errors.py 每個類別的 severity 欄位對應正確的嚴重性等級。

對應 agency-agents Incident Response Commander 的 SEV1–SEV4 分級規則：
- LicensingError     → SEV1（🔴 Critical）
- GeoprocessingError → SEV2（🟠 High）
- LLMPlanningError   → SEV3（🟡 Medium）
- AdapterError       → SEV3（🟡 Medium）
- ProjectNotFoundError → SEV4（🔵 Low）
"""
import pytest

from arcgis_automation.errors import (
    AdapterError,
    ArcGISAutomationError,
    GeoprocessingError,
    LicensingError,
    LLMPlanningError,
    ProjectNotFoundError,
)


@pytest.mark.parametrize(
    "error_cls,expected_severity",
    [
        (LicensingError, "SEV1"),
        (GeoprocessingError, "SEV2"),
        (LLMPlanningError, "SEV3"),
        (AdapterError, "SEV3"),
        (ProjectNotFoundError, "SEV4"),
    ],
)
def test_error_class_has_correct_severity(error_cls, expected_severity):
    exc = error_cls("test message")
    assert exc.severity == expected_severity
    assert isinstance(exc, ArcGISAutomationError)


def test_base_class_defaults_to_sev4():
    """基底類別（不重寫 _severity）預設為 SEV4。"""
    class UnknownError(ArcGISAutomationError):
        pass

    exc = UnknownError("anything")
    assert exc.severity == "SEV4"


def test_severity_survives_custom_message():
    """有自訂訊息時 severity 仍然正確。"""
    exc = LicensingError("custom message here")
    assert exc.severity == "SEV1"
    assert str(exc) == "custom message here"
