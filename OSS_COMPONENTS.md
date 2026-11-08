# OSS 元件登錄

| Component | Repo / source | Pinned version | License | Decision | Runtime | Native binaries | 商業／安全審查 | Replacement strategy |
|---|---|---|---|---|---|---|---|---|
| Python | CPython | 3.9.6（本輪） | PSF | REFERENCE | 主程序 | Python DLL | Windows portable 相容性待 package audit | 維持支援版本矩陣 |
| pytest | PyPI | 8.4.2（本輪） | MIT | ADOPT（dev） | 測試 | 無 | 不隨產品散佈 | 可替換測試 runner |
| MCP SDK | PyPI `mcp[cli]` | `>=1.9.4,<2`；精確 pin `1.30.0` 見 `arcmap_mcp_server/requirements.lock` | **MIT（已實證，見下節取證）** | WRAP | MCP server | **已盤點：59 個 native 檔／5 個 wheel**（見下節） | SDK 本體 license 已結案；transitive 的 **license metadata** 已盤點（48 dist／0 缺，見 D-040），但逐一 LICENSE 本文／SPDX 正規化／相容性審查仍 `UNVERIFIED`；SBOM／CVE 已由 `dependency-audit.yml` 覆蓋 | MCP adapter interface |
| openpyxl | PyPI | `>=3.1,<4`（未精確 pin） | MIT | WRAP | 主程序/MCP | 無 | XLSX 處理用途；需固定版本 | table import adapter |
| Flask | 根目錄 `workflow_server.py`／`workflow_server_run_api.py` import | `pyproject.toml` 的 `dev` extra 已宣告；精確 pin `3.1.3`（`requirements-dev.txt`） | **BSD-3-Clause（2026-11-08 由 wheel METADATA `License-Expression` 取證）** | ADOPT（dev，不隨產品散佈） | 開發 workflow API | 無 | 宣告已補；授權已取證，見下節 D-040 | HTTP workflow adapter |
| psutil | 根目錄 `reset_gp_engine.py` import | `pyproject.toml` 的 `dev` extra 已宣告；精確 pin `7.2.2`（`requirements-dev.txt`） | **BSD-3-Clause（2026-11-08 由 wheel METADATA `License` 取證）** | ADOPT（dev／維運，不隨產品散佈） | GP 引擎重置工具 | 無 | 宣告已補；授權已取證，見下節 D-040 | process 管理 adapter |
| GDAL / PROJ / GEOS / GeoPandas / Shapely | 未採用 | — | — | DEFER | 不得注入 ArcMap/Pro worker | 高 DLL collision 風險 | 尚未完成 OSS-first 評估 | 若採用，獨立 process + project interface |
| MapLibre GL JS | 尚未採用 | — | BSD-3-Clause（候選，待核對） | DEFER | 未來 map renderer | WebView/renderer dependencies | 需完成 offline/Windows/redistribution POC | Map Visualization Adapter |

## 治理缺口（2026-11-05 更新）

| 原缺口 | 現況 | 證據／位置 |
|---|---|---|
| lockfile | ✅ 已補，**本機 Windows 產出**（非雲端跨平台解析） | `requirements.lock`（Py3.9，`excel`+`console`）、`arcmap_mcp_server/requirements.lock`（**以 Py3.13 pip-compile 產出**，Py3.13 venv 的稽核快照，`mcp[cli]`+`openpyxl`）。⚠️ 本機實際 `.venv-mcp` 是 **Py3.11.9**（`pyvenv.cfg` → Python311），與該 lock 的 Py3.13 基準不同；該 venv 只用來做 license 盤點，不代表 Py3.13 lock 環境已驗證 |
| CI lockfile | ✅ **已接入 ci.yml 並經當期 CI run 取證** | `requirements-ci.lock`（Py3.9，`excel` + `requirements-dev.txt` pins，本機 Windows pip-compile）；2026-11-06 `ci.yml` 的 lint-fast／safe-battery 已改為 `-r requirements-ci.lock`，safe-battery 另 `pip install -e . --no-deps`；CI run `42228098878`（headSha `4c7fb2a`）兩 job 全綠，log 逐字可證（見下節 R2 三件套）；head `06b293b` 的 PR #18 為 5 條 checks 全 `SUCCESS`（含 `pip-audit + SBOM`）；2026-11-07 #18 已以 merge commit 併入 main（`f5d32d7`），main `d2ede03` 的 push CI `42336129970`／audit `42336129987` 皆 `success` |
| SBOM | ✅ 已補 | `.github/workflows/dependency-audit.yml` 的 CycloneDX artifact |
| CVE inventory | ✅ 已補 | 同 workflow 的 pip-audit **硬閘門**；2026-11-05 23:39 +0800 本機對 dev pins 實跑 `pip-audit -r requirements-dev.txt --ignore-vuln PYSEC-2026-1845` →「No known vulnerabilities found, 2 ignored」(exit 0) |
| native-binary inventory | ✅ 已補 | 下節（MCP SDK transitive，59 檔） |

