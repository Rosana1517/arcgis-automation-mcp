"""arcgis_automation package."""

# 強制讓 PyInstaller 打包時追蹤到同目錄的所有子模組，
# 因為 __init__.py 為空時靜態分析會漏掉它們。
import arcgis_automation.composition_root  # noqa: F401
import arcgis_automation.engine_router     # noqa: F401
import arcgis_automation.licensing         # noqa: F401
import arcgis_automation.jobs_store        # noqa: F401
import arcgis_automation.mcp_tools         # noqa: F401
import arcgis_automation.requirement_intake  # noqa: F401
import arcgis_automation.llm_client        # noqa: F401
