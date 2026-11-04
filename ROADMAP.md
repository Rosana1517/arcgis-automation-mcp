# ROADMAP — 方向單一真相

> 本檔是**方向的唯一真相來源**。根目錄有 ~47 份 `.md`，方向與風險散落各處
> （例如 Python 2.7 EOL 風險同時出現在 `ARCH.md` 與 `PRD.md`），新接手者難以
> 一眼看出「現在在哪、下一步去哪」。本檔只收斂**方向、里程碑門檻、待決決策**，
> 細節一律指向既有文件，不複製內容、不重寫已有結論。
>
> 遵守 `AGENTS.md` 宣判衛生：本檔**不宣稱**任何未取證的狀態；所有「已完成 /
> 已驗證」一律以既有證據文件為準（見各里程碑的「證據」欄）。狀態快照以
> `verify_status.py` 當場生成為準，逾 24h 標 STALE（R4）。

---

## 1. 定位（鎖定，不因臨時建議更動）

來源：`ARCH.md` §2–§4。

- **形態**：Python 套件 + CLI/GUI + MCP stdio server。**本機單機、Windows 專屬、
  非網頁、非 SaaS、非多人協作**。
- **運行位置**：使用者自有 Windows 機器（已裝 ArcGIS Pro 或 ArcMap）。
- **資料流向趨勢**：**對外呼叫最小化**——雲端資料路徑 token 化（§39）、Ollama
  Local Only zero-outbound（§67）。
- **授權**：離線機器碼綁定，不維運後端。

> 這三點直接決定本專案**不採納**哪些外部方案，見 §5 非目標。

---

## 2. 現況（受限試點，非正式商用）

來源：`COMMERCIAL_READINESS_STATUS.md`（盤點日 2026-10-23）。

- **現在可交付**：付費受限試點——單機、客戶自有 ArcMap 10.4.1、開發商陪同部署。
- **現在不可交付／不可宣稱**：乾淨環境可安裝、EXE 已完成 ArcMap 真機全鏈、跨機器
  相容、程式碼簽章、SBOM/CVE 管理、正式商用成熟。

---

## 3. 里程碑

### M1 — 受限試點收尾（進行中）

目標：把 `COMMERCIAL_READINESS_STATUS.md` 的 P0 收尾、P1 推進到可試點驗收。

| 項目 | 狀態（以證據文件為準） | 解除條件 | 證據 / 追蹤 |
|---|---|---|---|
| 授權載體 / token fail-closed / 金鑰外洩指示移除 | 證據文件標為已完成（A1–A5） | — | `COMMERCIAL_READINESS_STATUS.md` |
| EXE 全鏈（含乾淨機驗收） | 部分；隔離機未做 | 第二台乾淨 Windows 完成安裝→handshake→全鏈 | 同上 P0/P1 |
| 適配器層預覽隔離缺口 | 未修 | `arcpy_legacy_adapter.py` 只依 action 判別重定向 | `specs/` |
| 非 ASCII 路徑輸出端 | 未驗證 | Py2.7 可用短徑/編碼方案後於中文工作區重跑真機 | KF-013 |

> M1 的「完成」只能由真機取證宣判（R1/R2），本 ROADMAP 不替它蓋章。

### M2 — 治理軌道（本輪啟動）

目標：補 `OSS_COMPONENTS.md` 自列缺口「無 lockfile / SBOM / CVE / native inventory」。
這條是**商用成熟度的硬門檻**，且全部只在 dev/CI 跑、不進產品，不違反 §1 定位。

| 項目 | 狀態 | 下一步 |
|---|---|---|
| CI（安全電池上雲） | ✅ `.github/workflows/ci.yml`（Windows/Py3.9）；ruff/mypy/pytest **全阻擋**（經 PR #1 CI run 取證綠後，由呼叫 `scripts/precommit_gate.py` 單一 gate 擔綱） | 視需要把 pip-audit 轉硬閘門 |
| CVE inventory | ✅ 本輪新增 `dependency-audit.yml`（pip-audit 先報不擋） | 盤點初次結果、分級、決定是否轉硬閘門 |
| SBOM | ✅ 本輪新增（CycloneDX artifact） | 納入交付物清單，供客戶稽核引用 |
| 相依更新 | ✅ 本輪新增 `.github/dependabot.yml` | 更新 PR 須過 CI 才合併 |
| lockfile / 精確 pin | 🔶 `requirements-dev.txt` 起步（dev 工具鏈） | 在開發機 Windows/Py3.9 `pip freeze` 對齊 ruff/mypy 版本；評估 pip-compile 產 runtime lock |
| native-binary inventory | ❌ 未開始 | 盤點 MCP SDK transitive binaries（`OSS_COMPONENTS.md` 治理缺口） |

### M3 — v2：放棄 ArcMap，改走 ArcGIS Pro / Python 3（最大結構性風險）

來源：`ARCH.md` §12、`PRD.md` §8.6。**這是目前唯一的存亡級風險，必須有明確里程碑，
不能只散在兩份文件的警告框裡。**