⚠️ **仍有未結案項**（2026-11-06 更新）：

1. **lockfile 已接入 CI 安裝並經當期 run 取證，但仍有殘留風險**：2026-11-06
   `ci.yml` 兩個 job 已改為 `pip install -r requirements-ci.lock`（safe-battery 另
   `pip install -e . --no-deps`）。`dependency-audit.yml` **刻意不跟著改**：它在
   Py3.12 裝 `.[excel,mcp]` 才能把 mcp 這條相依納進 CVE／SBOM；換成 ci lock
   （不含 mcp）會掉這條覆蓋。`verify_status.py` 的本機 R2 三件套見 ROADMAP
   「lockfile 接入 CI 的取證」（2026-11-06 21:38:27，0 failed／1560 passed／
   4 skipped／9 deselected，`test_optional_extras.py` 9 passed）；當期 CI run
   `42228098878` 兩 job 全綠（1558 passed／6 skipped／9 deselected，平台多 skip
   2、總數同 1564），audit `42228343676` 以 `workflow_dispatch` 在同 headSha
   補跑成功。**仍不得據此宣稱 release-ready（R8）**：pip-audit 掃「已安裝環境」
   而非 lock 檔；`4c7fb2a` 當下 audit 只以 `workflow_dispatch` 補跑、不掛
   checks，但 head `06b293b` 的 push 已觸發 `pull_request` 事件，PR #18
   5 條 checks 全綠含 audit（時點差異，詳下節）；`requirements-dev.txt` 仍被
   `dependency-audit.yml` 直接安裝且是產出 ci lock 的輸入，兩處 pin 改版必須
   同步，否則會漂移。**2026-11-07 該風險已具體爆發**：Dependabot 開 #19
   `mypy 1.19.1 → 1.20.2`，5 條 checks 全 pass，但 CI log 逐字是
   `Collecting mypy==1.19.1 (from -r requirements-ci.lock (line 48))`——
   PR 改 `requirements-dev.txt`、CI 吃 `requirements-ci.lock`，lock 沒同步，
   安全電池根本沒裝到 1.20.2。**這是假綠燈，不得當成升級已驗證（R8）**。
   **2026-11-07 已處置（D-036）**：#19 關閉但不合併，並加
   `tests/test_dev_pin_lock_consistency.py` 一致性護欄（紅綠皆經負向驗證，
   R2 三件套見 `DECISIONS.md` D-036 附錄）；刻意不放大 dependabot ignore，
   避免 M3 升基準後連合理升級一起擋。
2. **MCP SDK 本體 license 已結案（MIT）**；transitive 的 license **metadata**
   已於 2026-11-08 盤點（48 個 dist／0 缺，見下節 D-040），但這**不等於**
   逐一核對 LICENSE 本文、SPDX 正規化或散佈相容性審查，該層仍 `UNVERIFIED`。
   且盤點環境是本機 `.venv-mcp`（Py3.11.9），**不是** Py3.13 lock 環境。
3. **pytest 8.4.2 的記名 CVE 豁免（`PYSEC-2026-1845`）在 Py3.9 下無法靠升級移除**：
   fix 9.0.3 與所有 9.x 都要求 Py≥3.10，須待 M3 升 Python 基準後再處理。

因此 `ADOPT/WRAP` 仍不可被視為 release-ready。對新通用能力，必須先完成
SPEC §46 的十項評估。

## Transitive license metadata 盤點（D-040，2026-11-08）

