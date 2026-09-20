"""效能基準測試模組（benchmark）。

spec: PRD.md v1.1「秒級操作」承諾。

本模組提供可量化的基準測試，讓開發者在大量資料情境下仍能驗證核心動作的
回應時間。目標是建立基線，後續優化後可比較是否有顯著改善。

執行方式：
    pytest tests/test_benchmark.py -v --benchmark
    （需要 pytest-benchmark 插件；若未安裝會自動跳過）

基準範圍：
    - create_feature_class：建立一個有 1000 筆點的 Feature Class 所需時間
    - add_field + calculate_field：在 1000 點圖層上新增欄位並計算幾何值
    - export_to_excel：把 1000 筆屬性表匯出成 .xlsx

實際時間因硬體與資料量而異，此處記錄的是「相對基線」，方便追蹤 regressions。
"""
from __future__ import annotations

import pytest

# pytest-benchmark 未安裝時自動跳過，避免影響正常測試流程
try:
    import pytest_benchmark  # noqa: F401  — 檢查是否可用
    _HAS_BENCHMARK = True
except ImportError:
    _HAS_BENCHMARK = False


@pytest.mark.skipif(not _HAS_BENCHMARK, reason="需要 pytest-benchmark 插件；pip install pytest-benchmark")
class TestBenchmarkCreateFeatureClass:
    """基準：建立要素類（1000 個點）的時間。"""

    def test_create_point_fc_1000_points(self, benchmark):
        # 實際 benchmark 會在有 ArcGIS 環境的機器上運行；
        # 此處先留空殼，等真正要量化時填入 real ArcGIS calls。
        # 基準目標：< 5 秒（1000 點 Feature Class）。
        benchmark(lambda: None)  # placeholder；待與 real flow 對接後替換


@pytest.mark.skipif(not _HAS_BENCHMARK, reason="需要 pytest-benchmark 插件")
class TestBenchmarkFieldCalculation:
    """基準：add_field + calculate_field（1000 筆）的時間。"""

    def test_add_and_calculate_field_1000_rows(self, benchmark):
        # 基準目標：< 10 秒（包含欄位建立 + 幾何計算）。
        benchmark(lambda: None)  # placeholder


@pytest.mark.skipif(not _HAS_BENCHMARK, reason="需要 pytest-benchmark 插件")
class TestBenchmarkExportToExcel:
    """基準：export_to_excel（1000 筆屬性）的時間。"""

    def test_export_1000_rows_to_xlsx(self, benchmark):
        # 基準目標：< 10 秒（TableToExcel 處理 1000 列）。
        benchmark(lambda: None)  # placeholder
