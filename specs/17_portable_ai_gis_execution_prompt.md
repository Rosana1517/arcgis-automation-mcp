# Portable AI GIS 重構啟動 Prompt

請依本專案 `AGENTS.md` 與 `specs/17_portable_ai_gis_refactor_spec.md`，執行 Portable AI GIS 漸進式重構，從 S0 開始。

已確認決策：

- 以新架構為目標，依正確性、安全性、真機證據及維護成本擇優保留既有功能。
- ArcMap 10.4.1 為第一真機目標。
- 開發模型使用目前設定的 agnes；模型名稱與 endpoint 不硬編碼。
- 暫不加入 Ollama；ArcGIS Pro 保留擴充邊界，不宣稱真機支援。
- Gate 1 通過後才進入 AI 階段。

先讀取實際工作目錄、git 狀態、既有規格、架構文件與測試。現有未提交及未追蹤內容均須保留；不得 reset、清除或以舊 commit 取代目前工作目錄。先前 `CURRENT_ARCHITECTURE.md` 與 `MIGRATION_PLAN.md` 只是初步盤點，必須補足來源證據。

依 S0–S4 小步實作。每一步先說明修改範圍，完成後執行相關測試、更新進度與證據，再繼續下一步。遇到真正 blocker 才提出具體問題；不因一般實作選擇反覆詢問。

優先完成 `export_layout` 的新架構端到端流程，再擴充其他工具。保留既有 GUI、CLI、MCP，統一經 Application Service、Tool Registry、Adapter 與 Worker。優先處理預覽後自動提交、自動覆寫、跨 runtime 通訊及預覽資料隔離問題。

本指令授權程式修改、文件更新及不涉及正式 GIS 資料寫入的測試。正式 ArcMap 寫入仍必須先 `read_state`、驗證、預覽，再取得人工確認。準備好可審閱的測試副本、變更與輸出清單後才請求批准；本指令不等於所有未來寫入的批准。

不得使用任意 ArcPy raw execution、修改 ArcGIS Python 環境、未確認覆寫、推送遠端，或把密鑰／原始客戶資料送給模型。AI 不得產生或簽發自己的執行批准。

每階段執行 `code_review`、`security_audit`、`data_quality_check`、`workflow_validation`、`test_generation`，記錄規範 hash、角色、結果、證據等級與 blocker。真機證據與 unit／mock 證據分開；缺少真機條件就標記 `BLOCKED`。

若發現指定角色索引不存在，記錄缺失並依 `AGENTS.md` 中的五個角色職責完成審查，不宣稱已載入角色文件。

最終交付：

- 更新後的架構盤點與目標架構。
- S0–S4 遷移進度。
- `PHASE1_VALIDATION_REPORT.md`。
- Gate 1 通過後才產生 `PHASE2_AI_VALIDATION_REPORT.md`。
- 明確列出完成、未驗證與阻擋項目。