**用途**：把「transitive wheel 授權完全未知」降為「有可生成證據的 metadata
宣告清單」，並明確畫出仍 `UNVERIFIED` 的邊界。**不是** release gate。

| R2 三件套 | 內容 |
|---|---|
| 取證時間 | 2026-11-08 12:55:30 +0800 |
| 取證命令 | `PYTHONIOENCODING=utf-8 .venv-mcp/Scripts/python.exe - <<'PY' ...`（讀 `importlib.metadata.distributions()` 的 `License`／`License-Expression`／`Classifier: License`）；另 `"/c/Program Files/Python39/python.exe" -c ...` 取 Flask／psutil 的 METADATA |
| 原始輸出 | `.tmp/d040_transitive_licenses.txt`（54 行，48 個 distribution 逐列）；Flask `3.1.3 License='' License-Expression='BSD-3-Clause'`；psutil `7.2.2 License='BSD-3-Clause' License-Expression=''` |

盤點結果：`.venv-mcp`（**Py3.11.9**）共 **48 個 distribution，48 個有 license
metadata，0 個缺**。主要為 MIT／BSD-3-Clause／Apache-2.0；少數為 `MPL-2.0`
（certifi）、`PSF`（pywin32）、`PSF-2.0`（typing_extensions）、`ISC License`
（shellingham）、`MIT-0`（cffi）、`Apache-2.0 OR BSD-3-Clause`（cryptography）。

⚠️ **覆蓋邊界（R8，不得擴大宣判）**：
- 這只讀 wheel 的 METADATA **宣告文字**；部分值是 classifier 的自然語言
  （如 `BSD License`／`MIT License`），尚未正規化為 SPDX ID，也未核對
  `License-File` 本文與實際散佈條款。
- `.venv-mcp` 是 Py3.11.9，而 `arcmap_mcp_server/requirements.lock` 是以
  **Py3.13** pip-compile 產出；兩者環境不同，此清單**不代表** Py3.13 lock
  環境已驗證，也**不代表** CI 的 Py3.12 `.[excel,mcp]` 安裝樹與之逐項相同。
- 商業散佈相容性、copyleft 義務（MPL-2.0／Apache-2.0 NOTICE）與
  「不隨產品散佈」的 dev 邊界，仍需獨立法務／合規 review → `UNVERIFIED`。
- SBOM／CVE 由 `dependency-audit.yml` 覆蓋，但 **pip-audit 掃已安裝環境、
  不掃 lock 檔本身**；此盤點也不改變該邊界。

**原始輸出逐字**（本機副本 `.tmp/d040_transitive_licenses.txt`，54 行；可由上表
命令重新生成）：

```
TOTAL DISTRIBUTIONS = 48
WITH LICENSE METADATA = 48
MISSING = 0
------------------------------------------------------------------------------
annotated-doc                0.0.5          MIT
annotated-types              0.8.0          MIT
anyio                        4.15.1         MIT
arcmap-mcp-server            0.1.0          MIT
attrs                        26.1.0         MIT
certifi                      2026.7.22      MPL-2.0
cffi                         2.1.1          MIT-0
click                        8.5.0          BSD-3-Clause
colorama                     0.4.6          BSD License
cryptography                 50.0.2         Apache-2.0 OR BSD-3-Clause
et_xmlfile                   2.0.0          MIT
h11                          0.16.0         MIT
httpcore                     1.0.9          BSD-3-Clause
httpcore2                    2.13.1         BSD-3-Clause
httpx                        0.28.1         BSD-3-Clause
httpx-sse                    0.4.3          MIT
httpx2                       2.13.1         BSD-3-Clause
idna                         3.20           BSD-3-Clause
jsonschema                   4.26.0         MIT
jsonschema-specifications    2025.9.1       MIT
markdown-it-py               4.2.0          MIT License
mcp                          1.30.0         MIT
mcp-types                    2.3.0          MIT
mdurl                        0.1.2          MIT License
openpyxl                     3.1.5          MIT
opentelemetry-api            1.45.0         Apache-2.0
pip                          24.0           MIT
pycparser                    3.0            BSD-3-Clause
pydantic                     2.13.5         MIT
pydantic-settings            2.15.0         MIT
pydantic_core                2.46.5         MIT
Pygments                     2.21.0         BSD-2-Clause
PyJWT                        2.15.1         MIT
python-dotenv                1.2.4          BSD-3-Clause
python-multipart             0.0.32         Apache-2.0
pywin32                      312            PSF
referencing                  0.37.0         MIT
rich                         15.0.0         MIT
rpds-py                      2026.6.3       MIT
setuptools                   65.5.0         MIT License
shellingham                  1.5.4          ISC License
sse-starlette                3.5.0          BSD-3-Clause
starlette                    1.7.0          BSD-3-Clause
truststore                   0.10.4         MIT
typer                        0.27.2         MIT
typing-inspection            0.4.4          MIT
typing_extensions            4.16.0         PSF-2.0
uvicorn                      0.54.0         BSD-3-Clause
------------------------------------------------------------------------------
MISSING LIST: (none)
```

