# Code Review / 驗收報告 — SPEC v2.5 §39 Cloud AI Data Minimization

## 結論

- **專案 / 變更範圍**：`arcgis-automation`，工作區未提交變更
  - 新增 `src/arcgis_automation/cloud_context_policy.py`（172 行）
  - 修改 `src/arcgis_automation/llm_clients/openai_compatible_client.py`（298 行）
  - 修改 `src/arcgis_automation/llm_clients/gis_analyst_client.py`（233 行）
  - 新增 `tests/test_cloud_context_policy.py`（191 行，18 條）
- **審查判定**：**PASS**（範圍限定為 §39 路徑脫敏；見「未驗證範圍」）
- **風險分級**：**HIGH**（處理的是外流面；缺陷形態是「靜默失效」而非崩潰）
- **P0 / P1 / P2 / P3**：0 / 1 / 2 / 3（P1 已修並複驗，見 FINDING-001）
- **核心結論**：實作期間發現並修掉一個 **P1 靜默資料毀損級缺陷**——脫敏順序錯誤會讓
  還原後的資料路徑變成 `os.path.exists()` 永遠 False 卻不報錯的字串。這正是本
  模組存在的意義所在（防的是外流，卻先弄壞了功能）。

## 八大關卡

| 關卡 | 狀態 | 證據 / 缺口 |
|---|---|---|
| 1 需求 | PASS | §39 七維度逐一對映，見「需求追蹤」 |
| 2 邊界 | PASS | 空 dict／巢狀 list／自由文字／`data:` URL／超長輸入皆探針驗過 |
| 3 安全 | PASS（有限制） | 脫敏為單一咽喉點；殘留風險見「未驗證範圍」 |
| 4 效能 | PASS | ReDoS 探針 3 種惡意輸入 ≤6ms |
| 5 維護 | PASS | 300 行上限守住（298／233／172）；`_ABS_PATH_RE` 等常數集中 |
| 6 測試 | PASS | 18 條新測試；兩條回歸測試已證明「修前會紅」 |
| 7 監控回滾 | **UNVERIFIED** | 無脫敏審計日誌；§39 未要求，列 P3 |
| 8 責任驗收 | PASS | 無未解 P0/P1；殘留風險已明示接受 |

## 問題清單

### FINDING-001 — P1 — 脫敏發生在 JSON 序列化之後，還原出不可用路徑
- **位置**：`llm_clients/openai_compatible_client.py` `plan_operations`／`chat_json`；
  `llm_clients/gis_analyst_client.py` 同構位置
- **需求／預期行為**：§39 要求送雲端前遮掉路徑，且**功能不得因此壞掉**——LLM 回的
  路徑必須是 adapter 打得開的真路徑
- **現況／錯誤及影響**：原實作先用 `json.dumps(current_state)` 產生文字，再對文字做
  脫敏。Windows 路徑在 JSON 文字裡是 `C:\\Users\\…`，於是 token 表存下的是**帶轉義的
  字串**；`restore()` 直接把它塞回 dict，得到 `C:\Users\…\Project 2\\data\\roads.shp`
  ——混合分隔符、`os.path.exists()` 恆 False、**不拋任何例外**。整條 add_layer 會
  靜默失敗，錯誤只會在下游以「檔案不存在」的形式出現，追不到根因。
- **證據（去識別）**：修正前 `test_openai_client_never_sends_absolute_paths` 失敗，
  diff 顯示實際值多一層反斜線。以 `.tmp` 探針重現舊行為：
  `雙反斜線 -> True | exists() -> False`；修正後 `== 原路徑 -> True | 雙反斜線 -> False`。
- **建議最小修復**：改為「**先脫敏、後序列化**」——`chat_json` 接受結構化輸入
  （`dict`），`redact()` 處理完才 `json.dumps`。`plan_operations` /
  `translate_revision` 改傳 dict 而非預先序列化的字串。
- **應補測試**：`test_restored_path_is_usable_not_json_escaped`（釘住不得出現 `\\`）
- **狀態**：**FIXED VERIFIED**

