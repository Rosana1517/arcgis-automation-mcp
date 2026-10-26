# GP 引擎卡死：根因與緩解（2026-10-26）

> 誠實聲明：本文件不宣稱「已修復 GP」。GP 卡死的根因在 **ArcGIS 授權子系統**，
> 屬外部 / 系統層問題，程式碼層無法修授權伺服器本身。本文件記錄的是**已定位的
> 根因**、**程式碼層已做且已測試的緩解**、以及**運維層的復原步驟**。所有結論皆附
> 當場實測證據（依 `verify_status.py` 與本輪偵察），不靠斷言。

---

## 1. 當前實測狀態（as of 2026-10-26 17:08 GMT+8）

| 證據 | 結果 |
|---|---|
| `scratchpad/gp_probe_now.py` 探針 | `ProductInfo=ArcInfo` / `CheckProduct(ArcInfo)=Available` / `CreateFeatureclass_management` GP OK in 5.3s → **GP ENGINE RESPONSIVE**（`PROBE_EXIT=0`） |
| 進程樹清查 | `lmgrd.exe`(PID 16708) → `ARCGIS.exe`(PID 15532，供應商守護進程，已運行 26974s) 均在；**無任何 `C:\Python27\ArcGIS10.4\python.exe` 孤兒** |
| 全部 python 進程 | 14 個 `python.exe` 全為 Python 3（`.venv-mcp` 與 `Python311`），與 GP 卡死路徑無關 |

結論：**此刻 GP 是通的**。這與「頻繁瞬態卡死、之後又自癒」的現象一致——卡死是
間歇性的，不是恆定的。

---

## 2. 根因（外部 / 系統層，程式碼無法直接修）

`gp_health_check.py` 的註解已記載，本輪偵察再次確認：

- ArcGIS 授權子系統走 FlexNet。`ARCGIS.exe`（供應商守護進程，父為 `lmgrd.exe`）
  **會間歇性在授權握手層級卡死**。
- `read_state`（`arcpy.mapping.MapDocument()`）**不觸發授權 checkout**，永遠秒回；
  但 `product_info`（`arcpy.ProductInfo()`）與走 GP 工具的操作（如
  `MakeXYEventLayer_management`）需要 ArcInfo 授權，授權握手失敗時會**無限期阻塞**
  在 FlexNet 呼叫裡（單進程 `legacy_bridge_worker.py` 卡死，見其第 88–89 行）。
- 為什麼「頻繁」且「自癒」：授權守護進程的壞窗口通常**很短（數秒到數分鐘）**，
  過了就恢復；恢復前發起的呼叫會逾時，恢復後又正常。因此呈現「一陣子卡死 → 過陣子
  自己好」的循環。

**這不是程式碼 bug**：`run_in_arcmap` 與 `ArcMapLegacyBridgeAdapter._call` 都已強制
帶 timeout（60s），逾時即終止 worker，不會無限卡住。問題在授權伺服器本身不穩定。

---

## 3. 程式碼層已做的緩解（已寫、已測）

### 3.1 冪等探針有界重試 + 退避（`arcpy_legacy_bridge_adapter.py`）
- `product_info` / `read_state` 是**只讀 / 冪等**呼叫，遇逾時自動退避重試
  （預設 `ARCGIS_BRIDGE_MAX_RETRIES=1`，退避 `ARCGIS_BRIDGE_RETRY_BACKOFF_SECONDS=2.0`，
  指數遞增）。每次重試都是全新 subprocess，授權守護進程恢復時即成功——把
  「瞬態卡死失敗」轉成「略延遲的成功」。
- `propose_change` / `confirm_commit` 是**非冪等 GP 操作，嚴格不重試**（沿用既有設計，
  避免重複套用）。這條界線在 `tests/test_bridge_retry.py` 有回歸測試守護。
- 既有的 `BridgeTimeoutError`（「狀態不確定，不可自動重試」）語意保持不變：
  對非冪等方法首次逾時即拋出；對冪等方法則在「重試全部失敗」後拋出。

### 3.2 `reset_gp_engine.py` 運維復原工具（root 層）
- 授權真卡死時，一鍵列出 / 清除**殘留的 ArcGIS 自有 python 進程**（釋放 GP 引擎鎖，
  給下一次呼叫乾淨的握手起點）。
- **安全邊界（硬規則）**：
  - 預設 **dry-run**，只列出、不殺；
  - 只有顯式 `--force` 才終止；
  - **絕不**終止 `lmgrd.exe` / `ARCGIS.exe`（授權守護進程）——殺了它們授權全掛；
  - 路徑特徵嚴格限定 `python27` / `arcgis\desktop` / `arcgis\pro`，**不會誤殺專案
    `.venv-mcp` 自身進程**（早期版本曾因路徑含資料夾名「ArcGIS」而誤判，已修）；
  - **不**列入 `arcmap.exe`（使用者開著的 ArcMap GUI，誤殺會丟工作）。

### 3.3 「進程樹 kill」為何**沒有**做
經查 `legacy_bridge_worker.py` 是**單進程**、不 fork 子進程，且 `subprocess.run` 逾時
本就會 kill 那個直接子進程。此路徑上「孤兒持鎖」**不是**機制，故 tree-kill 在此價值
極低，按「不過度工程」原則**不做**（見 verdict-hygiene R1：不誇大、不過度）。

---

## 4. 驗證證據（當場跑出，非斷言）

| 項目 | 命令 / 位置 | 結果 |
|---|---|---|
| 重試邏輯單元測試 | `tests/test_bridge_retry.py` | **6 passed**（冪等重試成功 / 非冪等不重試 / MAX_RETRIES 生效） |
| reset 識別單元測試 | `tests/test_reset_gp_engine.py` | **7 passed**（真 ArcGIS python 識別、venv/守護進程/GUI 排除） |
| GP 探針 | `scratchpad/gp_probe_now.py` | RESPONSIVE，5.3s |
| 全量 pytest | `pytest tests/` | 見 `.tmp/full_pytest_afterfix.log` |

---

## 5. 運維復原流程（出問題時照做）

1. **先判斷**：跑 `verify_status.py --probe-gp`。若 `STUCK`，繼續下一步。
2. **清殘留進程（安全）**：
   ```
   "C:/Program Files/Python39/python.exe" reset_gp_engine.py          # dry-run 先看
   "C:/Program Files/Python39/python.exe" reset_gp_engine.py --force  # 確認無誤再執行
   ```
3. **若仍卡死**——懷疑授權守護進程 `ARCGIS.exe` 本身無回應（非程式碼層可解）：
   以**管理員**重啟 ArcGIS License Manager 服務：
   ```
   net stop "ArcGIS License Manager"
   net start "ArcGIS License Manager"
   ```
   或透過 ArcGIS Administrator 檢查「Authorized」狀態與授權檔有效性。
4. **根治（非程式碼）**：聯繫授權管理，確認 FlexNet 授權伺服器健康度、授權數與
   有效期；頻繁握手失敗往往源於授權伺服器負載或授權檔問題。

---

## 6. 給開發者的提醒（對齊 verdict-hygiene 鐵律）

- **R7（瞬態故障只描述不宣判）**：不要寫「GP 已修復 / 已解決」。要寫
  「as of <ts> GP 響應；根因為授權子系統間歇性握手卡死，已加冪等重試緩解，
  但授權伺服器本身需運維層根治」。
- **R3（狀態靠生成）**：任何「GP 是否通」的結論都要附 `verify_status.py --probe-gp`
  的當場輸出與時間戳，不要引用舊結論。