## CI lockfile 取證（2026-11-06）

| R2 三件套 | 內容 |
|---|---|
| 取證時間 | `2026-11-06 20:15:57 +0800` |
| 取證命令 | `"C:\Program Files\Python39\python.exe" -m piptools compile --extra=excel --output-file=requirements-ci.lock pyproject.toml requirements-dev.txt`；另以 `pip install --dry-run --no-deps -r requirements-ci.lock` 驗證 Py3.9 win_amd64 wheel 可解析 |
| 原始輸出 | 產出 **26 個 pin**（含 `pytest==8.4.2`／`ruff==0.15.21`／`mypy==1.19.1`／`flask==3.1.3`／`psutil==7.2.2`／`openpyxl==3.1.5`；**不含 `mcp`**）；dry-run exit 0，`Would install MarkupSafe-3.0.4 … librt-0.16.0 …` |

邊界：本檔**只含相依、不含專案本體**，CI 若改用仍須另外 `pip install -e .`；
transitive pin 取自產生當下的 PyPI 解析，可能與開發機已裝版本不同（例：`librt`
解析為 0.16.0、開發機為 0.13.0，兩者都滿足 mypy 的 `>=0.6.2`）。2026-11-06
`ci.yml` 安裝指令已切換並補上 `pip install -e . --no-deps`，但**切換本身不等於
CI run 已驗綠**；此節（20:15 取證）只證明 lock 可產出與可解析，CI 是否安裝成功
另由下一節的當期 run 結案。

## 當期 CI run 取證（2026-11-06 21:45–21:48 +0800，R2 三件套）

| R2 三件套 | 內容 |
|---|---|
| 取證時間 | CI `42228098878`（`push`）21:45:39 → 21:48:38 +0800；Dependency Audit `42228343676`（`workflow_dispatch`）21:47:29 → 21:48:11 +0800；兩者 `headSha` 皆 `4c7fb2a2516197fa697750dc7396d2c9a394d3a9`（＝當時 HEAD＝遠端 head） |
| 取證命令 | `gh run view 42228098878 --log`／`gh run view 42228343676 --log`／`gh run view <id> --json headSha,event,conclusion,jobs`／`gh pr view 18 --json baseRefName,mergeable,statusCheckRollup` |
| 原始輸出 | 兩 job 皆 `python -m pip install -r requirements-ci.lock`（safe-battery 另 `pip install -e . --no-deps`）；`All checks passed!`／`Success: no issues found in 91 source files`／`1558 passed, 6 skipped, 9 deselected in 70.08s`／`== pre-commit gate: ALL GREEN ==`；audit `No known vulnerabilities found, 2 ignored`＋`Finished uploading artifact content to blob storage!`。逐字摘錄與 log 路徑見 `ROADMAP.md`「當期 CI run 的 R2 三件套」 |

