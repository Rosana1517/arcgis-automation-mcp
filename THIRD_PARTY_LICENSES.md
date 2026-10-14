# 第三方授權清單（初稿）

| 元件 | 用途 | License | 狀態 |
|---|---|---|---|
| Python | 主程序 | PSF | 需依實際散佈版本附 notice |
| pytest | 開發測試 | MIT | 不隨產品散佈則僅 dev record |
| MCP SDK | MCP server | 待確認 | 需精確 pin、取得 upstream notice |
| openpyxl | workbook input | MIT | 需精確 pin、附 notice |
| Flask | workflow API | BSD-3-Clause（待核對） | 未在 root dependency manifest 宣告，需修正 |

這不是 release 版法律清單；release 前須產 SBOM 並逐一核對 license 文本、transitive dependencies 和 native binaries。
