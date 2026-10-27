# 交給 Claude 的獨立檢驗 Prompt（2026-10-26）

> 複製「=== PROMPT 開始 ===」到「=== PROMPT 結束 ===」之間全部內容給 Claude。
> 需要有本機檔案讀取權限（Claude Code / Desktop），它要自己讀檔與跑指令。

---

=== PROMPT 開始 ===

你是獨立審查者。任務是**盡可能推翻**我的結論，不是背書。宣稱與實測不一致時，以實測為準。

## 先讀這三份（含全部宣稱與證據）

1. `C:\Users\Tong\Desktop\Project 2\ArcGIS自動化操控\deliverables\engineering-assurance\incident-gp-engine-hang-2026-10-26.md` ← 被審對象（含「🔁 獨立複驗」與「🖥️ EXE 全鏈驗收」兩節）
2. `...\deliverables\gstack\HANDOFF-gp-engine-hang-2026-10-26.md` ← 原始手交
3. 證據日誌：`...\scratchpad\verify_1215\`、`%TEMP%\e2e_accept_20261026\`（`run_e2e*.log`、`run_final.log`、`run_retry.log`）

## 環境陷阱（不遵守會得到假缺陷）

- `arcpy` 只在 `C:\Python27\ArcGIS10.4\python.exe`；用 Py3.9 會噴 `No module named 'arcpy'`，那是環境不是 bug
- 跑測試用 `"C:\Program Files\Python39\python.exe" -m pytest tests\ -q`（Py3.13 沒有 pytest）
- 日誌是 **cp950**：`iconv -f CP950 -t UTF-8 <log>` 後再讀
- EXE 新舊度護欄只看 mtime：`git checkout` 會讓它變紅（預期行為），正確處置是重建 EXE，不是 `touch`
- 護欄的閉包刻意含 `build_exe.ps1` 本身，改建置腳本也要重建

## 禁令

不改 `src/`、`tests/`、根目錄 `*.py`（只讀）；不執行提權 / `msiexec` / Repair；不用 `--no-verify`。

## 請優先獨立驗這三件

1. **修復是否承重**：自己做一次變異測試——跑 `tests\realmachine_kml_export_isolation_verify.py`（應 5/5），把 `arcpy_legacy_adapter.py` 的 `if change_spec.get("_preview_mode"):` 暫時改回 `and change_spec.get("_preview_output_path")`，重跑應見 `case4_adapter_layer_gap` FAIL 且 317 bytes 寫進 `gap_formal.kml`，再 `git checkout` 還原。若拆掉修復測試照樣過，就是我造假。
2. **缺陷 B 是不是真缺陷**（我判它 P1：預設預覽目錄 `~\.arcgis-automation\previews` 在工作區外，被 KF-023 邊界檢查拒掉產品自造的路徑，導致 buffer/clip/kml_export 等在預設配置下無法預覽）。請對照 `run_e2e3.log` 確認被拒路徑，並確認「所有真機腳本都自設 `ARCGIS_PREVIEW_DIR` 造成集體盲區」是否成立。
3. **「9 支未納入矩陣的真機腳本」口徑**：`tests/realmachine_*.py` 23 檔、矩陣引用 12 檔、差集 11 檔，我主張其中 2 檔無 `__main__`（純函式庫）故為 9 支。請自己重算。

## 輸出格式

1. 總體裁決（站得住 / 部分不成立 / 明顯錯誤）
2. 逐項核對表：每項 `成立 / 部分成立 / 不成立 / 無法驗證`＋你的實測證據
3. 我說錯或說太滿的地方（直接列）
4. 我漏掉的高風險問題
5. 缺陷 B 兩個修法哪個對（預設值改 `<ROOT>\.previews`＋啟動校驗 vs 把預覽目錄排除在邊界檢查外），或提第三種
6. 無法驗證的項目與原因

有疑就說疑，做不到就說做不到，不要用推測填空。

=== PROMPT 結束 ===