邊界（R1／R7）：CI 與本機 pytest 數字不同（CI 多 skip 2、總數同 1564），
不是一致也不是失敗；**此節為 `4c7fb2a` 的時點取證**——當下 audit 只以
`workflow_dispatch` 補跑、不在 PR checks 上，retarget 到 `main` 這個動作本身
不觸發它。但之後任一 push 會對 open PR 觸發 `pull_request` 同步事件：head
`06b293b` 實測產生 `pull_request` 的 CI `42235772260` 與 Dependency Audit
`42235772438`，PR #18 `gh pr checks` 為 5 條全 pass（含 `pip-audit + SBOM`），
故「audit 不掛 checks」不是永久結論。pip-audit 掃 Py3.12 的「已安裝環境」
而非 `requirements-ci.lock` 檔。結案範圍僅「lock 真的被 CI 消費、兩 job 驗綠、
CVE／SBOM 閘門通過」，**不含**「lock 已被稽核」「真機已驗收」；
合併前逐次 commit 的最新 checks 以 PR #18 為準；2026-11-07 合併後改以 main 的 push run `42336129970`／`42336129987` 為準（皆 `success`），本表不追蹤。

## 三份 lockfile 的定位與不合併理由（2026-11-06）

| 檔案 | 誰在用 | Python 基準 | 產出指令 | pin 數 |
|---|---|---|---|---|
| `requirements-ci.lock` | `ci.yml` 的 lint-fast + safe-battery（**唯一被安裝流程消費**） | 3.9 / Windows 解析；CI 跑 3.9 與 3.12 | `pip-compile --extra=excel --output-file=requirements-ci.lock pyproject.toml requirements-dev.txt` | 26 |
| `requirements.lock` | 無安裝流程；runtime（excel + console）稽核快照 | 3.9 / Windows | `pip-compile --extra=console --extra=excel --output-file=requirements.lock pyproject.toml` | 10 |
| `arcmap_mcp_server/requirements.lock` | 無安裝流程；MCP server 稽核快照 | 3.13 / Windows | `pip-compile --output-file=arcmap_mcp_server/requirements.lock arcmap_mcp_server/pyproject.toml` | 38 |

**1A 之後能否只留一份？結論：不能，維持三份。** 機械盤點（非目測）的 R2 三件套：

- 取證時間：`2026-11-06 21:34:07 +0800`
- 取證命令：對兩份 Py3.9 lock 各跑
  `grep -E '^[A-Za-z0-9_.-]+==' <lock> | cut -d= -f1 | tr 'A-Z' 'a-z' | sort`，
  再以 `comm -23` / `comm -13` / `comm -12` / `wc -l` 比較套件集合。
- 原始輸出：ci 特有 **23**（`blinker,click,colorama,exceptiongroup,flask,importlib-metadata,iniconfig,itsdangerous,jinja2,librt,markupsafe,mypy,mypy-extensions,packaging,pathspec,pluggy,psutil,pygments,pytest,ruff,tomli,werkzeug,zipp`）；runtime 特有 **7**（`bottle,cffi,clr-loader,proxy-tools,pycparser,pythonnet,pywebview`）；共有 **3**（`et-xmlfile,openpyxl,typing-extensions`）；`26 /tmp/ci_pkgs.txt`、`10 /tmp/runtime_pkgs.txt`、`36 total`。加註後重算 pin 數 `26 / 10 / 38`，兩份 Py3.9 lock 的 `pip install --dry-run --no-deps -r` 皆 exit 0。

兩者差異**不只是 `--extra=excel`**：ci lock 多了 `requirements-dev.txt` 這個輸入
（23 個 dev 工具與 transitive），卻少了 `--extra=console`（7 個原生視窗相依）。
強行合成一份只有兩種做法，都有代價：①砍掉 `console` → 交付環境的
`pywebview`／`pythonnet` pin 消失；②把 `console` + `dev` 塞進同一份 → CI 得在
Py3.9 裝原生視窗相依，而 `dependency-audit.yml` 在 Py3.12 還要另外裝 mcp，
等於又回到兩份真相。Py3.13 那份基準不同，更不可能合併。故維持三份，改用檔頭
「誰在用／Python 幾版／由哪條 pip-compile 指令產出」消除命名誤導。

**1A 的「lock 是否含 `.[excel]` 全部 transitive」查核**（R2 三件套）：

- 取證時間：`2026-11-06 21:36:27 +0800`
- 取證命令：讀 `openpyxl-3.1.5` wheel 的 METADATA `Requires-Dist`，再對照
  `requirements-ci.lock` 與 `pyproject.toml` 的 `excel = ["openpyxl"]`。
