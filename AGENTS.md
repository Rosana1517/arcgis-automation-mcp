# ArcGIS 自動化專案 Agent 規範

## 執行原則

- 所有正式工作流必須先通過 `read_state`、預覽與人工確認，才能寫入 ArcMap 專案。
- 不得把 mock、文件或單元測試結果當成 ArcMap 真機成功。
- 預設禁止任意 ArcPy 程式碼；只有明確授權的測試環境可開啟 raw execution。
- 所有輸入與輸出路徑必須限制在工作區，禁止路徑穿越與未確認覆寫。
- agent 發現 blocker 時，工作流不得進入 `confirm_commit`。
- 每次 agent 執行必須留下規範 hash、角色、結果與阻擋原因。

## 必要角色

- `code_review`：檢查工作流結構、可維護性與錯誤處理。
- `security_audit`：檢查任意執行、路徑、覆寫與資料外洩風險。
- `data_quality_check`：檢查輸入資料、欄位、座標系統與輸出契約。
- `workflow_validation`：檢查 DAG、依賴、批次與失敗恢復。
- `test_generation`：產生邊界、錯誤與真機驗證案例。

## 證據等級

`real_machine` 高於 `integration`，`integration` 高於 `unit`，`unit` 高於 `mock`，`documentation` 不得單獨宣稱功能完成。