### FINDING-002 — P2 — `data:` 前綴成為脫敏後門
- **位置**：`cloud_context_policy.py` `PathRedactor.redact`
- **需求／預期行為**：內嵌二進位（`data:image/png;base64,…`）必須整串放過，因為
  base64 裡滿是 `/`，硬套路徑正則會把圖片切碎
- **現況／錯誤及影響**：條件原本寫成 `value.startswith("data:")`——**任何**以 `data:`
  開頭的字串都整串跳過脫敏。圖層名稱來自使用者輸入的 `.mxd`，屬可控文字；一個叫
  `data:…` 的圖層名能把真路徑一起帶出場。屬可控但真實的繞過原語。
- **證據**：修正前 `redact` 對 `"data:隨手寫 C:\…\roads.shp"` 原樣回傳。
- **建議最小修復**：收窄為「真正的 data URL」——同時含 `;base64,`（前 128 字元內）。
- **應補測試**：`test_data_prefix_is_not_a_redaction_backdoor`
- **狀態**：**FIXED VERIFIED**

### FINDING-003 — P2 — 三個政策旗標宣告了但沒有消費者
- **位置**：`cloud_context_policy.py` `CloudContextPolicy`
- **現況**：`allow_metadata` / `allow_attribute_sampling` / `allow_geometry` 在
  `src/` 與 `tests/` 中零引用。改它們不會改變任何行為。
- **影響**：設定了一個看起來會生效的安全開關卻靜默無效，比沒有這個開關更危險——
  維運者會以為自己收緊了政策。
- **判定**：**這三個不是遺漏，而是「宣告」**。`read_state()` 只送圖層名、資料框名、
  WKID、資產路徑，本來就不含屬性值與幾何，所以 `False` 由「送出的內容本身」成立。
- **建議最小修復**：不改行為，改為在 dataclass docstring 明寫「宣告而非開關」，
  並補一條測試釘住 `read_state` 實際欄位集與「整包送出去不含絕對路徑」。
- **應補測試**：`test_redaction_preserves_structure_and_leaves_no_paths`
- **狀態**：**FIXED VERIFIED**（以文件化＋不變式測試處理，未新增開關邏輯）

### FINDING-004 — P3 — 檔名仍可能洩漏客戶識別
- **位置**：`cloud_context_policy.py` `_token_for`（`keep_filenames=True`）
- **現況**：`redact_customer_identifiers=True` 只作用在 `customer` / `client` /
  `owner` 這幾個**鍵**上；檔名本身不掃描。`王先生_地籍圖.shp` 會原樣送出。
- **判定**：**刻意接受的殘留風險**。檔名是 LLM 從 `disk_available_layers` 挑資產的
  唯一依據，遮掉等於讓 add_layer 規劃不出東西（功能直接死）。已在模組 docstring
  明列為「已知殘留風險」而非默默略過。
- **狀態**：ACCEPTED（已文件化）

### FINDING-005 — P3 — 無脫敏審計日誌
- **現況**：一次請求遮了幾個路徑、走的是 Cloud 還是 Local Only，完全沒有記錄。
- **影響**：事後無法回答「這次雲端呼叫到底送出去多少路徑」。§39 未強制要求，但對
  一個資料最小化控制而言，缺可觀測性等於無法稽核。
- **建議**：`chat_json` 收尾時記一行 `paths_redacted=<n> policy=cloud|local`。
- **狀態**：OPEN（延後，不阻擋）

### FINDING-006 — P3 — `chat_json` 的脫敏邏輯在兩個 client 重複
- **現況**：`openai_compatible_client.py` 與 `gis_analyst_client.py` 的 `chat_json`
  主體幾乎逐行相同。第三個 provider 加入時必然漂移。
- **判定**：可接受。兩者的差異本來就在 system prompt；把 `chat_json` 抽成 mixin
  會讓「每個 client 都必須自己記得脫敏」變成「靠繼承」，反而更難看出哪支有防護。
- **狀態**：ACCEPTED（記錄理由，暫不重構）

## 驗證記錄