- 原始輸出：`Name: openpyxl`／`Version: 3.1.5`／`Requires-Dist: et-xmlfile`；
  lock 內 `et-xmlfile==2.0.0`（第 27 行）、`openpyxl==3.1.5`（第 52 行）。
  → `.[excel]` 的唯一 transitive 已在 lock 內，覆蓋完整。

⚠️ **殘留風險（部分已加護欄）**：CI 的版本真相已移到
`requirements-ci.lock`，但 `requirements-dev.txt` 仍被 `dependency-audit.yml`
直接安裝、且是產出 ci lock 的輸入；改 pin 時必須同步兩處。
**「宣告不一致」已由 `tests/test_dev_pin_lock_consistency.py` 機械把關**
（2026-11-07 D-036），但該護欄只比對文字宣告，**不證明 CI 真的裝到新版、
不證明該版本在 Py3.9 可裝**。
`dependency-audit.yml` 的 `paths` 未含 lock 檔，pip-audit 掃的是「已安裝環境」
而非 lock 本身，**audit 綠燈不等於 lock 已被稽核**；這兩項仍屬未結案。

**覆蓋邊界（2026-11-07，D-037）**：`tests/test_runtime_lock_freshness.py` 為
`requirements.lock`／`arcmap_mcp_server/requirements.lock` 各補一條頂層 pin ↔
來源宣告的純文字保鮮護欄；**本類護欄只比對頂層 pin 文字，不涵蓋 transitive**
（transitive 那層由 dependabot + `dependency-audit.yml` 的 pip-audit 守）。
它不證明 lock 可安裝、不證明 pip-audit 掃過 lock 檔本身；取證三件套見
`DECISIONS.md` D-037 附錄與該護欄的 commit message。

## MCP SDK license 取證（2026-11-06）

| R2 三件套 | 內容 |
|---|---|
| 取證時間 | `2026-11-06 20:09:08 +0800`（2026-11-05 另由 wheel METADATA 與 PyPI JSON 交叉確認） |
| 取證命令 | `grep -E "^(Name\|Version\|License\|Classifier: License)" .venv-mcp/Lib/site-packages/mcp-1.30.0.dist-info/METADATA` |
| 原始輸出 | `Name: mcp`／`Version: 1.30.0`／`License: MIT`／`License-File: LICENSE`／`Classifier: License :: OSI Approved :: MIT License` |

結論：**MCP SDK 1.30.0 本體為 MIT**（三處一致：本機 `.venv-mcp` dist-info、
下載的 wheel METADATA、PyPI JSON）。此結論**只覆蓋 SDK 本體**；下節 38 個
transitive wheel 的授權仍需逐一 review，不得據此擴大宣判。

## Native binary inventory — MCP SDK transitive（2026-11-05 實測）

取證（R2 三件套）：

- 時間：`2026-11-05 23:26:57 +0800`
- 命令：
  ```
  python -m pip download --only-binary=:all: --platform win_amd64 \
      --python-version 313 --implementation cp --abi cp313 \
      -d .tmp/mcp_wheels "mcp[cli]>=1.9.4,<2"
  ```
  再以 Python `zipfile` 逐一列舉每個 wheel 內的 `.pyd` / `.dll` / `.so` / `.dylib`。
- 原始結果：**38 個 wheel、59 個 native 檔，集中於 5 個 wheel**；其餘 33 個為純 Python（`py3-none-any`）。

| Wheel | Native 檔數 | 代表檔案 | 性質 |
|---|---|---|---|
| `cffi-2.1.1-cp313-cp313-win_amd64` | 1 | `_cffi_backend.cp313-win_amd64.pyd` | C extension |
| `cryptography-50.0.2-cp311-abi3-win_amd64` | 1 | `cryptography/hazmat/bindings/_rust.pyd` | Rust extension |
| `pydantic_core-2.50.4-cp313-cp313-win_amd64` | 1 | `pydantic_core/_pydantic_core.cp313-win_amd64.pyd` | Rust extension |
| `rpds_py-2026.9.1-cp313-cp313-win_amd64` | 1 | `rpds/rpds.cp313-win_amd64.pyd` | Rust extension |
| `pywin32-312-cp313-cp313-win_amd64` | 55 | `pywin32_system32/pythoncom313.dll`、`win32/win32api.pyd`、`win32comext/shell/shell.pyd` | Win32/COM extensions + DLL |

