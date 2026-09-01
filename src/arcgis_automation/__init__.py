"""arcgis_automation package.

Keep package initialisation side-effect free: ArcMap 10.x loads the legacy
adapter with Python 2.7, which must not import the Python 3-only orchestration
modules just because the package is imported.
"""
