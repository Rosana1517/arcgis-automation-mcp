# 支援環境政策

| Label | 定義 |
|---|---|
| SUPPORTED | 已於指定版本、架構、工具與 context 完成真機回歸，且仍在支援週期。 |
| TESTED | 有限真機測試通過；不等於所有工具／資料類別皆支援。 |
| BEST_EFFORT | 可嘗試，但沒有完整測試或服務承諾。 |
| UNSUPPORTED | 已知不相容或超出產品範圍。 |
| END_OF_SUPPORT | 歷史支援已結束。 |
| NOT_TESTED | 無足夠證據；不能視為任何支援承諾。 |

本輪唯一可寫入的結論是：Windows Python 3.9 unit suite 有部分證據；ArcMap 10.4.1 與 ArcGIS Pro 均為本輪 `NOT_TESTED`。完整組合見 `PLATFORM_SUPPORT_MATRIX.md`。