`pywin32` 的 55 個檔分布：`win32/` 34、`win32comext/` 14、`pythonwin/` 4、`pywin32_system32/` 2、`isapi/` 1（由上述 `zipfile` 列舉結果直接計數，與下方 59 行清單一致）。

**風險備註**：ArcMap worker 是 **Py2.7 32-bit**，上列全是 **Py3.13 win_amd64**，兩者不可混用；
現行設計以獨立 subprocess 隔離（`worker_protocol.py`），不相撞。但 EXE 打包若不慎把
pywin32 收進 `_MEIPASS`，可能與 ArcGIS 自帶 DLL 衝突——見 `build_exe.ps1` 的
`--add-data` 白名單紀律（`tests/test_build_exe_data_coverage.py` 機械把關）。

<details>
<summary>完整 59 檔清單（wheel | 檔名）</summary>

```
cffi-2.1.1-cp313-cp313-win_amd64.whl | _cffi_backend.cp313-win_amd64.pyd
cryptography-50.0.2-cp311-abi3-win_amd64.whl | cryptography/hazmat/bindings/_rust.pyd
pydantic_core-2.50.4-cp313-cp313-win_amd64.whl | pydantic_core/_pydantic_core.cp313-win_amd64.pyd
pywin32-312-cp313-cp313-win_amd64.whl | isapi/PyISAPI_loader.dll
pywin32-312-cp313-cp313-win_amd64.whl | pythonwin/dde.pyd
pywin32-312-cp313-cp313-win_amd64.whl | pythonwin/scintilla.dll
pywin32-312-cp313-cp313-win_amd64.whl | pythonwin/win32ui.pyd
pywin32-312-cp313-cp313-win_amd64.whl | pythonwin/win32uiole.pyd
pywin32-312-cp313-cp313-win_amd64.whl | pywin32_system32/pythoncom313.dll
pywin32-312-cp313-cp313-win_amd64.whl | pywin32_system32/pywintypes313.dll
pywin32-312-cp313-cp313-win_amd64.whl | win32/_win32sysloader.pyd
pywin32-312-cp313-cp313-win_amd64.whl | win32/_winxptheme.pyd
pywin32-312-cp313-cp313-win_amd64.whl | win32/mmapfile.pyd
pywin32-312-cp313-cp313-win_amd64.whl | win32/odbc.pyd
pywin32-312-cp313-cp313-win_amd64.whl | win32/perfmon.pyd
pywin32-312-cp313-cp313-win_amd64.whl | win32/perfmondata.dll
pywin32-312-cp313-cp313-win_amd64.whl | win32/servicemanager.pyd
pywin32-312-cp313-cp313-win_amd64.whl | win32/timer.pyd
pywin32-312-cp313-cp313-win_amd64.whl | win32/win32api.pyd
pywin32-312-cp313-cp313-win_amd64.whl | win32/win32clipboard.pyd
pywin32-312-cp313-cp313-win_amd64.whl | win32/win32console.pyd
pywin32-312-cp313-cp313-win_amd64.whl | win32/win32cred.pyd
pywin32-312-cp313-cp313-win_amd64.whl | win32/win32crypt.pyd
pywin32-312-cp313-cp313-win_amd64.whl | win32/win32event.pyd
pywin32-312-cp313-cp313-win_amd64.whl | win32/win32evtlog.pyd
pywin32-312-cp313-cp313-win_amd64.whl | win32/win32file.pyd
pywin32-312-cp313-cp313-win_amd64.whl | win32/win32gui.pyd
pywin32-312-cp313-cp313-win_amd64.whl | win32/win32help.pyd
pywin32-312-cp313-cp313-win_amd64.whl | win32/win32inet.pyd
pywin32-312-cp313-cp313-win_amd64.whl | win32/win32job.pyd
pywin32-312-cp313-cp313-win_amd64.whl | win32/win32lz.pyd
pywin32-312-cp313-cp313-win_amd64.whl | win32/win32net.pyd
pywin32-312-cp313-cp313-win_amd64.whl | win32/win32pdh.pyd
pywin32-312-cp313-cp313-win_amd64.whl | win32/win32pipe.pyd
pywin32-312-cp313-cp313-win_amd64.whl | win32/win32print.pyd
pywin32-312-cp313-cp313-win_amd64.whl | win32/win32process.pyd
pywin32-312-cp313-cp313-win_amd64.whl | win32/win32profile.pyd
pywin32-312-cp313-cp313-win_amd64.whl | win32/win32ras.pyd
pywin32-312-cp313-cp313-win_amd64.whl | win32/win32security.pyd
pywin32-312-cp313-cp313-win_amd64.whl | win32/win32service.pyd
pywin32-312-cp313-cp313-win_amd64.whl | win32/win32trace.pyd
pywin32-312-cp313-cp313-win_amd64.whl | win32/win32transaction.pyd
pywin32-312-cp313-cp313-win_amd64.whl | win32/win32ts.pyd
pywin32-312-cp313-cp313-win_amd64.whl | win32/win32wnet.pyd
pywin32-312-cp313-cp313-win_amd64.whl | win32comext/adsi/adsi.pyd
pywin32-312-cp313-cp313-win_amd64.whl | win32comext/authorization/authorization.pyd
pywin32-312-cp313-cp313-win_amd64.whl | win32comext/axcontrol/axcontrol.pyd
pywin32-312-cp313-cp313-win_amd64.whl | win32comext/axdebug/axdebug.pyd
pywin32-312-cp313-cp313-win_amd64.whl | win32comext/axscript/axscript.pyd
pywin32-312-cp313-cp313-win_amd64.whl | win32comext/bits/bits.pyd
pywin32-312-cp313-cp313-win_amd64.whl | win32comext/directsound/directsound.pyd
pywin32-312-cp313-cp313-win_amd64.whl | win32comext/ifilter/ifilter.pyd
pywin32-312-cp313-cp313-win_amd64.whl | win32comext/internet/internet.pyd
pywin32-312-cp313-cp313-win_amd64.whl | win32comext/mapi/exchange.pyd
pywin32-312-cp313-cp313-win_amd64.whl | win32comext/mapi/mapi.pyd
pywin32-312-cp313-cp313-win_amd64.whl | win32comext/propsys/propsys.pyd
pywin32-312-cp313-cp313-win_amd64.whl | win32comext/shell/shell.pyd
pywin32-312-cp313-cp313-win_amd64.whl | win32comext/taskscheduler/taskscheduler.pyd
rpds_py-2026.9.1-cp313-cp313-win_amd64.whl | rpds/rpds.cp313-win_amd64.pyd
```