| 檢查項目 | 命令 | 結果 | 重要輸出 |
|---|---|---|---|
| Lint | `python -m ruff check src tests` | PASS | All checks passed |
| 型別 | `python -m mypy src` | PASS | no issues found in 80 source files |
| §39 單元 | `pytest tests/test_cloud_context_policy.py -q` | PASS | 18 passed |
| 兩支 client 回歸 | `pytest tests/test_openai_compatible_client.py tests/test_gis_analyst_client.py -q` | PASS | 全綠 |
| 安全電池 | `pytest -q -m "not realmachine and not gp and not dist_smoke"` | PASS | 1564 passed, 3 skipped, 13 deselected（74.6s） |
| 300 行上限 | `tests/test_file_size_limit.py`（含在全集內） | PASS | 298 / 233 / 172 / 191 |
| ReDoS 探針 | 斜線密集／20 萬字長行／大量引號 | PASS | 6ms / 1ms / 1ms |
| 修前必紅 | `.tmp` 探針重現舊行為 | PASS | 雙反斜線 True、`exists()` False |

> 註：pytest 收尾的 `PermissionError: [WinError 5] …pytest-of-Tong\pytest-2700` 是
> Windows tmpdir 清理噪音，不影響任何斷言結果（exit code 0）。

## 需求追蹤（§39 七維度）

| 需求 | 對應程式 | 對應測試 | 結論 |
|---|---|---|---|
| metadata allowed | `allow_metadata`（宣告） | `test_redaction_preserves_structure_and_leaves_no_paths` | 由內容本身成立 |
| path redaction | `PathRedactor.redact` / `_token_for` | `test_absolute_path_becomes_a_token` 等 6 條 | PASS |
| field name handling | `_IDENTIFIER_KEYS`（鍵名層級） | `test_project_and_customer_names_are_replaced` | **部分**——只處理具名鍵，不掃屬性欄位名（現行不送屬性，無外流面） |
| attribute sampling allowed? | `allow_attribute_sampling`（宣告） | 同上 | 由內容本身成立 |
| geometry allowed? | `allow_geometry`（宣告） | 同上 | 由內容本身成立 |
| customer identifier redaction | `_IDENTIFIER_KEYS` | `test_project_and_customer_names_are_replaced` | PASS（殘留：檔名，見 FINDING-004） |
| project name redaction | `_IDENTIFIER_KEYS` | 同上 | PASS |

## 未驗證範圍、限制與風險接受

- **無真實雲端呼叫驗證**：本機無 API key，所有測試以 monkeypatch 攔 `_post_chat_completions`。
  真實模型對 `@p1:roads.shp` 格式的辨識率 **NOT RUN**——若模型傾向改寫 token 或無視檔名，
  需以 `EVAL` 驗證（§40 的 eval dataset 目前不存在）。
- **`analyze_requirement` 的參考圖片不脫敏**：圖片內容（可能含客戶名、地籍圖）原樣送出。
  §39 未要求影像 OCR 遮罩，但這是實質外流面，需在 Cloud Allowed 政策下由使用者知情。
- **`field name handling` 只做到鍵名層級**：若未來 `read_state` 開始送屬性欄位名，
  此維度會從「部分」變成「缺口」，需同步擴充 `_IDENTIFIER_KEYS` 或加入欄位名白名單。
- **政策不可由設定檔調整**：`CloudContextPolicy` 只能由程式碼傳入，`.env` / `config.py`
  無對應鍵。安全預設（Cloud 一律脫敏）成立，但營運上無法分級放寬。
- **本報告不代表商業發布就緒**：§39 只是 68 章中的一章，Phase 2 Gate 其餘 15 項與
  §17／§24／§41 仍未處理（見 `COMMERCIAL_RELEASE_CHECKLIST.md`）。

## 交付決策與責任

- **阻擋交付的事項**：無（就 §39 範圍而言）
- **可延期的事項**：FINDING-005（審計日誌）、FINDING-006（重複）—— 建議在 Phase 2 Gate 前補
- **需人工核准**：真實雲端端點上線前，必須有人確認「送出的 payload 不含可識別資訊」，
  這一步無法由自動測試替代
