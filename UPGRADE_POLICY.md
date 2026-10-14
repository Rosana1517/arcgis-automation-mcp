# 升級政策（草案）

- 永久授權不等於永久相容未來 Windows 或 ArcGIS 版本。
- Project、Run Store、Workflow 和 protocol 都採 versioned migration；breaking migration 必須先備份並可讀取 rollback metadata。
- 發行更新需含 manifest、hash、signature、`key_id`、compatibility 與 rollback metadata；key rotation/revocation 未實作前不可對外宣稱已支援。
- 離線更新必須與線上更新使用相同驗證鏈。