</details>

## 本機環境事實（2026-10-13 真機複核）

| 項目 | 事實 | 對產品的意義 |
|---|---|---|
| ArcMap | Desktop 10.4.1（BuildNumber 5686），`C:\Program Files (x86)\ArcGIS\Desktop10.4` | 第一實機目標已具備；三級授權皆 Available。 |
| ArcGIS Python | `C:\Python27\ArcGIS10.4\python.exe`（Python 2.7.14，32-bit） | Worker runtime；由 ArcGIS 授權擁有，**產品不得散佈或捆綁**；可攜打包不得假設客戶無此 runtime。 |
| ArcGIS Pro | 未安裝 | Pro adapter 無真機證據，維持 UNKNOWN/DEFER。 |
| 系統 Python | 3.9.6（`C:\Program Files\Python39`） | 主程序/測試 runtime；pytest 僅此環境可用。 |
| Managed Python 3.13 | 已安裝但無 pytest | 不得作為測試證據來源。 |
| Locale | `locale.getpreferredencoding()` = cp950 | 跨 runtime 傳輸必須明確 UTF-8（KF-013 教訓）。 |

## 版本控制與治理缺口（2026-10-13，歷史紀錄）

- 18 個 `src/arcgis_automation/*.py` 與 20+ `tests/*.py` 未被 git 追蹤（KF-008）——全部 v2.5 新模組在版本控制之外。
- lockfile / SBOM / CVE / native inventory 仍不存在（承接上文「治理缺口」）；MCP SDK 未精確 pin 的問題未變。
  - **2026-11-05 註**：此行已過時。四項缺口現況見上方「治理缺口（2026-11-05 更新）」；
    本段保留作有日期的歷史紀錄，不改寫。
