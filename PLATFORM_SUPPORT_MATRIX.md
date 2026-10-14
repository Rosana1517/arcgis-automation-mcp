# 平台支援矩陣

| OS | App runtime | ArcGIS product/runtime | 架構 | Python | Verification status | 證據 | 限制 |
|---|---|---|---|---|---|---|---|
| Windows（本輪開發機） | CPython 3.9.6 | 未在本輪 probe | 未確認 | 3.9.6 | TESTED（unit only） | 807 passed、3 skipped、1 failed | 非 ArcGIS 真機結果 |
| Windows | 主程序 + ArcMap worker | ArcMap Desktop 10.4.1 | 32-bit worker 預期 | 2.7 | NOT_TESTED（本輪） | 舊文件宣稱有歷史證據，需重驗 | 不得宣稱本輪 PASS |
| Windows | 主程序 + Pro worker | ArcGIS Pro | 未確認 | Pro-owned Python | NOT_TESTED | 僅 mock tests | 不得作生產承諾 |

Compatibility 為 hard gate；任何沒有 `real_machine` 證據的組合不是 SUPPORTED。
