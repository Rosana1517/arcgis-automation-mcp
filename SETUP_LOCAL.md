# SETUP_LOCAL — 本機落地前置清單

> 這份文件回答一個問題：**從 GitHub `git clone` 之後，一台機器還缺什麼才能把這套工具跑起來。**
> clone 下來的是**原始碼**；機密、授權、種子地圖、建置產物、以及整個 ArcGIS 執行環境
> 都**不在**版控（見 §6 對照表）。
>
> ⚠️ 這**不是**真機可用性保證。依 `PLATFORM_SUPPORT_MATRIX.md`，ArcMap 10.4.1 與 ArcGIS Pro
> 本輪皆為 `NOT_TESTED`；本文件只列「要備齊哪些東西」，不宣稱備齊後一定跑得動。
> 操作流程看 `快速開始.md`，方向看 `ROADMAP.md`。

---

## 1. 作業系統與執行環境（需自行安裝，非 pip 可得）

| 項目 | 需求 | 說明 |
|---|---|---|
| OS | **Windows** | ArcMap／ArcGIS Pro 皆 Windows 專屬（`ARCH.md` §2 單機 on-prem 定位）。 |
| 控制端 Python | **Python 3.9**（`C:\Program Files\Python39\python.exe`） | 跑主程序、CLI、網頁測控台橋接、測試。AGENTS.md 基準命令即用這支。 |
| Worker Python | **Python 2.7**（ArcMap 自帶，`C:\Python27\ArcGIS10.4\python.exe`） | 由 ArcMap 安裝提供，**不得散佈/捆綁**；Legacy bridge 以 subprocess 呼叫它。 |
| ArcGIS | **ArcMap Desktop 10.4.1 + 有效授權** | 真機操作 `.mxd` 必需。`polygon_to_point` 需 Advanced（ArcInfo）授權（見 `ARCH.md` §12）。 |
| （可選）QGIS | QGIS（可見模式／無 ArcGIS 授權時的引擎） | 網頁測控台的 QGIS 引擎用；純看運作可不裝 ArcGIS。 |
| （可選）ArcGIS Pro | — | Pro adapter 本輪無真機證據（`OSS_COMPONENTS.md`：Pro 未安裝）。 |

> 語系：開發機為**繁體中文 Windows（cp950）**。部分行為（主控台編碼、非 ASCII 路徑）與語系相關，
> 詳 `KNOWN_FAILURES.md`。

---

## 2. 取得程式

```bat
git clone https://github.com/Rosana1517/arcgis-automation-mcp.git
cd arcgis-automation-mcp
```

---

## 3. 安裝 Python 相依（控制端 Py3.9）

ArcPy 不經 pip（由 ArcGIS 安裝提供）。只裝 pip 可得的 extras 與 dev 工具：

```bat
"C:\Program Files\Python39\python.exe" -m pip install -e ".[excel,console]"
"C:\Program Files\Python39\python.exe" -m pip install -r requirements-dev.txt
```

- `excel` → openpyxl（屬性表／XY 表匯出 `.xlsx`）
- `console` → pywebview（網頁測控台原生視窗；缺了自動降級成系統瀏覽器）
- `requirements-dev.txt` → pytest／ruff／mypy／psutil／flask（pin 版本，CI 同款）
- **`mcp` extra 需 Python ≥3.10，裝不進 3.9**；`arcmap_mcp_server` 以 try/except 守衛、不強制。
  真要跑 MCP server，另建 Py3.10+ 環境裝 `.[mcp]`。

### 3.1 安裝 pre-commit 閘門（每個 clone 一次）

```bat
"C:\Program Files\Python39\python.exe" scripts\install_hooks.py
```

這支只設定本機 `.git/config` 的 `core.hooksPath=.githooks`，**不複製檔案**：
git 會直接執行版本控管內的 `.githooks/pre-commit`，它再委派給單一 gate
`scripts/precommit_gate.py`（ruff → mypy → pytest 安全電池，排除真機／GP／EXE marker）。
設定是本機狀態、不在版控，所以每台開發機都要跑一次；CI 不經 hook、直接呼叫 gate。

> commit 時請讓 Py3.9 排在 PATH 最前（見 `AGENTS.md`）：gate 的三個工具都綁
> `sys.executable -m`，跑 gate 的直譯器就是跑測試的直譯器（D-038）。

---

## 4. 必須自備的本機檔（都不在 git）

### 4.1 `.env`（LLM 與工作區設定）
複製 `.env.example` 成 `.env` 後填值。**注意兩個入口讀的設定不同**（詳見 `.env.example` 內的 A/B 段）：

- **A 段 `LLM_*`**（CLI／EXE／網頁測控台都讀）：`LLM_BASE_URL`、`LLM_API_KEY`、`LLM_MODEL`，可選 `LLM_AGENT`。
- **B 段**（只有 CLI／EXE 讀，網頁測控台刻意不讀）：`ARCGIS_WORKSPACE_ROOT`（預設拒絕，未設則專案操作 fail-closed）等。

