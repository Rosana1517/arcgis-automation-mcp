# Golden GIS Dataset 規格

| Case | Input / condition | Expected | Current evidence |
|---|---|---|---|
| G-01 Buffer | valid feature input + meter distance | valid output with declared CRS | real_machine PASS（多次）：2026-10-12 中文路徑 Buffer 500m 真機成功（KF-013 驗證 run）；2026-10-15 `realmachine_buffer_orchestrator_acceptance.py` case1（ASCII 全鏈）/case2（中文根目錄）真機 PASS（rc=0）。正式 Golden Dataset 資產與 checksum 仍待建 |
| G-02 Intersect | overlapping inputs | valid output | **real_machine PASS** 2026-10-15：`tests/realmachine_core_tools_acceptance.py` case4（兩個真重疊多邊形 poly_a/poly_b → `arcpy.analysis.Intersect`）輸出 `intersection_out.shp` 落碟；case3 clip 亦 PASS |
| G-03 Valid empty | no intersection | tool-specific valid empty result | NOT_TESTED |
| G-04 Projection | different CRS | explicit transform or validation failure | NOT_TESTED |
| G-05 Invalid geometry | invalid feature | structured validation/error | unit only（fake ArcPy）；real_machine NOT_TESTED |
| G-06 Unicode | Chinese filename/path | UTF-8 protocol succeeds | **real_machine PASS** 2026-10-12：KF-013 修復後中文路徑事件鏈 ACCEPTED→STARTED→PROGRESS→RESULT→FINISHED(succeeded)、exit 0；unit 迴歸 `tests/test_worker_unicode_transport.py` 2/2 PASS |
| G-07 Long/UNC path | policy boundary | supported or explicit reject | NOT_TESTED |
| G-08 Read-only/existing output | write blocked / collision | no corruption, structured error | NOT_TESTED |
| G-09 Lock/crash/cancel | injected runtime failure | cleanup + recoverable run record | NOT_TESTED |

資料集、expected checksums、analysis CRS、display CRS 與 license provenance 必須同版管理；目前只存在零散 test assets，尚未是正式 Golden Dataset。

> 證據規則：`Current evidence` 欄只記錄已實際取得的證據（標注證據等級與日期）；其餘維持 `NOT_TESTED`，不得以「程式碼已存在」升級為通過（AGENTS.md 證據等級）。
