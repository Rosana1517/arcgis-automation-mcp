# 工具相容性矩陣

| Tool | 現有定義 | ArcMap | Pro | 真機證據（本輪） | 風險／前置條件 | v2.5 狀態 |
|---|---|---|---|---|---|---|
| buffer | `tool_registry.py` | 宣告支援 | 宣告支援 | NOT_TESTED | input/output path、license、CRS、overwrite | Phase 1 first slice |
| clip | `tool_registry.py` | 宣告支援 | 宣告支援 | NOT_TESTED | input schema、output commit | DEFER |
| intersection | `tool_registry.py` | 宣告支援 | 宣告支援 | NOT_TESTED | topology、empty output policy | DEFER |
| add_layer | `tool_registry.py` | 宣告支援 | 宣告支援 | NOT_TESTED | data format、layer contract | DEFER |
| export_layout | `tool_registry.py` | 宣告支援 | 不支援 | NOT_TESTED | output path、layout availability | WRAP |

「宣告支援」不等於 compatibility PASS；需每工具完成 preflight、Golden Dataset 與 real-machine evidence。
