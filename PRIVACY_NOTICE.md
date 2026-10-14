# 隱私告知（草案）

- 預設將 GIS dataset、欄位、屬性、檔名與使用者輸入視為敏感／不可信內容；它們不是 system instruction。
- Cloud AI 僅可傳送 `CloudContextPolicy` 許可的最小必要資料，並需 path、專案名與客戶識別碼遮罩。
- Local Only 模式必須通過 zero-unexpected-outbound-network test；目前未驗證，不能宣稱已符合。
- Diagnostic export 應分類 `SAFE`、`SENSITIVE`、`SECRET`、`DO_NOT_EXPORT`，且使用者可檢視後才匯出。
