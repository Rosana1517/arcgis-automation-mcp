# OSS 元件登錄

| Component | Repo / source | Pinned version | License | Decision | Runtime | Native binaries | 商業／安全審查 | Replacement strategy |
|---|---|---|---|---|---|---|---|---|
| Python | CPython | 3.9.6（本輪） | PSF | REFERENCE | 主程序 | Python DLL | Windows portable 相容性待 package audit | 維持支援版本矩陣 |
| pytest | PyPI | 8.4.2（本輪） | MIT | ADOPT（dev） | 測試 | 無 | 不隨產品散佈 | 可替換測試 runner |
| MCP SDK | PyPI `mcp[cli]` | `>=1.9.4,<2`（未精確 pin） | 待確認 | WRAP | MCP server | 可能含 transitive binaries，未盤點 | 必須 pin、SBOM、license/CVE review 才可 release | MCP adapter interface |
| openpyxl | PyPI | `>=3.1,<4`（未精確 pin） | MIT | WRAP | 主程序/MCP | 無 | XLSX 處理用途；需固定版本 | table import adapter |
| Flask | 既有 workflow server import | 未於 root manifest 宣告 | BSD-3-Clause（待 lockfile 核對） | UNKNOWN | 開發 workflow API | 無 | 宣告與版本/授權待補 | HTTP workflow adapter |
| GDAL / PROJ / GEOS / GeoPandas / Shapely | 未採用 | — | — | DEFER | 不得注入 ArcMap/Pro worker | 高 DLL collision 風險 | 尚未完成 OSS-first 評估 | 若採用，獨立 process + project interface |
| MapLibre GL JS | 尚未採用 | — | BSD-3-Clause（候選，待核對） | DEFER | 未來 map renderer | WebView/renderer dependencies | 需完成 offline/Windows/redistribution POC | Map Visualization Adapter |

## 治理缺口

目前沒有 lockfile、SBOM、CVE inventory 或 native-binary inventory；因此任何 `ADOPT/WRAP` 均不可被視為 release-ready。對新通用能力，必須先完成 SPEC §46 的十項評估。

## 本機環境事實（2026-10-13 真機複核）

| 項目 | 事實 | 對產品的意義 |
|---|---|---|
| ArcMap | Desktop 10.4.1（BuildNumber 5686），`C:\Program Files (x86)\ArcGIS\Desktop10.4` | 第一實機目標已具備；三級授權皆 Available。 |
| ArcGIS Python | `C:\Python27\ArcGIS10.4\python.exe`（Python 2.7.14，32-bit） | Worker runtime；由 ArcGIS 授權擁有，**產品不得散佈或捆綁**；可攜打包不得假設客戶無此 runtime。 |
| ArcGIS Pro | 未安裝 | Pro adapter 無真機證據，維持 UNKNOWN/DEFER。 |
| 系統 Python | 3.9.6（`C:\Program Files\Python39`） | 主程序/測試 runtime；pytest 僅此環境可用。 |
| Managed Python 3.13 | 已安裝但無 pytest | 不得作為測試證據來源。 |
| Locale | `locale.getpreferredencoding()` = cp950 | 跨 runtime 傳輸必須明確 UTF-8（KF-013 教訓）。 |

## 版本控制與治理缺口（2026-10-13）

- 18 個 `src/arcgis_automation/*.py` 與 20+ `tests/*.py` 未被 git 追蹤（KF-008）——全部 v2.5 新模組在版本控制之外。
- lockfile / SBOM / CVE / native inventory 仍不存在（承接上文「治理缺口」）；MCP SDK 未精確 pin 的問題未變。