- **風險**：Python 2.7 已於 2020 EOL；ArcMap 10.x 綁 Py2.7。Esri 一旦停服/停維，
  Legacy 路徑**斷裂且無替代**。
- **觸發門檻（任一成立即啟動 M3）**：
  1. Esri 公告停止支援 ArcMap；或
  2. ArcMap 授權伺服器正式停服；或
  3. 試點客戶要求 ArcGIS Pro 支援。
- **遷移步驟**：取代 `_LEGACY_PYTHON_GLOBS` 的 Py2.7 路徑→改用 `arcgispro-py3`→
  刪除 `arcpy_legacy_*` adapter 與 bridge worker→所有 arcpy 呼叫走 Pro adapter。
- **前置缺口**：Pro adapter 目前**無真機證據**（`OSS_COMPONENTS.md`：Pro 未安裝，
  維持 UNKNOWN/DEFER）。啟動 M3 前必須先取得一台有 Pro 授權的真機。

---

## 4. 待決決策（需拍板）

### D-ROADMAP-01：GUI 二選一 — ✅ 已拍板（2026-11-03），文件先行完成

**決議**：以**網頁測控台為唯一正式介面**，tkinter 桌面入口標記**棄用（deprecated）**。
本輪採「文件先行、棄用標註」，**不移除碼**（`validate_packaging_manifest.py` 仍要求
`real_flow_gui.py` 存在、`dist_exe_smoke` 仍引用），移除留待下一輪另開工。

已落地的棄用標註：
- `real_flow_gui.py::main()`：啟動時發 `DeprecationWarning` + stderr 橫幅，視窗標題標註
  「已棄用 (DEPRECATED)」（非阻塞，不卡 `dist_exe_smoke` 無人值守啟動；未碰 `SmokeTestGUI`
  建構流程與 `test_gui_redlines` 八條紅線）。
- `啟動 ArcGIS 自動化操控.bat`：啟動前印棄用橫幅導向網頁測控台。
- `快速開始.md`：tkinter 列標〔已棄用〕，網頁測控台列為唯一建議入口。

**移除碼的前置條件（下一輪）**：`build_exe.ps1` 不再打包 tkinter 入口、
`validate_packaging_manifest.py` 的 `expected` 移除 `real_flow_gui.py`、`dist_exe_smoke`
相關引用清理、確認無客戶仍依賴桌面入口。

**現況**：並存兩套 GUI，維護成本雙倍，且 `快速開始.md` 自己寫明
「**選錯入口會讓你以為功能不見了**」：

| 入口 | 能力 |
|---|---|
| 網頁測控台（`gui-redesign/`，Flask bridge + `arcgis-console.html`） | **完整**：QGIS 引擎、預覽指紋 digest、風險分級、四字確認、範本 |
| 桌面視窗（根目錄 `gui_*.py` / `real_flow_gui*.py`，Tkinter） | **較少**：無 QGIS 引擎、無 digest、無風險分級、無四字確認 |

**建議**：以**網頁測控台為唯一正式產品介面**，Tkinter 入口標記 deprecated（文件先行、
碼後移除），理由：(a) 功能完整；(b) 已是 `快速開始.md` 的「建議入口」；(c) 已掛
`license_gate` 於 `http_api.main()` 唯一 choke point。
**此決策牽涉刪碼與對外介面定版，待拍板後另開工，不在本輪執行。**

> 設計系統紀律可借鏡 shadcn-ui 的 **token 化**（既有 `gui_theme.py`/`gui_style.py`
> 已有雛形），但**不引進 React/SaaS 技術棧**（違反 §1 非 SaaS 定位）。

---

## 5. 非目標（明確不做，並說明理由）

- **不做 SaaS / 多租戶 / 線上訂閱帳號**（open-saas 樣板不適用）——違反 §1「單機、
  離線授權、不做多人協作」。
- **不為了『用上 API』而納入 public-apis 類的公開雲端 API**（geocoding/basemap 等）
  ——會破壞 §1 的 zero-outbound 與資料最小化承諾，且可能把客戶 GIS 敏感資料送出。
  唯一可評估方向是**可離線 / 可自架**的服務，非公開雲端 API。
- **不做線上授權伺服器**（維持離線機器碼，見 `PRD.md`）。
- **不做多輪對話式追問澄清**（見 `PRD.md` §8）。

---

## 6. 文件地圖（索引，不複製內容）

| 想知道 | 看這份 |
|---|---|
| 架構決策 / 技術棧鎖定 | `ARCH.md` |
| 產品需求 / 使用者流程 | `PRD.md` |
| 商用成熟度 / 交付判定 | `COMMERCIAL_READINESS_STATUS.md`、`COMMERCIAL_RELEASE_CHECKLIST.md` |
| 當前代碼正確性狀態 | `STATUS_SNAPSHOT_*.md`（以 `verify_status.py` 生成為準） |
| OSS 元件 / 授權 / 治理缺口 | `OSS_COMPONENTS.md`、`THIRD_PARTY_LICENSES.md` |
| 已知失敗 / 教訓 | `KNOWN_FAILURES.md` |
| agent 執行規範 / 宣判衛生 | `AGENTS.md` |
| 規格切片 | `specs/` |
