# -*- coding: utf-8 -*-
"""ArcMap MCP Server：讓 AI Agent 透過 MCP protocol 操控本機 ArcMap（.mxd）。

架構對齊 Sangwxx/ArcGIS-Pro-Bridge-MCP-Server 的 code-injection 模式，
但把 target ArcPy runtime 從 ArcGIS Pro Python（3.x）切到 ArcMap Python（2.7/3.x）；
工具集對齊現有 arcgis_automation 專案的 read_state / propose_change / confirm_commit API。

環境探測直接 import 共用 engine_router；ArcPy 腳本一律用 Python 2/3 相容語法撰寫。
"""
from __future__ import annotations

__version__ = "0.1.0"