> 搬到別台機器時**在該機器上自己建 `.env`**，不要複製開發機的 `.env`（內含明文金鑰）。

### 4.2 授權檔 `license.key`（＋簽發金鑰 `license-secret.key`）
- `license.key`：一行 64 位十六進位授權碼，針對**這台機器的機器碼**核發（流程見 `license.key.example`）。
- 核發流程：客戶機跑印出 `arcgis_automation.licensing.get_machine_id()` → 開發者 `generate_license_key(machine_id)` → 回填。
- 換機器要重新核發。

### 4.3 種子空白地圖 `blank_seed.mxd`
- 用 ArcMap `File > New`（空白範本）→ `File > Save As` 存到 `.env` 的 `ARCGIS_BLANK_MXD_SEED` 指定路徑。
- **程式無法生成 `.mxd`**；沒有它，所有真實任務停在「找不到種子檔案」。

---

## 5. 授權環境變數（放 OS 環境變數，**不要**寫進 `.env`）

`ARCGIS_LICENSE_REQUIRED` / `ARCGIS_LICENSE_PATH` / `ARCGIS_LICENSE_SECRET_PATH` 是安全閘門開關與金鑰路徑。
**網頁測控台（橋接）啟動時會明確拒絕 `.env` 裡的這三個鍵**——安全開關不得由產品內部檔案關掉，
只能由 OS 環境變數設定（CLI 端目前不擋，但同樣建議放 OS env）。

---

## 6. 哪些在 git、哪些要自備（快速對照）

| 類別 | 在 GitHub？ | 來源 |
|---|---|---|
| 所有原始碼、文件、CI、`gui-redesign/`、`arcmap_mcp_server/` | ✅ | `git clone` |
| `.env`（真金鑰） | ❌ | 複製 `.env.example` 自填 |
| `license.key` / `license-secret.key` | ❌ | 開發者核發 |
| `blank_seed.mxd` | ❌ | 用 ArcMap 另存 |
| `*.db`（jobs.db／runs.db）、`.tmp/`、log、preview | ❌ | 執行時自動產生 |
| `dist/`、`*.exe`、`build/` | ❌ | `build_exe.ps1`（Windows PyInstaller） |
| ArcMap 10.4.1 / Py2.7 / ArcGIS 授權 / QGIS | ❌ | 各自安裝（Esri 等） |

---

## 7. 啟動

| 入口 | 指令 | 備註 |
|---|---|---|
| **網頁測控台（正式介面）** | 雙擊 `gui-redesign\bridge\start_console.bat` | 完整功能；`http://localhost:8765/` |
| CLI | `"C:\Program Files\Python39\python.exe" real_flow_cli.py <project.mxd> --text "..."` | 給熟命令列者 |
| MCP server（AI client） | 用 `generate_mcp_config.py` 產出客戶自己的 `.mcp.json`（勿複製開發者的） | 需 Py3.10+ 裝 `.[mcp]` |

```bat
"C:\Program Files\Python39\python.exe" generate_mcp_config.py "C:\path\to\arcgis-automation-mcp" --output "C:\path\to\mcp.json"
```

> 原 tkinter 桌面入口已移除（D-ROADMAP-01）；`啟動 ArcGIS 自動化操控.bat` 現在會導向網頁測控台。

---

## 8. 跑測試

| 用途 | 指令 | 說明 |
|---|---|---|
| 狀態快照（安全電池） | `"C:\Program Files\Python39\python.exe" verify_status.py` | 排除真機／GP／EXE，不會卡死 |
| commit 前閘門 | `"C:\Program Files\Python39\python.exe" scripts\precommit_gate.py` | ruff → mypy → pytest（CI 同款單一 gate） |
| 真機 / EXE（需真機） | `pytest -m realmachine -q`、`pytest -m dist_smoke -q` | 需 ArcMap／GP／已建 EXE；會驅動真機，卡住是預期 |

> ⚠️ 不帶路徑的完整 `pytest` 會驅動真機、可能停在 900 秒逾時（見 `AGENTS.md`）。日常請用安全電池。
> 這個專案的測試綁 Windows（`winreg` 等），**非 Windows 環境（含 Linux 雲端 session）無法完整收集**——
> 完整驗證以 Windows CI（`.github/workflows/ci.yml`）或本機 Windows 為準。

---

## 9. 延伸閱讀

| 想知道 | 看 |
|---|---|
| 怎麼操作（第一次使用） | `快速開始.md` |
| 方向 / 里程碑 / 待決 | `ROADMAP.md` |
| 平台支援現況（真機證據等級） | `PLATFORM_SUPPORT_MATRIX.md`、`SUPPORTED_ENVIRONMENTS.md` |
| 架構決策 / 授權相依 | `ARCH.md` |
| 已知失敗 / 教訓 | `KNOWN_FAILURES.md` |
