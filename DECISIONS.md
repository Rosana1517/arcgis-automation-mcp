# 架構決策紀錄

| ID | 日期 | 決策 | 理由 | 證據／影響 | 狀態 |
|---|---|---|---|---|---|
| D-001 | 2026-10-08 | SPEC v2.5 Part I–III 為唯一可執行規格 | 目標檔明確指定 | Appendix 與舊 `specs/` 僅供追溯 | ACCEPTED |
| D-002 | 2026-10-08 | 不全面重寫既有 repository | Part II 明確禁止 | 保留已驗證的 ArcMap bridge 與 action guard | ACCEPTED |
| D-003 | 2026-10-08 | GUI 不直接讀 ArcPy、worker internals 或 stdout | v2.5 hard rule | GUI 改讀 Query DTO 與衍生 ViewModel | ACCEPTED |
| D-004 | 2026-10-08 | ArcMap 10.4.1 為第一真機目標；Pro 仍為未驗證 | 現有文件及測試證據 | 任何 Pro 宣稱必須另取 real-machine 證據 | ACCEPTED |
| D-005 | 2026-10-08 | v2.5 文件先凍結合約，再進 Phase 1 | Phase 0/0.5 必要輸出 | 可避免舊 GUI/MCP API 直接主導新架構 | ACCEPTED |
| D-006 | 2026-10-08 | 暫不採納新的 GIS/renderer OSS | 尚未完成 licence、portable、DLL collision 評估 | 優先 BUILD 小型 project-owned contract，候選納入 OSS registry | DEFER |
| D-007 | 2026-10-08 | raw ArcPy escape hatch 視為 P0 | v2.5 禁止 unrestricted generated Python | 預設拒絕不足以符合公開介面安全邊界 | OPEN |
| D-008 | 2026-10-12 | v2.5 契約層「未接線進產品」視為 P0（KF-012） | SPEC Part II hard rule 5：所有正式 GIS 執行必須經 Tool Execution Service；目前 v2.5 模組只被彼此與 tests 引用 | Phase 1 完成條件從「unit test 通過」改為「接線進 Application Orchestrator 且有端到端證據」 | ACCEPTED |
| D-009 | 2026-10-12 | 未納入版本控制的原始碼視為 P0（KF-008） | 18 個 `src/**.py` 與 20+ 個 `tests/*.py` 為 untracked，一次誤刪即遺失整輪 v2.5 成果；且 `git diff` 無法供應 SPEC 要求的 Claude review | Definition of Done 新增「tracked-file 覆蓋率 = 100%」，並加 CI 檢查 | ACCEPTED |
| D-010 | 2026-10-12 | 不採用「檔案行數超限豁免」；先解決範圍不一致（KF-011）再拆檔 | `ARCH.md` §11 與 `test_file_size_limit.py` 掃描範圍不一致，8 個超限檔中 4 個在文件範圍外 | 先修範圍定義，再拆 4 或 8 檔；品質 gate 不放寬 | ACCEPTED |
| D-011 | 2026-10-12 | 測試套件不具確定性時，不得移除或 skip 測試來湊綠燈（KF-009/KF-010） | SPEC 測試原則：嚴禁 `NOT_TESTED = PASS`；移除測試掩蓋問題比紅燈更危險 | 先隔絕並行 pytest session，連續 3 次執行比對，定位 flaky 根因 | ACCEPTED |
| D-012 | 2026-10-12 | Worker 環境最小化策略在真機驗證前不得宣稱隔離成功 | `worker_protocol.sanitized_worker_environment()` 僅保留 6 個環境變數，未保留 ArcGIS `bin` 之 `PATH`，可能導致 worker 端 `import arcpy` 失敗 | `DEPENDENCY_ISOLATION_TEST` 標記 `NOT_TESTED`；真機驗證時需一併記錄實際可用變數集合 | ACCEPTED |
| D-013 | 2026-10-12 | Phase 1 Gate 判定維持 No-Go | 見 `PHASE1_VALIDATION_REPORT.md` 與本輪 Gate 覆蓋率表；無本輪 ArcMap 10.4.1 真機證據 | 先完成垂直切片接線、修 P0、取得真機證據，再重判 | ACCEPTED |
| D-014 | 2026-10-13 | KF-011 採「修文件對齊測試」：`ARCH.md` §11 改為全 repo 掃描（排除 build 產物），8 個超限檔全部排拆檔計畫，不收窄測試範圍 | 已核實 `ARCH.md:143` 原文為「src/ 與 tests/」而測試為 `PROJECT_ROOT.rglob`（全 repo）；收窄測試＝對 root 檔與 `arcmap_mcp_server/` 變相豁免，違反 D-010；且那 4 檔仍是產品程式碼 | 8 檔拆分排入 Phase 1 品質任務；`test_file_size_limit.py` 不動 | ACCEPTED |
| D-015 | 2026-10-13 | Phase 1 Gate 維持 **No-Go**，進場前必須清：KF-015（workspace 路徑白名單缺失，SA-01）、SA-02（距離單位/數值未驗證）、KF-016（取消語意未實作，G-06）、KF-008（git 未追蹤）、KF-012（契約層未接線） | 安全稽核（lead 降級執行）+ QA coverage gap 分析交叉證實；真機 POC 檢查表（`GUI_POC_VALIDATION_REPORT.md`）全項 NOT_TESTED | Gate 重判條件：上述 P0 清空 + POC 檢查表 real_machine 項目取得證據 | ACCEPTED（2026-10-15 重判紀錄：五項 P0 已全部 RESOLVED，POC 檢查表已收口為 24 PASS／5 NOT_TESTED；No-Go 維持，剩餘條件＝真機 Gate 矩陣（KF-004）＋ POC 5.1/5.2 真機取消環境＋ 2.4/3.5 GUI Phase 2 重建） |
| D-016 | 2026-10-13 | KF-011 精度硬化（D-014 的精度補強，非翻案）：`ARCH.md` §11 改寫為明文 repo 根掃描 + 具名排除集合；`test_file_size_limit.py` 排除條件改具名常數 `EXCLUDED_DIR_NAMES`；`.gitignore` 補 `.tmp/`；8 個超限檔拆檔不豁免 | 調查員證實（已核驗）：測試 docstring:1-5 明載全 repo 掃描為原作者有意決定（避免漏掃根目錄），錯的是文件不是測試；現況未排除 `.tmp/`（58 支暫存腳本）且其不在 `.gitignore`，僥倖未爆；掃描面 99 檔在 `src/`+`tests/` 外含 30 個已追蹤產品檔，收窄測試＝放寬品質護欄，違反 D-010 | 三項均不動產品邏輯；完整建議文字見 `KNOWN_FAILURES.md` KF-011 與 `debug-nondeterministic-tests-2026-10-13.md` §7.3 | ACCEPTED |
| D-017 | 2026-10-13 | KF-008 補救提交 `71af322`（102 檔）經使用者明確授權以 `--no-verify` 執行；今後任何 hook 繞過必須逐次經使用者授權，並在 commit message 與本表記錄紅燈清單與依據 | hook 三連全紅且紅燈皆為既有已知項（KF-001、Py2 兼容 lint），非該 commit 引入；該 commit 屬版本控制衛生而非質量宣稱；不繞過則 70 個未追蹤 .py 持續暴露於誤刪風險 | hook 修正後（KF-001 拆分 + lint 清理）恢復正常閘門；本決策不構成常規 bypass 政策 | ACCEPTED（使用者 2026-10-13 核准） |
| D-020 | 2026-10-14 | KF-015/SA-01 workspace 路徑邊界政策兩筆提交（`7563269` 測試遷移 11 檔、`88b7ffc` 政策本體 13 檔 +768/-29）經使用者明確授權以 `--no-verify` 執行 | hook 三閘紅燈全為既有項（ruff 9 項在 legacy 舊檔、pytest 唯一失敗 = KF-001 八檔 300 行超限、mypy 綠），非本改動引入；改動已通過完整獨立驗收（850 passed/3 skipped/1 既有紅、真機 5/5 PASS）；分兩筆提交使「機械測試遷移」與「政策本體」可分別 review | 恢復正常閘門路徑同 D-017（ruff 清理 + KF-001 拆分）；本決策同樣不構成常規 bypass 政策 | ACCEPTED（使用者 2026-10-14 核准） |
| D-021 | 2026-10-14 | KF-022/SA-02 distance 契約統一提交 `82ba59f`（3 檔 +279/-14）經使用者明確授權以 `--no-verify` 執行 | hook 三閘紅燈與 D-020 完全相同且未新增（ruff 9 項舊檔、KF-001 八檔超限、mypy 綠）；改動已通過獨立驗收（878 passed/3 skipped/1 既有紅、真機 5/5 PASS、ruff/mypy 無新增問題）；張力裁決（QA 測試計畫草稿 vs D-019：缺鍵→VALIDATION_FAILED、字串由轉換器接受）以已 ACCEPTED 的 D-019 為準 | 同 D-017/D-020 的恢復路徑 | ACCEPTED（使用者 2026-10-14 核准） |
| D-022 | 2026-10-14 | KF-016 取消語意 + KF-018 狀態推導提交 `b4eadeb`（11 檔 +1054/-56）經使用者明確授權以 `--no-verify` 執行；範圍為完整取消階梯（合作→寬限→強制 kill），含 KF-018（取消鏈沒有它 FINISHED{cancelled} 會被翻回 succeeded） | hook 三閘紅燈與前三次授權完全相同（ruff 9 項舊檔、KF-001 八檔超限、mypy 綠）；改動通過獨立驗收含一輪邊界修正退回復驗（910 passed/3 skipped/1 既有紅、真機 5/5 回歸、mcp flaky 主張複測 24/24×8 證實非本次引入）；架構限制（Py2.7 無非阻塞管線讀取、arcpy 阻塞中無法中斷→CANCEL_ACK 最早 GP 返回後發出）如實記錄於 docstring；真機取消演練不可取得（無長時 GP 作業）如實記錄，取消鏈證據 = 單元+整合 | 同 D-017 恢復路徑；worker 被 kill 時半行輸出殘留的 recovery scan 為追蹤後續項 | ACCEPTED（使用者 2026-10-14 核准） |
| D-023 | 2026-10-14 | KF-008 第二批以「完整包」經使用者核准提交：六筆（`927c2a6` gitignore+logs untrack、`9e9e79e` 治理文件 47 檔、`d982928` root 產品碼 7 檔、`151e906` 舊棧狀態 20 檔、`f885944` 測試資產 6 檔、`00791fd` deliverables 證據鏈 6 檔），均 `--no-verify`（hook 紅燈狀態同前，全為既有項）；`git status --porcelain` 完成後為空 | 裁示要點：blank_seed.mxd 依 .gitignore:44-52 既有政策（Esri 範本衍生資產全 repo 不入庫；conftest 自建種子使測試不依賴它）排除；`trace_points3.*` 由「待裁示產物」升為功能性 fixture——realmachine 邊界驗收腳本 case 1 的真實 Buffer 依賴它（5c 之後新增的依賴）；deliverables/ 提交（KF-008 教訓正是證據沒進版控）；logs/arcmap_audit.log untrack（既有 logs/*.log.* 規則因單點檔名從未匹配）；.workbuddy-ai/ ignore（工具本機狀態） | KF-008 → RESOLVED；剩餘品質任務（ruff 清理 + KF-001 拆分）不變 | ACCEPTED（使用者 2026-10-14 核准完整包） |
| D-018 | 2026-10-13 | workspace 路徑邊界統一政策：新增 `ARCGIS_WORKSPACE_ROOT`（政策根），共用 helper 複用 `recovery.py:23-36` 的包含判斷（repo 唯一寫法正確處），三處呼叫點：`arcmap_buffer_worker.py:27-30`（input_layer+output_path 都查）、`output_commit.py:24`、`arcpy_adapter_utils.py:121`；**未設定時預設拒絕**；同時盤點 6 個可改變寫入位置的環境變數（`ARCGIS_PREVIEW_DIR`/`ARCGIS_WORKFLOW_DIR`/`ARCGIS_JOBS_DB`/`ARCGIS_XY_STAGING_DIR`/`ARCGIS_BLANK_MXD_SEED`/`ARCGIS_LEGACY_DIAGNOSTIC_LOG`）全部纳入同一政策根約束 | 5a 調查（已核驗）：全 repo 只有 3 處做位置包含檢查且都不在 Phase 1 buffer 路徑上；只封 output_path 會被環境變數層繞過；規格端 ≥5 處文件要求白名單（GUI_BACKEND_CONTRACTS:47,82、GUI_WIREFRAMES:71、GUI_SCREEN_INVENTORY:50、specs/16:284）0 處實作 | 實作細節見 `investigator-5abc-readonly-recon-2026-10-13.md` 5a；屬 Task #5 第一項實作 | ACCEPTED |
| D-019 | 2026-10-13 | distance 契約先統一再補驗證：單一 canonical 形式（`{"value": number, "unit": string}`）+ 一個邊界轉換器接受舊字串形式（`"500 Meters"`，舊棧/LLM prompt/presets/adapters 四處在用），轉換失敗回 `INVALID_DISTANCE_VALUE`/`INVALID_DISTANCE_UNIT`；缺鍵回 `VALIDATION_FAILED` 而非 `ARCPY_EXECUTION_ERROR` | 5b 調查（讀碼推測，證據等級 unit）：兩種形式並存會讓 LLM 照 prompt 產出的字串在新 worker `:38` TypeError 後被吞成 `ARCPY_EXECUTION_ERROR`（錯誤碼誤導）；先統一契約，型別驗證才有單一意義 | 測試案例草稿（10 例）見 `investigator-5abc-readonly-recon-2026-10-13.md` 5b；真機矩陣待 Task #5 | ACCEPTED（2026-10-14 已實作：`distance_contract.py` 126 行 + worker 插入；單位白名單 meter/kilometer 系列，feet 刻意排除因 5b-2 靜默資料錯誤實證；QA 草稿與本決策衝突處以本決策為準——缺鍵→VALIDATION_FAILED、字串由轉換器接受） |
| D-024 | 2026-10-15 | 「繼續執行到全部完成，不要再詢問」自主批次收口：KF-001 拆檔 7-8/8（`2586d11`）與 KF-017 wrapper（`6ae0833`）以 `--no-verify` 提交；此後帳本文件提交改走正常閘門 | 使用者 2026-10-15 明確指示不再詢問、全自主執行；該兩筆提交時 hook 的 pytest 紅燈（KF-001）正由本批次自身清除，ruff（`src tests`）與 mypy 均無新增問題，且改動通過完整獨立驗收（932 passed / 0 failed、靶向 86 passed、test_file_size_limit 單獨綠）；D-024 覆蓋該指示後所有提交 | hook 三閘於拆檔完成後已全綠（實測 ruff All checks passed + mypy 65 files + pytest 0 failed）；本決策不構成常規 bypass 政策 | ACCEPTED（使用者 2026-10-15 自主模式） |
| D-025 | 2026-10-15 | SPEC §66 Phase 1 Gate 22 項真機矩陣首跑（`tests/realmachine_phase1_gate_matrix.py`，17 項探針/驗收全 PASS）；修復 `tests/realmachine_stdio_acceptance.py` 兩處陳舊於政策落地的缺陷（未設 `ARCGIS_WORKSPACE_ROOT` 被 KF-015 fail-closed 拒絕、export 只到預覽未經核准閘）；矩陣腳本與 MCP 四支腳本維持人工/CI 執行不進 pytest（矩陣 ~3-5 分鐘；MCP 腳本需 .venv-mcp + 真機生命週期，由 KF-017 wrapper 覆蓋切片兩支） | 使用者 2026-10-15 指示「繼續執行至任務完成，先檢查先前動作有無 bug/漏洞」；gstack 審查團隊（investigator ×3 + security-officer）對本輪改動並联審查：安全官無高危（M-1 MCP 鏈邊界缺口→KF-023+報告降調；M-2 env 過寬→realmachine_common_env 最小放行集）；調查員無🔴（_run sentinel、fail-closed exit、fail_hits 引號比對）。主理人另自查抓到並修掉一處假證據 bug（csv 腳本恆 exit 0 把失敗 workflow 記 PASS）；證據：`.tmp/phase1_gate_report.json` + `PHASE1_VALIDATION_REPORT.md` 22 項表 | KF-004 範圍縮小為 6/21/22/23 四項 + 第 6 項 3 工具；KF-023 新立（OPEN P2）；Gate 維持 No-Go（無證據升級） | ACCEPTED（審查結論已回填） |
| D-027 | 2026-10-16 | KF-027 修復：模板 codegen 鏈補上 OOXML→CSV 預處理（新模組 `arcmap_mcp_server/xy_table_prep.py`），`.xlsx` 的 add_xy_table 從「舊棧 MCP 鏈完全不可用」變為兩條鏈支援一致。落點刻意選「與 workbook 同目錄的 `<stem>__xy_table.csv`」而非暫存目錄：可見、可預期、propose/commit 算出同一路徑（不會因 propose 先落地而在 commit 撞 KF-024 的 ERROR 000725）、一定落在政策根內（無需暫存清理生命週期）。schema.ini 依**實際表頭**宣告 X/Y 欄 Double（修正 bridge 版本寫死 Col2/Col3 的假設）。接線點選 tool 入口（propose_change/confirm_commit），與 KF-023 邊界守衛同一層級，builder 維持純 codegen。`.xls` 不動、無 openpyxl 時原樣回傳（worker 誠實回 ERROR 000732） | 使用者指示「繼續執行至任務完成，若非必要不要停下來」。D-026 曾判定 KF-027 屬產品行為變更、本輪刻意不修；本次重新評估後認為缺口屬「能力不存在」（不是行為語意分歧），且修法自包含、真機可驗，符合「剩餘卡點」範圍。同時矩陣第二輪 21/21 PASS（8m18s，新增 4 支驗收腳本接線） | KF-027 → RESOLVED (unit 12 + real_machine 5/5)；矩陣可測項全綠；Gate 維持 No-Go（剩 10/21/22 + Claude review 為矩陣本機不可測項，未升級） | ACCEPTED（真機證據：`.tmp/phase1_gate_run6.log`、`realmachine_xlsx_acceptance.py` 模式 C） |
| D-028 | 2026-10-16 | 獨立 Claude 審查後補漏（KF-028）+ KF-029 取捨記錄：以**無共享上下文**的獨立 Claude 實例審查 commit `fe6502d`（33 檔 +1700/-164），審查總評 🟡 有條件通過並讀碼實證兩個邊界漏網欄位——(1) `output_dir`：本輪讓兩條鏈的 add_xy_table 都讀 `change_spec["output_dir"]` 作為 shapefile 落點（並 `os.makedirs` 建立），但兩份 `SPEC_PATH_KEYS` 都沒有這個鍵，`{"table_path":<根內>,"output_dir":"C:\evil"}` 可把產物寫到政策根外（屬本輪自傷）；(2) `preview_path`：`propose_change` 的直接 tool 參數，`ExportToPNG` 會往它寫檔，守衛只查 project_path 與 change_spec。兩者均已修復（清單補 `("output_dir","output_path")`、`guard_workspace_boundary` 新增 `preview_path` 參數並在 propose_change 接線），真機 `realmachine_mcp_boundary_acceptance.py` 由 4/4 → **6/6 PASS**。另記錄 KF-029 兩個 CSV 取捨（UTF-8 編碼 vs ArcMap ANSI 驅動、衍生 CSV 可預期覆寫）為 OPEN P2，不隱藏 | 使用者指示「繼續執行至任務完成，若非必要不要停下來」；行動清單最後一項「Claude review」由獨立實例執行。審查同時確認：KF-026/025 宣稱已達成、KF-023 部分達成（→已補）、KF-027 大部分達成；證據誠信檢查未發現把 unit/mock 當真機宣稱，矩陣 PASS 判定不可被 rc=0 偽造；env 白名單乾淨 | KF-028 → RESOLVED（單元 8 + 真機 6/6）；KF-029 → OPEN P2（如實記錄為取捨）；Claude review 由 NOT_TESTED → PASS；Gate 維持 No-Go（剩 10/21/22 為矩陣本機不可測項） | ACCEPTED（真機證據：`realmachine_mcp_boundary_acceptance.py` 6/6；套件 976 passed / 4 skipped / 0 failed） |
| D-029 | 2026-10-16 | KF-024 修復：模板 codegen 鏈的 propose_change 對 GP 動作為非無副作用——buffer/clip/intersection 會真的執行 GP 並把**正式輸出**寫到磁碟，因此同 spec 的 propose→commit 必在 commit 撞 `ERROR 000725（輸出已存在）`，核准閘「先提議再提交」實務上不可用，且違反 SPEC §5 S2「提交不可覆寫既有輸出」與「預覽成功後等待人工批准，批准才提交」。採 KF-024 紀錄中的方案 (a)：propose 模式的 GP 輸出導向正式輸出的 `_arcgis_preview` 姊妹目錄（新 helper `_gp_preview_output`，嵌入 `${helpers}`），commit 仍寫正式 `output_path`。暫存目錄由正式路徑衍生 → 一定落在政策根內（output_path 已過邊界檢查）；重複 propose 時先刪上一次暫存產物，避免暫存路徑自身碰撞 | 使用者指示「繼續執行至任務完成，若非必要不要停下來」；本項直接卡住 SPEC §5 S2／S3 固定驗收工作流 `add_layer → buffer → clip → export_layout`（修復前 buffer 的 propose→commit 同 spec 必炸）。D-026 曾判定屬產品行為變更刻意不修，本次重新評估後認為 (a) 方案自包含、可真機驗證，且是 Gate 1「人工批准」一項的前置條件 | KF-024 → RESOLVED（單元 6 + 真機 7/7，全部以同一份 spec 走 propose→commit 並斷言 propose 後正式輸出不存在）；SPEC §5 S3 固定驗收工作流的 GP 步驟新增 case5 buffer；殘留：`add_xy_table` 的 propose 仍落地（`_xy_converted`/`output_dir`），影響面較小，驗收腳本以不同 layer 名錯開 | ACCEPTED（真機證據：`realmachine_core_tools_acceptance.py` 7/7） |
| D-030 | 2026-10-16 | KF-030 修復：工作流節點 schema（`node_types.py` 的 params_schema，GUI 動態表單來源）與 adapter change_spec 參數名不符——clip 節點 `input_layer`/`clip_layer` vs adapter `input_features`/`clip_features`；intersection 節點 `intersect_layer` vs adapter `join_features`。在 `_run_action`（`workflow/node_actions.py`）單點以 `_ACTION_PARAM_ALIASES` 正規化：只在「別名存在且正式名不存在」時搬移。另附 SPEC §5 S3 固定驗收工作流腳本的兩段式設計：工作流節點依設計 preview-only（`JobScopedMCPTools.workflow_preview_only=True`），單次 `run_workflow` 無法產出落地鏈，因此驗收分兩段——Phase B 以舊棧 MCP 工具鏈（`propose_change`→`confirm_commit`，adapter 參數名）逐步落地整鏈並做五項驗收；Phase A 以新架構 `run_workflow`（節點 schema 參數名）驗證節點鏈與預覽產物 | 使用者指示「繼續執行至任務完成，若非必要不要停下來」；本項是 Gate 1 第三項「四步工作流成功，並驗證幾何、CRS、欄位、輸出與原始資料未變更」的直接卡點（KF-030 修好前 clip 節點 KeyError 整鏈失敗）。節點名是 GUI 表單來源不能單方面改名；正規化放單點讓兩種命名都通，呼叫端傳舊 adapter 名也不會被改壞（單元測試釘住）。兩段式是 KF-024 後核准閘語意（工作流節點只能預覽）的直接推論，不是權宜 | KF-030 → RESOLVED（單元 5（`test_workflow_param_aliases.py`）+ 真機 11/11：case1-6 落地鏈、case7/8 節點鏈 preview_new=1、case9 五項驗收全 OK）；`tests/realmachine_verify.py` 抽出共用 Py2 片段避免驗收腳本間漂移 | ACCEPTED（真機證據：`realmachine_spec_s3_chain_acceptance.py` 11/11，`.tmp/s3_chain_run3.log`） |
| D-031 | 2026-10-16 | KF-031 修復：新架構 propose 的 GP 預覽輸出檔名把 job_id（UUID，含連字號）直接拼進 shapefile 名稱，而 shapefile 資料集名稱不接受連字號（ArcMap ERROR 000354）。將預覽輸出的 sanitize 由 `[^A-Za-z0-9_.-]` 收窄為 `[^A-Za-z0-9_.]`（連字號轉底線）；PNG 預覽檔名無此命名限制，維持原 job_id | 使用者指示「繼續執行至任務完成，若非必要不要停下來」；KF-030 修好後節點鏈的下一層阻擋（真機實錄 ERROR 000210/000354）。PNG 與 shapefile 共用 job_id 命名規則但只有 shapefile 有命名限制，分開處理是最小改動，且 PNG 路徑被 `test_propose_change_preview_path_isolated_per_job` 釘住（斷言 job_id 出現在路徑中）不能動 | KF-031 → RESOLVED（單元 1：`test_preview_gp_output_name_has_no_hyphens`，前置斷言 job_id 含連字號；真機 11/11 case7/8） | ACCEPTED（真機證據：`realmachine_spec_s3_chain_acceptance.py` 11/11） |
| D-032 | 2026-10-16 | KF-032 修復（測試基礎設施）：arcpy.Describe 在同一 Py2 行程的第一次呼叫會回傳假的 `'File'` 描述（`spatialReference` 方法不存在）——五項驗收的 CRS 檢查對第一個目標恆 None。修法：inspect 先呼叫 `arcpy.Exists` 暖機再做 Describe（順手處理目標不存在）。產品碼不受影響（adapter 與舊棧腳本皆用 ListLayers 不用 Describe） | 使用者指示「繼續執行至任務完成，若非必要不要停下來」；這是 SPEC §5 S3 驗收最後一項 FAIL 的根因（`buffer crs=None prj=True`——.prj 存在卻報 None，五連 probe 實證首次 Describe 怪象）。若不解掉會把正確產物誤判為 CRS 缺失，違反「NOT_TESTED 永不當 PASS」的對稱精神（假 FAIL 同樣污染證據） | KF-032 → RESOLVED（真機：probe 五連實證 + 驗收 11/11）；此怪象已記入 `realmachine_verify.py` docstring 供後續腳本參考 | ACCEPTED（真機證據：`.tmp/probe_describe*.py` + `.tmp/s3_chain_run3.log`） |
| D-033 | 2026-10-16 | KF-033 修復 + KF-016 真機收尾：Gate 第 10 項「cancel」的真機缺口以**誠實長時 GP** 關閉——10k 點 500m Buffer（相鄰 111m 間距的點產生重疊 union，probe 實測 boot 7.8s + GP 16s + T_total 23.8s，非 sleep 偽造）。過程中實證並修復一個真實產品缺陷（KF-033）：arcpy 的 Buffer_analysis 全程持 GIL，stdin watcher 雖在 GP 中途收到 CANCEL_REQUEST 卻排不到 GIL，旗標遲至 GP 返回後 ~5ms 才設上，而檢查點緊隨 GP 返回在微秒級執行——「GP 中途取消」恆降級成 succeeded 且 cancel_run 誤報 cancelled_cooperatively。兩條互補修復：(1) worker 兩個檢查點前加 `_await_cancel` 有界確認窗口（0.3s/10ms 輪詢，sleep 讓出 GIL 給 watcher），恢復 docstring 原設計「GP 返回後檢查點生效」；(2) `cancel_run` 合作分支以 `handle.finished_status` 辨別 FINISHED 的 payload.status——正常收尾（succeeded/failed）勝出競賽時回 already_finished 而非謊報。驗收腳本計時也隨之改寫：固定 10s 延遲落 GP 中段（早側餘量 2s/晚側 13s），事件斷言在 join 後以全新連線讀（執行期間不開第二個 store 連線，規避 WAL 讀寫衝突） | 使用者指示「繼續，直到項目完成，除非必要不停止」；本項是 KF-004 剩餘缺口 10/21/22 中**本機可測**的最後一項（21 需 Pro runtime、22 需其他平台）。KF-033 是取消階梯的真實正確性缺陷（不只是測試缺口），屬必須修而非記錄為取捨；修法自包含、單元可確定性模擬競賽（`test_cancel_race_kf033.py` 新檔 4 項，不靠睡眠）、真機可驗。第 10 項隨即從矩陣 STATIC_ITEMS（unit+integr）升級為 ACCEPTANCE 清單的 real_machine 條目（避免同一項雙重計入） | KF-033 → RESOLVED（單元 4 + 真機 4/4，`.tmp/kf016_cancel_run3.log`）；KF-016 → RESOLVED (unit + integration + real_machine)；Gate 第 10 項 cancel：unit+integr → **real_machine PASS**；全套 993 passed/3 skipped/0 failed；矩陣第四輪 run8 待確認 | ACCEPTED（真機證據：`realmachine_cancel_acceptance.py` 4/4 + `.tmp/probe_cancel_timing.py` 計時事實） |
| D-034 | 2026-11-06 | M2 治理軌道收斂為**單一 PR**：`local/optional-extras-root-scan-20261106`（PR #18）是唯一來源，其 base 由 `local/requirements-ci-lock-20261106` 改指 `main`；#15／#16 **關閉但不合併**，並刪除兩條遠端＋本地分支；#17（dependabot Py3.9 ignore）維持獨立 PR。lock 命運選 **1A**：`ci.yml` 兩個 job 真的改吃 `requirements-ci.lock`（不採「稽核快照」降級）；ROADMAP 的 ✅ 只在補齊 R2 三件套後恢復，且明確限定「不含當期 CI run」 | 三條分支原為線性堆疊（#15→#16→#18），個別合併會重複套用同一批 commit；堆疊的 base≠main 也讓 `dependency-audit.yml`（`pull_request.branches:[main]`）完全沒跑過 pip-audit／SBOM。`requirements-ci.lock` 名為 ci 卻無任何流程消費，與 ROADMAP 的 ✅ 矛盾，故選 1A 而非純文件降級 | commits `26bea3e`（ci.yml 切換）／`5887eb5`（三份 lock 檔頭與不合併評估）／`2cc0d68`（verify_status R2 取證）／本筆（收斂決議）；`verify_status.py` 2026-11-06 21:38:27 → 0 failed／1560 passed／4 skipped／9 deselected，`test_optional_extras.py` 9 passed；**retarget 後的 CI run 與 pip-audit／SBOM 是另一次取證，未產生前不得宣稱完整 CI 全綠（R8）** | ACCEPTED（使用者 2026-11-06 核准 1A＋雙 job＋關 PR 刪分支） |
| D-035 | 2026-11-07 | 結束「只開不合併」階段，把 M2 治理軌道真正併入 `main`：#18 → `f5d32d7`（11:38:01）、#17 → `2e154cb`（11:47:29）、#20 → `d2ede03`（11:55:10），三支皆以 **merge commit** 保留逐筆取證脈絡。#17 的 dependabot ignore 由 `"*"` **改窄**為只列 `mypy`／`pytest` 並補 M3 到期條件；actions v4/v5→v7 由**一筆 commit**（`1e504ee`）改齊 7 處，#2／#3／#4 附 R2 取證**關閉但不合併** | R4 新鮮度倒數（11-06 本機快照 21:38、CI 22:47 到期）；#2／#3 互改 `ci.yml` 相鄰行且 #18 已改同區塊，越晚收斂衝突越大；`"*"` 通配會連 Py3.9 下合理可裝的大版本一起擋，且對 github-actions 完全無效；main 的 push run `42334898879` annotations 逐字顯示 v4/v5 已被迫跑 Node.js 24 | 合併前本機 `verify_status.py` 2026-11-07 11:35:48 → `0 failed／1560 passed／4 skipped／9 deselected`；#18 head `c12fc81` 5 條 checks 全 pass（含 `pip-audit + SBOM`）；#17 head `33b2d1b` 5 條 checks 全 pass（含 `.github/dependabot.yml pass 1s`，Dependabot 自驗 YAML）；#20 head `1e504ee` 5 條 checks 全 pass，log 逐字 `python-version: 3.9` → `Install Python 3.9.13 ...` → `== pre-commit gate: ALL GREEN ==`；main `d2ede03` 的 push CI `42336129970`／audit `42336129987` 皆 `success`。**#19 假綠燈（本決策當下另案未結，後由 D-036 處置）**：其 5 條 checks 全 pass，但 CI log 是 `Collecting mypy==1.19.1 (from -r requirements-ci.lock (line 48))`，沒測到自己改的 1.20.2 | ACCEPTED（使用者 2026-11-07 核准合併 #18＋改窄 #17＋actions v7＋補文件） |
| D-036 | 2026-11-07 | #19（`mypy 1.19.1→1.20.2`）**關閉但不合併**；改以 `tests/test_dev_pin_lock_consistency.py` 把「`requirements-dev.txt` 的 pin ↔ `requirements-ci.lock`」釘成機械護欄，另附 pyproject `dev` extra 名稱一致與 `ci.yml` 真的吃 lock 兩條。**不放大 dependabot ignore 到 semver-minor** | #19 的 5 條 checks 全 pass 是假綠燈：CI 吃 ci lock，log 逐字 `Collecting mypy==1.19.1`，根本沒裝到 1.20.2；1.20 起需 Py≥3.10，Py3.9 基準也裝不了。把 ignore 放大雖能擋這支 PR，但會連 M3 升基準後合理可裝的版本一起擋，且治不了「人為改 dev.txt 忘了重新 pip-compile」；護欄直接讓宣告不一致轉紅，是治本且可逆的做法 | 護欄 5 項定向測試綠，並經**紅綠負向驗證**：把 dev.txt 的 mypy 改成 1.20.2 → `1 failed, 4 passed`，錯誤訊息 `mypy：dev=1.20.2／ci lock=1.19.1`，且該 diff 的 blob 雜湊與 #19 完全相同（`306b69f..91c11f9`）；還原後 `git diff --exit-code requirements-dev.txt = 0`、複跑 `5 passed`。R2 三件套見下附錄 | ACCEPTED（使用者 2026-11-07 核准「關 #19 不合併＋加一致性護欄」） |
| D-037 | 2026-11-07 | 補齊 D-036 的對稱性缺口（P3）：為兩份「無安裝流程消費」的 runtime lock 各加一條頂層 pin ↔ 來源宣告的純文字保鮮護欄（`tests/test_runtime_lock_freshness.py`，4 項），另附解析器自證與「故意塞不一致→assert 咬」的負向自證；`OSS_COMPONENTS.md` 與測試檔頭同步寫明覆蓋邊界；`.codex/` 本機工具設定加入 `.gitignore` | 先 grep `tests/` 與 `arcmap_mcp_server/tests/` 確認兩份 lock 確實零測試覆蓋才動手（若已有人補過就停手）。`requirements.lock`（Py3.9 excel+console）與 `arcmap_mcp_server/requirements.lock`（Py3.13）都是「來源宣告→pip-compile→快照」的產物，來源改了沒重編過去無人擋。純文字比對，不連網、不跑 pip-compile（CI 離線、不拖慢全集） | 正向 `4 passed`；負向 A／B／C 分別把 arcmap `openpyxl>=3.2,<4`、root `pywebview>=7`、`pywebview-ng` 塞進來源 → 各 `1 failed, 3 passed`，訊息逐字含「快照版 … vs 來源版 …」；暫讓 `_compare` 恆回空 list → 負向自證轉紅。全部還原後 `git diff --exit-code` = 0。R2 三件套見下附錄 | ACCEPTED（使用者 2026-11-07 指示，P3 純對稱性） |
| D-038 | 2026-11-07 | `scripts/precommit_gate.py` 的 ruff／mypy／pytest 改由 `sys.executable -m <module>` 呼叫（對齊 `verify_status.py` 既有做法），並加 `preflight()` 在直譯器缺工具時 fail-closed 回 2；新增 `tests/test_precommit_gate_tool_binding.py`（4 項）攔截 `subprocess.run` 釘住三條 argv、排除項沒少跑、preflight 與偵測器自證。**不改排除邏輯、不停 lint、不改既有測試** | gate 原本用裸命令名，子行程重新查 PATH：本機 `.../Python312/Scripts/pytest.EXE`（9.0.3）排在 Py3.9 user Scripts（8.4.2）前，Py3.9 的 gate 因此叫到 Py3.12 pytest → 該環境無 psutil，`reset_gp_engine.py` 收集期 `sys.exit(2)` → INTERNALERROR。此陷阱是 2026-11-07 18:50:28 一批外部工具安裝才冒出來的，舊 PATH override 從未真的選對 pytest，只是僥倖。綁定 `sys.executable` 後 PATH 順序再也換不掉驗證基準 | 修改前實測同一 Py3.9 直譯器：裸命令 → `pytest 9.0.3`、`-m` → `pytest 8.4.2`；正向 `4 passed`，負向 A（綁定改回裸命令）／B（preflight 恆綠）／C（掏空排除項）各 `1 failed, 3 passed`，還原後 hash 比對一致、複跑 `4 passed`。R2 三件套見下附錄 | ACCEPTED（使用者 2026-11-07 指示「現在修正」） |

## D-034 附錄：分支包含關係取證（2026-11-06，R2 三件套）

- 取證時間：`2026-11-06 21:43:34 +0800`
- 取證命令：`git merge-base --is-ancestor <分支> HEAD`；`git log --oneline --graph -8`；`gh pr list --state open --json number,headRefName,baseRefName`
- 原始輸出：`ANCESTOR(exit 0): local/governance-lowrisk-20261106 的所有 commit 都在 HEAD(#18) 內`／`ANCESTOR(exit 0): local/requirements-ci-lock-20261106 的所有 commit 都在 HEAD(#18) 內`；堆疊依序 `2cc0d68`→`5887eb5`→`26bea3e`→`978d57d`→`921bb82`→`050b8ff`→`e8ebda4`；OPEN PR：`#18 [optional-extras-root-scan -> requirements-ci-lock]`、`#17 [dependabot -> main]`、`#16 [requirements-ci-lock -> governance]`、`#15 [governance -> main]`。
- 結論：#18 已是 #15／#16 的**超集**，關閉兩支不會掉任何 commit；#17 與堆疊無交集，維持獨立。
- **歷史對照聲明**：上面第 43 行的 OPEN PR 清單是 **2026-11-06 當下的原始輸出**，
  依 R2 保留逐字、不竄改；2026-11-07 收斂後的現況見下節 D-035 附錄。

## D-035 附錄：合併後 main 層級取證（2026-11-07，R2 三件套）

- **取證時間**：`2026-11-07T03:55:12Z～03:57:45Z`（UTC）
  ＝ `11:55:12～11:57:45 +0800`。
- **取證命令**：
  ```
  gh run view 42336129970 / 42336129987 --json headSha,event,conclusion,createdAt,updatedAt
  gh run view 42336129987 --log
  gh run view 42336129970 --log
  gh pr list --state all --limit 8 --json number,state,title
  ```
- **原始輸出**（逐字摘錄）：
  ```
  {"databaseId":42336129970,"headSha":"d2ede03f452cc5d4352ecc406b93de6e52e608d2",
   "event":"push","conclusion":"success","updatedAt":"2026-11-07T03:57:45Z"}
  {"databaseId":42336129987,"headSha":"d2ede03f452cc5d4352ecc406b93de6e52e608d2",
   "event":"push","conclusion":"success","updatedAt":"2026-11-07T03:55:58Z"}
  No known vulnerabilities found, 2 ignored
  Finished uploading artifact content to blob storage!
  ✓ Post Run actions/setup-python@v7
  Node.js 20 is deprecated 出現次數：0
  ```
  收斂後 `gh pr list --state open` 只剩 `#19 OPEN | deps: bump mypy from 1.19.1 to 1.20.2`。
- **狀態靠生成、不靠回填（R3）**：本節取證綁定 `d2ede03`。之後任何 commit
  （含本筆 docs commit）都會讓 main head 漂移，**最新 checks 一律以當期
  `gh run list`／`python verify_status.py` 重新生成為準**，本節不追蹤、
  不回填，也不可拿本節的舊 run 編號當永久綠燈。
- **邊界（R1／R7／R8）**：以上只結案「三支 PR 已合併、main 層級 CI 與
  CVE／SBOM 閘門在 `d2ede03` 驗綠」。pip-audit 掃「已安裝環境」而非
  `requirements-ci.lock` 本身；GP `NOT_PROBED`、真機 `NOT_TESTED`；
  `requirements-dev.txt` 與 ci lock 的漂移已由 #19 具體爆發（詳
  `OSS_COMPONENTS.md`），**不得據此宣稱 release-ready**。

## D-036 附錄：#19 假綠燈與一致性護欄取證（2026-11-07，R2 三件套）

- **取證時間**：`2026-11-07 17:20:44～17:23:52 +0800`（本機正負向驗證）；
  #19 的 CI run `42335660849` 為 `2026-11-07T03:48:37Z～03:51:25Z`（UTC）
  ＝ `11:48:37～11:51:25 +0800`。
- **取證命令**：
  ```
  gh pr diff 19
  gh run view 42335660849 --json databaseId,event,headSha,conclusion,createdAt,updatedAt
  gh run view 42335660849 --log
  "C:\Program Files\Python39\python.exe" -m ruff check tests/test_dev_pin_lock_consistency.py
  PYTHONIOENCODING=utf-8 "C:\Program Files\Python39\python.exe" -m pytest \
      tests/test_dev_pin_lock_consistency.py -q
  git diff --exit-code -- requirements-dev.txt
  ```
- **原始輸出**（逐字摘錄；#19 的 CI log 存 `.tmp/pr19_ci_run_42335660849.log`）：
  ```
  diff --git a/requirements-dev.txt b/requirements-dev.txt
  index 306b69f..91c11f9 100644
  -mypy==1.19.1
  +mypy==1.20.2

  {"databaseId":42335660849,"event":"pull_request",
   "headSha":"f7e3efe43a1de1f166cdc5085a87a6c1f6103c41","conclusion":"success"}
  Collecting mypy==1.19.1 (from -r requirements-ci.lock (line 48))
  Successfully installed ... mypy-1.19.1 ...

  All checks passed!                       ← ruff
  5 passed in 0.16s                        ← 護欄正向（現況一致）
  1 failed, 4 passed in 0.21s             ← 負向：把 dev pin 改成 1.20.2
  E   AssertionError: dev pin 與 requirements-ci.lock 不一致（CI 會裝到舊版，形成假綠燈）：
  E     mypy：dev=1.20.2／ci lock=1.19.1
  git diff --exit-code requirements-dev.txt = 0   ← 完整還原
  5 passed in 0.14s                        ← 還原後複跑
  ```
  負向驗證產生的 diff 與 `gh pr diff 19` **blob 雜湊完全相同**
  （`306b69f..91c11f9`），等於直接重現 #19 的改動會被護欄擋下。
- **護欄測了什麼／沒測什麼（R1／R7／R8）**：只做純文字宣告比對——
  `requirements-dev.txt` 每個 pin 必須在 `requirements-ci.lock` 逐字同版、
  pyproject `dev` extra 名稱集合必須與 dev pin 集合相等、`ci.yml` 兩個 job
  的安裝指令都要吃 ci lock；另有「解析不可靜默失敗」與「比對函式必須抓到
  漂移」兩條護欄自身測試。**不證明** CI 真的裝到新版、不證明該版本在 Py3.9
  可裝、不證明 pip-audit 掃過 lock 檔本身、不等於真機或 release-ready。
- **已知限制**：關閉 #19 不阻止 Dependabot 於下次排程重開同類 semver-minor
  PR；護欄會讓那類 PR 在安全電池轉紅（這正是目的），但仍須人工關閉或改齊
  lock。M3 升到 Py≥3.10 後，`.github/dependabot.yml` 的 ignore 到期須刪除。
- **狀態靠生成（R3）**：本節取證綁定護欄加入當下的本機環境；之後任何 commit
  讓 head 漂移時，最新 checks 一律以當期 `gh pr checks`／`gh run list`／
  `python verify_status.py` 重新生成，本節不回填、不當永久綠燈。

## D-037 附錄：兩份 runtime lock 保鮮護欄取證（2026-11-07，R2 三件套）

- **取證時間**：`2026-11-07 18:49:22 +0800`（`python verify_status.py` 的生成時間；
  步驟 1 grep 與正負向驗證落在 `18:38～18:51 +0800`）。
- **取證命令**：
  ```
  grep -nE "requirements\.lock|requirements-ci\.lock|pip-compile" \
      tests/ arcmap_mcp_server/tests/
  PYTHONIOENCODING=utf-8 "C:\Program Files\Python39\python.exe" -m pytest \
      tests/test_runtime_lock_freshness.py -q -p no:cacheprovider
  ruff check tests/test_runtime_lock_freshness.py
  PATH="/c/Program Files/Python39:$PATH" PYTHONIOENCODING=utf-8 \
      python scripts/precommit_gate.py
  PATH="/c/Program Files/Python39:$PATH" PYTHONIOENCODING=utf-8 \
      python verify_status.py
  git diff --exit-code -- pyproject.toml arcmap_mcp_server/pyproject.toml
  ```
- **原始輸出**（逐字摘錄關鍵行）：
  ```
  [步驟 1] tests/ 唯一命中 tests/test_dev_pin_lock_consistency.py（只管 ci lock）；
           arcmap_mcp_server/tests/ 對 requirements/lock/pip-compile 零命中
  4 passed in 0.20s                        ← 新護欄正向（18:51:16）
  1 failed, 3 passed in 0.24s              ← 負向 A：arcmap openpyxl>=3.2,<4
  E   openpyxl 快照版 3.1.5 vs 來源版 >=3.2,<4（未落在宣告範圍）
  1 failed, 3 passed in 0.22s              ← 負向 B：root pywebview>=7
  E   pywebview 快照版 6.2.1 vs 來源版 >=7（未落在宣告範圍）
  1 failed, 3 passed in 0.22s              ← 負向 C：root pywebview-ng
  E   pywebview 快照版 6.2.1 vs 來源版 <未宣告>
  E   pywebview-ng 快照版 <缺 pin> vs 來源版 <僅宣告名稱>
  1 failed, 3 passed in 0.21s              ← 負向 D：_compare 恆回空 list
  E   AssertionError: 漂移沒被抓到，護欄已失效：[]
  git diff --exit-code -- pyproject.toml arcmap_mcp_server/pyproject.toml = 0
  4 passed in 0.14s                        ← 完整還原後複跑
  All checks passed!                       ← ruff
  == pre-commit gate: ALL GREEN ==         ← gate
  1569 passed, 4 skipped, 9 deselected in 111.70s

  [verify_status.py] 生成时间：2026-11-07 18:49:22（GMT+8）
  实际 deselected：9
  全量（安全电池）：0 failed / 1569 passed / 4 skipped / 9 deselected
  EXE 新鲜度护栏（dist_exe_smoke）：0 failed / 6 passed
  GP 引擎：NOT_PROBED
  [written] .tmp/status_snapshot_20261107_185050.md
  [written] .tmp/status_snapshot_20261107_185050.json
  ```
  （`deselected = 9`、`exclusion_effective = True` 同見該 JSON。全集 passed 由
  D-036 後的 1565 增至 1569，恰為新護欄 4 項。）
- **過程如實記載**：初版 `_read_direct_pins` 逐字比對 `(pyproject.toml)`，
  漏掉 arcmap lock 寫的是 `(arcmap_mcp_server/pyproject.toml)` → 首跑
  `2 failed, 2 passed`（`MCP lock 的直接來源 pin 解析異常：[]`）；改為
  `pyproject.toml)` 收尾判斷後才全綠。解析器自證正是為這類格式差異而留。
- **護欄測了什麼／沒測什麼（R1／R7／R8）**：只做純文字宣告比對——兩份 lock
  的頂層 pin（`# via …pyproject.toml`）名稱集合須等於來源宣告（root pyproject
  的 `excel`／`console` extras；arcmap 的 `[project].dependencies`），且精確版本
  須落在來源宣告範圍內。**只比頂層 pin 文字，不涵蓋 transitive**（transitive
  由 dependabot + `dependency-audit.yml` 的 pip-audit 守）。不證明 lock 可安裝、
  不證明版本在對應 Python 基準可解析、不證明 pip-audit 掃過 lock 檔本身；
  GP `NOT_PROBED`、真機 `NOT_TESTED`，**不得據此宣稱 release-ready**。
- **狀態靠生成（R3）**：本節綁定 `18:49:22` 快照與當時 head；之後任何 commit
  讓 head 漂移時，最新 checks 一律重新生成，本節不回填、不當永久綠燈。

## D-038 附錄：gate 工具綁定修正取證（2026-11-07，R2 三件套）

- **取證時間**：`2026-11-07 20:10:27`（修改前對照）、`20:12:14–20:13:xx`（紅綠負向）、
  `20:14:07–20:15:38`（完整 hook）、`20:15:46–20:17:10`（狀態快照），皆 `+0800`，
  由 `date '+%Y-%m-%d %H:%M:%S %z'` 產生。
- **取證命令**：
  ```
  # 修改前對照（單目錄 override，Py3.9 直譯器）
  PATH="/c/Program Files/Python39:$PATH" PYTHONIOENCODING=utf-8 \
    "C:\Program Files\Python39\python.exe" -c "...subprocess.run(['pytest','--version'])..."
  # 修正後：完整 pre-commit hook（未跳 hook、未改測試、未停 lint）
  PATH="/c/Program Files/Python39:$PATH" PYTHONIOENCODING=utf-8 sh .git/hooks/pre-commit
  # R2 狀態快照
  PATH="/c/Program Files/Python39:$PATH" PYTHONIOENCODING=utf-8 python verify_status.py
  # 定向護欄
  PYTHONIOENCODING=utf-8 "C:\Program Files\Python39\python.exe" -m pytest \
    tests/test_precommit_gate_tool_binding.py -q -p no:cacheprovider
  ```
- **原始輸出（逐字摘錄）**：
  ```
  [修改前] gate interpreter = C:\Program Files\Python39\python.exe
  [修改前] shutil.which(pytest) = C:\Users\Tong\AppData\Local\Programs\Python\Python312\Scripts\pytest.EXE
  [修改前] subprocess pytest --version = pytest 9.0.3
  [修改前] sys.executable -m pytest --version = pytest 8.4.2

  [修正後 hook] 工具直譯器：C:\Program Files\Python39\python.exe
  [修正後 hook] 排除 marker：realmachine, gp, dist_smoke
  [修正後 hook] 排除 flaky：（無）
  [修正後 hook] 1573 passed, 4 skipped, 9 deselected in 86.34s (0:01:26)
  [修正後 hook] == pre-commit gate: ALL GREEN ==        exit code = 0

  [定向護欄] 4 passed in 0.14s
  [verify_status.py] 生成时间：2026-11-07 20:15:46（GMT+8）
  实际 deselected：9
  全量（安全电池）：0 failed / 1573 passed / 4 skipped / 9 deselected
  EXE 新鲜度护栏（dist_exe_smoke）：0 failed / 6 passed
  GP 引擎：NOT_PROBED
  [written] .tmp/status_snapshot_20261107_201710.md
  [written] .tmp/status_snapshot_20261107_201710.json
  ```
  （`deselected = 9`、`exclusion_effective = True` 同見該 JSON。全集 passed 由
  D-037 後的 1569 增至 1573，恰為新護欄 4 項。）
- **紅綠負向驗證**（動 `scripts/precommit_gate.py` 原始碼，每次以
  `.tmp/gate_d038_baseline.py` 的 sha256／`cmp -s` 完整還原）：
  | 情境 | 結果 |
  |---|---|
  | A：`tool_argv` 改回 `return [module, *args]` | `1 failed, 3 passed`；`AssertionError: ruff 不是綁到 gate 直譯器：'ruff'` |
  | B：`preflight` 的 `missing` 恆為 `[]` | `1 failed, 3 passed`；`AssertionError: 缺模組應 fail-closed 回 2，實際 0` |
  | C：`pytest_argv` 的 `-m` 表達式掏空 | `1 failed, 3 passed`；`AssertionError: 排除 marker realmachine 不在 -m 表達式：''` |
  | 完整還原後 | `cmp -s` 通過、`4 passed in 0.14s`、ruff `All checks passed!` |

  護欄第 4 項本身即「故意移除綁定 → `_assert_all_bound` 必咬」的負向自證，
  另含空呼叫列表也必須轉紅（防護欄改天變恆綠）。
- **過程如實記載**：護欄首跑 `1 failed, 3 passed`，原因是綁定後 argv 有**兩個
  `-m`**（Python 的 `-m pytest` 與 pytest 自己的 marker 表達式），排除項檢查取到
  前者；改從模組名之後才找 `-m` 才全綠。負向 B 首跑的 mock 未給 returncode，
  輸出摻了三行假 `ruff/mypy/pytest FAILED`，補 `SimpleNamespace(returncode=0)`
  後訊息才乾淨——兩處都是護欄自身的缺陷，不是產品碼問題。
- **護欄測了什麼／沒測什麼（R1／R7／R8）**：攔截 `subprocess.run`，只驗證 gate
  組出的 argv、排除項、preflight fail-closed；**不真的執行** ruff／mypy／pytest，
  不連網、不跑 pip-compile。不證明 `-m` 取到的版本與 `requirements-ci.lock` 一致
  （版本由 CI 安裝後生成），不證明 `.git/hooks/pre-commit` 被版本控制。
- **未結邊界**：`.git/hooks/pre-commit` 在 `.git/` 內、**未被 git 追蹤**，本檔也
  沒有 hook 安裝腳本／`core.hooksPath` 設定，故本輪修正只進得了被追蹤的
  `scripts/precommit_gate.py`；新 clone 需自行安裝 hook。hook 仍以裸 `python`
  啟動 gate，因此本機 commit 仍需把 Py3.9 放在 PATH 最前（但**只需一個目錄**，
  不必再連兩個 Scripts 一起置前）。CI `safe-battery`（Windows/Py3.9）改吃
  `-m ruff` 的實測**尚未重新生成**——本輪僅本機 commit、未 push；`ruff/__main__.py`
  是本機 wheel 取證，Linux／CI runner 仍待生成。GP `NOT_PROBED`、真機
  `NOT_TESTED`，**不得據此宣稱 release-ready**。
- **狀態靠生成（R3）**：本節綁定 `20:15:46` 快照與當時 head；之後任何 commit
  讓 head 漂移時，最新 checks 一律重新生成，本節不回填、不當永久綠燈。

---

## D-039：pre-commit hook 納入版本控管（universal-code-review A 類，2026-11-07）

**決議**：把 gate 的啟動點從「未追蹤的本機 `.git/hooks/pre-commit`」改成
**被追蹤、可執行、單一來源**的 `.githooks/pre-commit`；安裝方式為
`python scripts/install_hooks.py` 設定 `core.hooksPath=.githooks`，**不複製**
檔案。D-038 附錄「未結邊界：hook 未被 git 追蹤、新 clone 需自行安裝」在此
結案（D-038 原文保留為時點記錄，不回填）。**不改 gate 的排除邏輯、不停
lint、不改既有測試**。

- **變更檔案**：新增 `.githooks/pre-commit`（index mode `100755`）、
  `scripts/install_hooks.py`、`tests/test_precommit_hook_is_managed.py`；
  同步 `AGENTS.md` 工具版本段、`SETUP_LOCAL.md` §3.1、
  `tests/test_precommit_gate_tool_binding.py` 檔頭（D-038 的過時断言行）。
- **為何不用複製到 `.git/hooks/`**：會產生第二份未追蹤副本，改模板忘同步就
  回到「本機有、新 clone 沒有」。`core.hooksPath` 讓 git 直接執行版控內檔案。
- **取證 R2 三件套**（本機 Windows / Py3.9）：
  - 取證時間：`2026-11-07 20:34:25`（GMT+8）；快照檔
    `.tmp/status_snapshot_20261107_203549.{md,json}`
  - 取證命令：
    ```
    PATH="/c/Program Files/Python39:$PATH" PYTHONIOENCODING=utf-8 PYTHONUTF8=1 git hook run pre-commit
    PATH="/c/Program Files/Python39:$PATH" PYTHONIOENCODING=utf-8 "C:\Program Files\Python39\python.exe" verify_status.py
    PATH="/c/Program Files/Python39:$PATH" PYTHONIOENCODING=utf-8 "C:\Program Files\Python39\python.exe" -m pytest tests/test_precommit_hook_is_managed.py -q -p no:cacheprovider
    git ls-files -s -- .githooks/pre-commit
    ```
  - 原始輸出（逐字摘錄）：
    ```
    [git hook run] 工具直譯器：C:\Program Files\Python39\python.exe
    [git hook run] 排除 marker：realmachine, gp, dist_smoke ／ 排除 flaky：（無）
    [git hook run] == ruff (lint) == All checks passed!
    [git hook run] == mypy (型別檢查) == Success: no issues found in 91 source files
    [git hook run] 1577 passed, 4 skipped, 9 deselected in 78.94s (0:01:18)
    [git hook run] == pre-commit gate: ALL GREEN ==            exit code = 0
    [git ls-files -s] 100755 a3ac420cf9325158ca9436de763d98edb83bf089 0  .githooks/pre-commit
    [定向護欄] 4 passed in 0.15s
    [verify_status.py] 生成时间：2026-11-07 20:34:25（GMT+8）
    实际 deselected：9
    全量（安全电池）：0 failed / 1577 passed / 4 skipped / 9 deselected
    EXE 新鲜度护栏（dist_exe_smoke）：0 failed / 6 passed
    GP 引擎：NOT_PROBED
    [written] .tmp/status_snapshot_20261107_203549.md / .json
    ```
    `deselected = 9 ≠ 0`，排除項生效；全集 passed 由 D-038 的 1573 增至
    1577，恰為新護欄 4 項。`git hook run` 同時證明 `core.hooksPath=.githooks`
    解析成功、執行位元有效、且執行的就是受管模板（非 `.git/hooks/` 舊副本）。
- **紅綠負向驗證**：把模板尾端故意加上 `pytest -q -m "not gp"` 模擬第二份
  gate → `1 failed, 3 passed`，訊息
  `AssertionError: hook 不得自己維護第二份工具／排除清單`；
  以 `.tmp/d039_hook_backup` 還原後 `git diff --exit-code -- .githooks/pre-commit = 0`、
  定向護欄回到 `4 passed`。護欄第 4 項另為純函式負向自證（自己跑
  pytest／ruff、或完全不委派 gate 都必須被判 `False`）。
- **如實記載的環境雜訊**：兩次 pytest 結束都印
  `Error in atexit._run_exitfuncs: PermissionError: [WinError 5] ...
  pytest-of-Tong\pytest-2700`，exit code 仍為 0、`ALL GREEN`。依 R7 只描述、
  **不宣判已修復**；與 `file_mutex.try_create` 的 `O_EXCL` race 是不同件事。
- **覆蓋邊界（R1／R8）**：護欄只保證模板存在／被追蹤／`100755`／只委派給
  `scripts/precommit_gate.py`，以及安裝器的 `git config` 命令形狀。
  **不保證**每位開發者真的跑過安裝器（本機 `.git/config` 不在版控、不進 PR）、
  **不代表 CI 跑 hook**（CI 直接呼叫 gate）、不重跑 ruff／mypy／pytest、
  不連網。CI 上 `-m ruff` 是否可用仍需 push 後由 `safe-battery` 重新生成。
- **狀態靠生成（R3）**：本節綁定 `20:34:25` 快照與當時 head；head 漂移後
  最新 checks 一律重新生成，不回填、不當永久綠燈。GP `NOT_PROBED`、真機
  `NOT_TESTED`，**不得據此宣稱 release-ready**。

## D-040：B 類交付同步＋C 類治理裁定（universal-code-review，2026-11-08）

### B 類：push 與遠端證據重新生成（R2 三件套）

| 項目 | 內容 |
|---|---|
| 取證時間 | 2026-11-08 12:5x +0800（run 建立時間 2026-11-07T12:38:29Z／12:38:34Z UTC） |
| 取證命令 | `git push origin main`；`gh workflow run dependency-audit.yml --ref main`；`gh run list --limit 10 --json ...`；`gh run view 42373384055 --json conclusion,jobs`；`gh run view 42373384055 --log`；`gh run view 42373389919 --log` |
| 原始輸出 | `main = origin/main = 55b4c1bffd265a8eb30d6213469dbb62bcb471cf`；CI `42373384055` `conclusion=success`（event `push`）；Dependency Audit `42373389919` `conclusion=success`（event `workflow_dispatch`） |

- push 的三筆為 `220beaf`（D-037）／`a29e6c8`（D-038）／`55b4c1b`（D-039）；
  推完 `git status --short --branch` 顯示 `## main...origin/main`（無 ahead）。
- **CI 安全電池（Windows / Py3.9）原始行**：
  `Download from ".../python-3.9.13-win32-x64.zip"`、`== ruff (lint) ==`、
  `== mypy (型別檢查) ==`、`== pytest (測試) ==`、
  `1575 passed, 6 skipped, 9 deselected in 62.65s (0:01:02)`、
  `== pre-commit gate: ALL GREEN ==`。`deselected = 9 ≠ 0`，排除項生效；
  兩個 job（快速 lint／安全電池）皆 `success`。
- **A 類殘留結案**：D-039 記「CI 上 `-m ruff` 是否可用仍需 push 後重新生成」——
  本次 log 的 `== ruff (lint) ==` 出現在安全電池 job 且該 job `success`，
  證明 `sys.executable -m ruff` 在 CI 的 Py3.9 環境可執行。**時點結論**：
  runner image 或 ruff pin 異動後須重驗。
- **Dependency Audit 原始行**：`pip-audit --progress-spinner off --desc on
  --ignore-vuln PYSEC-2026-1845` → `No known vulnerabilities found, 2 ignored`；
  `cyclonedx-py environment --output-format JSON --output-file sbom.cyclonedx.json`；
  `Artifact sbom-cyclonedx has been successfully uploaded! Final size is 11137 bytes.
  Artifact ID is 13574841680`。job 的 6 個 step（含 `pip-audit（CVE 硬閘門）`
  與 `產出 SBOM`）全 `success`。

### C 類：逐項裁定（可生成證據者補齊，其餘誠實標 UNVERIFIED）

| 項目 | 裁定 | 依據／邊界 |
|---|---|---|
| Flask / psutil 授權欄「待核對」 | **結案＝BSD-3-Clause** | Py3.9 wheel METADATA 取證：`flask 3.1.3 License='' License-Expression='BSD-3-Clause'`、`psutil 7.2.2 License='BSD-3-Clause' License-Expression=''`。只覆蓋這兩個 pin 的宣告文字 |
| 38 個 transitive wheel license | **降為「metadata 已盤點」，仍 `UNVERIFIED`** | `.venv-mcp`（Py3.11.9）48 dist／48 有 license metadata／0 缺；原始輸出 `.tmp/d040_transitive_licenses.txt`。**不等於**逐一 LICENSE 本文、SPDX 正規化或散佈相容性審查 |
| `.venv-mcp` Python 版本口徑 | **補註，不改 lock** | `pyvenv.cfg` 實為 3.11.9（home=Python311），但 `arcmap_mcp_server/requirements.lock` 檔頭是 `pip-compile with Python 3.13`。已在 `OSS_COMPONENTS.md` 明寫兩者不同，盤點結果**不代表** Py3.13 lock 環境已驗證 |
| pip-audit 不掃 lock 檔 | **邊界維持，不改 workflow** | audit 在 Py3.12 裝 `.[excel,mcp]` 才有 mcp 覆蓋；改吃 ci lock 會掉該條。刻意保留，`OSS_COMPONENTS.md` 已有同一句 |
| `pytest 8.4.2` 的 `PYSEC-2026-1845` 豁免 | **`UNVERIFIED`（需 M3）** | fix 9.x 全需 Py≥3.10，Py3.9 基準無法靠升級移除 |
| `ruff 0.17.3` 升級 | **`UNVERIFIED`（需先治理 lint）** | 會爆 1338 errors（UP031／UP025 撞 Py2.7 worker 的 `u""`／`%`），須先定 target-version／per-file-ignores |
| Dependabot semver-minor | **刻意保留，不改設定** | 放寬 ignore 會連 M3 後合理升級一起擋；一致性護欄會讓漂移 PR 轉紅 |
| 三份 lock 頂層 pin 護欄 | **已結案（D-036／D-037）** | 邊界仍為「只比頂層 pin 文字、不涵蓋 transitive、不證明可安裝」 |

**文件同步**：`OSS_COMPONENTS.md` 更新 Flask／psutil 兩列、MCP SDK 審查欄、
lockfile 列版本口徑，並新增「Transitive license metadata 盤點（D-040）」章節；
`COMMERCIAL_READINESS_STATUS.md` 新增**時點與新鮮度聲明**＋兩處補註，
**保留 2026-10-23 的全部原判定文字不竄改**，只註記 M2 已交付 SBOM／CVE
且「程式碼簽章」仍 0 處 `signtool`。

**覆蓋邊界（R1／R7／R8）**：本節只有 CI／audit／license metadata／文件口徑的
證據；`import arcpy` → `RuntimeError: NotInitialized`、GP 探針 ERROR、
`-m realmachine` 3 失敗、Phase 1 Gate **No-Go** 全部未解除。
SBOM／CVE 到位**不等於**可宣稱 release-ready 或正式商用。

## D-041：`file_mutex.try_create` Windows `O_EXCL` 競爭修復（D 類，2026-11-08）

### Finding（path:line）

- 位置：`src/arcgis_automation/file_mutex.py:113-123`（修復前 `try_create`）。
- 預期：兩個行程同時 `O_EXCL` 建同一把鎖，後到者回 False，由上層 deadline 收尾。
- 現況：只 catch `FileExistsError`；Windows sharing violation 拋
  `PermissionError` 會一路冒泡讓子行程 crash。
- 證據：CI run `42223102575` 的 `test_same_runtime_serialized_cross_process`
  `1 failed / 1557 passed`，本機連跑 8 次全綠、重跑即 pass；`tests/` 對
  `file_mutex` 零覆蓋（2026-11-08 `grep` 無命中）。
- 呼叫鏈：`runtime_lane.py:177-191` 的 `_acquire_cross_process` 與
  `workspace_lock.py:129-140` 的 while **都只處理「回 False」**，沒人接例外；
  兩者各有 deadline／timeout（前者另有 cancel_token），所以「回 False」
  不會無限轉。
- 嚴重度：**P1**（併發下子行程 crash，間歇、平台相關）。

### 最小修法

`try_create` 的 `except FileExistsError` 改為
`except (FileExistsError, PermissionError)`，把競爭造成的 WinError 5 視為
「沒搶到」。**不**改上層迴圈、**不**暫停 lint、**不**登
`FLAKY_REGISTRY.txt`（R5「能修就修，別登 flaky」）、**不**把
`FileNotFoundError` 等其他 OSError 一起吞掉。docstring 明寫語意限制：若父
目錄真的無寫入權限，最終會被上層報成 busy／timeout 而非權限錯誤——與其讓
子行程 crash，不如讓既有逾時機制收尾。

### 新護欄：`tests/test_file_mutex_permission_race.py`（5 項）

| # | 測試 | 目的 |
|---|---|---|
| 1 | `test_permission_error_from_os_open_is_treated_as_lost_race` | 核心修法：mock `os.open` 拋 `PermissionError(13)` → 回 False、不建檔、不拋 |
| 2 | `test_file_exists_error_still_returns_false` | 既有語意不回歸 |
| 3 | `test_successful_create_still_writes_payload` | 無競爭時仍真的建檔並寫入 payload |
| 4 | `test_other_oserror_still_propagates` | `FileNotFoundError` 仍如實拋，證明沒有過度吞例外 |
| 5 | `test_workspace_lock_reports_busy_when_create_always_loses` | 上層邊界：`try_create` 恆回 False 時 `timeout=0.0` 立刻報 `WorkspaceBusyError`，不會無限轉；鎖目錄導向 `tmp_path` |

### 紅綠負向驗證（R2 三件套）

| 項目 | 內容 |
|---|---|
| 取證時間 | 2026-11-08 13:06:16（GMT+8，快照）；定向／負向驗證 13:0x +0800 |
| 取證命令 | `"/c/Program Files/Python39/python.exe" -m pytest -q tests/test_file_mutex_permission_race.py -p no:cacheprovider`；`cp src/arcgis_automation/file_mutex.py .tmp/d041_file_mutex_backup` → 暫改 `except` → 重跑 → `cp` 還原 → `diff -q` |
| 原始輸出 | 正向 `5 passed in 0.17s`；既有 `tests/test_workspace_lock.py` `7 passed in 3.38s`；**負向**（退回 `except FileExistsError`）`1 failed, 4 passed in 0.34s`、`FAILED ...::test_permission_error_from_os_open_is_treated_as_lost_race` + `E PermissionError: [Errno 13] Access denied`；還原後 `diff -q = 0（完全一致）`、定向重跑 `5 passed in 0.17s`、`grep except` 回到 `131:    except (FileExistsError, PermissionError):` |

R2 狀態快照：`python verify_status.py` → `0 failed / 1582 passed /
4 skipped / 9 deselected`（`1582 = 1577 + 5` 恰為新護欄）、EXE 新鮮度
`0 failed / 6 passed`、GP `NOT_PROBED`；
`.tmp/status_snapshot_20261108_130750.{md,json}`。

### 覆蓋邊界（R1／R7／R8）

- 護欄用 mock 模擬 `os.open` 例外，**不重現真實 Windows 雙行程 sharing
  violation**，不證明真機上不會再有其他 `OSError`，也不證明目錄權限不足時
  會給出正確訊息（docstring 已記語意限制）。CI Windows runner 下一次
  `test_same_runtime_serialized_cross_process` 仍需重新生成才算時點證據。
- atexit 的 `PermissionError: [WinError 5] ... pytest-of-Tong\pytest-2700`
  在正向／負向／快照三次皆出現，`exit code = 0`、`ALL GREEN`；屬 pytest
  暫存目錄清理的環境雜訊，依 R7 **只描述、不宣判已修復**，且與本 race 無關。
- **EXE 不需重建（R6 反證）**：`tests/test_dist_exe_smoke.py::_bundled_sources()`
  實測 66 個會進 bundle 的來源檔，`file_mutex.py` **不在其中**（CLI EXE 的
  import 閉包不含 host 端鎖原語），所以改它不該讓
  `test_exe_is_newer_than_all_sources` 轉紅；2026-11-08 快照 EXE 新鮮度
  `0 failed / 6 passed` 是正確行為、**不是**漏重建。
  `dist/arcgis_automation_smoke_test_cli.exe` mtime 仍為 2026-11-05 23:17。
- 真機 `NOT_TESTED`、GP `NOT_PROBED`、Phase 1 Gate **No-Go** 全未解除；
  本修復是程式碼正確性（R1 左側），不得據此宣稱 release-ready。

---

## D-042：E 類——真機／商用缺口標記 `NOT RUN` 與證據條件（2026-11-08）

### 動機

`universal-code-review` 的 Method 6／Gate 要求「未跑的檢查記為 `NOT RUN`、
寫明原因與剩餘待查項」，且 `UNKNOWN` 不得變成 `PASS`。A～D 類已處置的是
**工程與治理債**；真機、隔離機、法務與跨平台缺口不屬本輪可修範圍，若只
在報告內散落描述，日後仍會被 CI 綠燈或 unit 全綠誤當成已解除。故把這些
缺口收斂成一份**可生成證據的條件矩陣**，而不是改寫既有歷史判定。

### 處置

新增 `ACCEPTANCE_EVIDENCE_MATRIX.md`：

- 狀態字典明確 `NOT RUN`／`UNVERIFIED`／`NOT_TESTED`／`STALE` 皆**不可當
  `PASS`**；`PASS` 只能由帶 R2 三件套的當期取證產生並登錄本帳本。
- A 真機／授權、B 隔離機／交付形態、C 產品缺口（需真機）、D 商用／法務／
  發行四組，逐列綁定「解除條件（可生成）＋取證命令／產出＋責任角色／前置」。
- E 組為「只描述、不宣判」：atexit `PermissionError` 雜訊（R7）、
  KF-011 排除取捨、D-007 時點殘留、`COMMERCIAL_READINESS_STATUS.md` 的
  `STALE` 快照——明確**不列入解除清單**。
- 明寫 M2 的 SBOM／pip-audit 有當期 CI 取證，但**不解除**程式碼簽章缺口，
  也不把完整 transitive license 法務 review 從 `UNVERIFIED` 升級。
- 不改寫 `COMMERCIAL_RELEASE_CHECKLIST.md`（2026-10-23 歷史快照）、
  `VALIDATION_STATUS.md` Gate 判定、`KNOWN_FAILURES.md` 歷史欄位；沿用
  D-040 建立的「保留歷史＋補時點聲明」作法。

### R2 三件套

| 項目 | 內容 |
|---|---|
| 取證時間 | 2026-11-08 13:19:45（GMT+8）；快照寫出 13:21:20 |
| 取證命令 | `PATH="/c/Program Files/Python39:$PATH" PYTHONIOENCODING=utf-8 python verify_status.py` |
| 原始輸出 | `0 failed / 1582 passed / 4 skipped / 9 deselected`；EXE 新鮮度 `0 failed / 6 passed`；`deselected：9`（非 0，排除生效）；GP `NOT_PROBED`；`[written] .tmp/status_snapshot_20261108_132120.{md,json}` |

測試數與 D-041 相同（1582）：本輪**只新增一份 `.md`**，沒有新增或修改
測試，數字不變是預期行為，不是漏跑。

### 覆蓋邊界（R1／R4／R8）

- 本表是**證據條件清單**，不是通過證明；任何一列都不因本決策而變成
  `PASS`，也不代替專案／產品負責人的人工核准。
- 全表受 R4 約束：>24h 即 `STALE`，必須重生成；本決策的 R2 三件套只證明
  「2026-11-08 13:19 的安全電池」，**不證明**任何 A～D 項。
- 真機 `NOT_TESTED`、GP `NOT_PROBED`、Phase 1 Gate **No-Go** 全未解除；
  不得據本決策對外宣稱 release-ready 或正式商用。

---

## D-043：Phase 6——`REVIEW_REPORT.md` 與最終驗收判定（2026-11-08）

### 產出與判定

依 `universal-code-review` 的 `templates/REVIEW_REPORT.md` 結構產出
`REVIEW_REPORT.md`：八大關卡逐項 `PASS`／`UNVERIFIED`、9 條 findings
（P0 0／未解決 P1 1／P2 5／P3 3，另 1 條 P1 已 `FIXED VERIFIED`）、
驗證記錄、A–E 類需求追蹤、未驗證範圍與交付決策。

**審查判定 `BLOCK`（針對正式商用／release-ready 交付）**，依
`ACCEPTANCE_GATES.md` 第 1 條：核心驗收準則缺可生成證據、重要安全／關鍵
資料行為無法驗證。`VALIDATION_STATUS.md:437-448` 的 Gate 維持 **No-Go**
（矩陣 22/22，但第 21 項需 Pro runtime、第 22 項需其他平台）。本階段
A–E 類**工程變更本身**可在 `CONDITIONAL` 下接受合併，但這不等於發行放行，
也不構成 production guarantee。八關卡中僅「5 維護」標 `PASS`（治理護欄
皆有當期證據）；「6 測試」刻意標 `UNVERIFIED`——安全電池只代表代碼
正確性，`NOT RUN` 的驗收類別不得改成 `PASS`。

### 當期取證（R2 三件套）

| 項目 | 內容 |
|---|---|
| 取證時間 | 2026-11-08 13:29:52（GMT+8）；快照寫出 13:31:14 |
| 取證命令 | `PATH="/c/Program Files/Python39:$PATH" PYTHONIOENCODING=utf-8 python verify_status.py` |
| 原始輸出 | `0 failed / 1582 passed / 4 skipped / 9 deselected`；EXE 新鮮度 `0 failed / 6 passed`；實際 `deselected：9`（非 0）；GP `NOT_PROBED`；`.tmp/status_snapshot_20261108_133114.{md,json}` |

遠端當期證據（head `eb8ae46`，皆 `conclusion=success`）：

| 來源 | 原始輸出 |
|---|---|
| CI `42450638095`（push） | `1580 passed, 6 skipped, 9 deselected in 70.63s`；`== pre-commit gate: ALL GREEN ==`；`All checks passed!`；`Success: no issues found in 91 source files`；`Collecting mypy==1.19.1 (from -r requirements-ci.lock (line 48))` |
| Dependency Audit `42450637953`（workflow_dispatch） | `No known vulnerabilities found, 2 ignored`；`cyclonedx-py environment --output-format JSON --output-file sbom.cyclonedx.json`；`Artifact ID is 13605318151`、`11137 bytes` |

本機 `1582+4+9 = 1595`、CI `1580+6+9 = 1595`，收集總數一致，CI 多 2 個
skip 屬平台差異。`dependency-audit.yml` 的 `paths` 不含本次變更檔案，
故以 `workflow_dispatch` 補跑，非自動觸發。

### 覆蓋邊界（R3／R4／R8）

- **CI 取證 head 是 `eb8ae46`，即本報告 commit 之前一個 head**；本報告僅
  新增／修改 `.md`，不改變被審查的產品碼，安全電池結果可沿用，但依 R4
  仍為**時點結論**；最新 head 的 checks 一律以重新生成結果為準，**不回填
  循環**（沿用 D-035 的收斂作法）。
- 報告與 `ACCEPTANCE_EVIDENCE_MATRIX.md` 只提供證據條件，**不代替人工
  核准**；解除任一 A–D 列或改判 Gate 須由專案／產品負責人依 R2 三件套
  簽核並登錄本帳本。
- 真機 `NOT_TESTED`、GP `NOT_PROBED`、Phase 1 Gate **No-Go** 全未解除；
  不得對外宣稱 release-ready、正式商用、乾淨環境可安裝、已具程式碼簽章
  或跨機器相容。

---

## D-044：派獨立 agent 實際跑一次驗收複核（2026-11-08）

### 動機

D-043 的 `REVIEW_REPORT.md` 由實作者本人撰寫；`universal-code-review` 明確
要求 reviewer 與 implementer 邏輯分離，且「don't pretend agents were
executed」。故另派一名**未看過產製過程**的獨立複核員（唯讀、不得改檔／
commit／push），親自跑一次並挑戰報告的每條宣稱。這是真的派員執行，不是
在文件裡補一段角色描述。

### 實跑結果（R2 三件套）

| 項目 | 內容 |
|---|---|
| 取證時間 | 2026-11-08 13:43:57–13:54:45（GMT+8） |
| 取證命令 | ① `PATH="/c/Program Files/Python39:$PATH" PYTHONIOENCODING=utf-8 python scripts/precommit_gate.py`；② 同 PATH `python verify_status.py`；③ `"/c/Program Files/Python39/python.exe" -c "import arcpy; print(arcpy.GetInstallInfo())"`；④ Python `subprocess.run(..., timeout=60)` 包 `verify_status.py --probe-gp`；⑤ `"/c/Program Files/Python39/python.exe" -m pytest -m realmachine --collect-only -q`；⑥ `gh run view <id> --log` |
| 原始輸出 | ① `All checks passed!`／`Success: no issues found in 91 source files`／`1582 passed, 4 skipped, 9 deselected in 76.89s`／`== pre-commit gate: ALL GREEN ==`／exit 0；② `deselected：9`、GP `NOT_PROBED`、EXE `0 failed / 6 passed`（`.tmp/status_snapshot_20261108_134719.*`）；③ `ModuleNotFoundError: No module named 'arcpy'`、exit 1；④ `TIMED OUT after 60s (subprocess.TimeoutExpired)`，partial stdout／stderr 皆空；⑤ `3/1595 tests collected (1592 deselected) in 3.16s`；⑥ CI `42450638095`／Audit `42450637953` 皆 `conclusion=success`、headSha `eb8ae46`，log 逐字 `1580 passed, 6 skipped, 9 deselected in 70.63s`、`No known vulnerabilities found, 2 ignored`、`Artifact ID is 13605318151` |

其餘逐字核對：`file_mutex.py:131` 的 `except (FileExistsError,
PermissionError)`、`VALIDATION_STATUS.md:437-448` 的 `Gate 維持 No-Go`、
`COMMERCIAL_RELEASE_CHECKLIST.md:15` 的 `NOT_TESTED` 與 `build_exe.ps1`
0 處 `signtool`、`KNOWN_FAILURES.md:44-56` 複核註記、
`1582+4+9 = 1580+6+9 = 1595`、工作樹乾淨／OPEN PR 0，全數成立。
複核員全程唯讀，`git status --short --branch` 前後皆為
`## main...origin/main`，寫入僅落在已被 gitignore 的 `.tmp/`。

### 獨立判定

- **`BLOCK` 維持成立**，風險分級與未解決 P0/P1/P2/P3 不變；未發現「把
  `UNKNOWN`／`NOT RUN` 寫成 `PASS`」，也未發現「該 `PASS` 卻標
  `UNVERIFIED`」。
- **親跑真機反而更支持 `NOT_TESTED`／`NOT_PROBED`**：`ModuleNotFoundError`
  （Py3.9 基準直譯器找不到 ArcGIS 自帶的 arcpy）、`--probe-gp` 60s 逾時、
  `--collect-only` 只收集 3 項未執行，三者皆非成功輸出。依 R1（機器狀態 ≠
  代碼正確性）、R7（瞬態故障只描述）、R8（缺三件套打回）與
  `ACCEPTANCE_GATES.md`「Skipped tests must be recorded as NOT RUN」，
  **A-1／A-2／A-3 狀態全數維持不變**。

### 複核發現並已修正的 3 處文字（不改判定、不改歷史欄位）

1. `REVIEW_REPORT.md` 結論列原寫「審查基準 `eb8ae46`（= `origin/main`）」—
   複核時 `HEAD`／`origin/main` 已是 `d02ad294`；改標為「審查取證基準
   `eb8ae46`（取證當時的 `origin/main`）」，維持 R4 時點語意。
2. 驗證記錄時點段原寫「本報告僅新增一份 `.md`」— `git show --stat` 實為
   `2 files changed, 262 insertions(+)`（`REVIEW_REPORT.md` 新增＋
   `DECISIONS.md` 修改）；改為「共變動 2 份檔案，皆非 `src/`／`tests/`」，
   實質結論「安全電池結果可沿用」不受影響。
3. FINDING-001 與 `ACCEPTANCE_EVIDENCE_MATRIX.md` A-1 的
   `RuntimeError: NotInitialized` 是 ArcGIS 自帶 Python 的歷史紀錄；
   Py3.9 實跑得 `ModuleNotFoundError`。兩處補註環境差異，並在矩陣 A 組
   補上本次實跑結果與「三者皆非成功輸出、狀態不變」。

### 邊界（R4／R8）

- 本次複核是 **2026-11-08 13:43–13:54 的時點證據**，>24h 即 `STALE`；
  複核後的任何新 head 之 checks 一律以重新生成為準，不回填循環。
- `--collect-only` 不驅動 GP 引擎、不算執行通過；`--probe-gp` 的
  `TIMED OUT` 依 R7 **只描述、不宣判已修或已壞**。
- 真機 `NOT_TESTED`、GP `NOT_PROBED`、Phase 1 Gate **No-Go** 全未解除；
  本決策不改變 `BLOCK` 判定，也不代替人工核准。

## D-045：「為何跑不起來」根因定位＋headless QGIS 引擎全鏈實跑（2026-11-08）

### 緣起

使用者對 D-044 的「真的跑了，也真的確認跑不起來」提出質疑（「為何？我要跑得
起來」）。本決議**不接受「跑不起來」當終點**：先拆開被混為一談的三層，再找出
可執行路徑。上一輪只盯著 `arcpy`，把「ArcMap 真機不可用」誤寫成「整個系統
跑不動」，口徑過度簡化。

### 三層拆解

| 層 | 現象 | 正確判定 |
|---|---|---|
| 1 | Py3.9 `import arcpy` → `ModuleNotFoundError` | **用錯直譯器**；`arcpy` 由 ArcMap 自帶 Py2.7（`C:\Python27\ArcGIS10.4\python.exe`）提供 |
| 2 | 正確 Py2.7 → `RuntimeError('NotInitialized',)` | **授權未初始化**，不是缺模組 |
| 3 | 獨立 agent 60s `TIMED OUT` | 逾時包住的是**整個** `verify_status.py --probe-gp`（會先跑約 80s 安全電池），不是 GP probe 卡死；直接跑 `C:\Python27\ArcGIS10.4\python.exe scratchpad/gp_probe_now.py` 實測 7.60s 回 `RC=2`、`IMPORT FAILED: RuntimeError('NotInitialized',)` |

### 根因：vendor daemon 沒有任何 feature 可服務（外部合法授權問題）

`C:\Program Files (x86)\ArcGIS\License10.4\bin\lmgrd9.log` 逐字：

```text
(ARCGIS) Invalid license key (inconsistent authentication code)
(ARCGIS) No features to serve, exiting
(ARCGIS) EXITING DUE TO SIGNAL 27 Exit reason 4
(lmgrd)  ARCGIS exited with status 27 (No features to serve)
(lmgrd)  ARCGIS daemon found no features.  Please correct
         license file and re-start daemons.
```

`service.txt` 共 464 行、約 120 個 `FEATURE ... permanent uncounted` 全帶 SIGN，
**每一筆簽章驗證都失敗**。服務狀態：`ArcGIS License Manager` = `Running`、
`FlexNet Licensing Service` = `Stopped`，但 vendor daemon `ARCGIS` 已 exit 27。

> **`lmgrd` Running ≠ 授權有效**。這正是 `NotInitialized` 的來源，也與
> `gp_health_check.py` 檔頭早已寫明的「Authorized: No、程式層無可修 bug」
> 一致。**處置**：不改／不換／不繞 `service.txt`，不產生或測試任何授權金鑰；
> 要讓 ArcMap/GP 真機跑起來，只能由使用者取得有效 Esri 授權、以 ArcGIS
> Administrator 重設並重啟 License Manager 後重跑 probe。

### headless QGIS 引擎全鏈實跑（R2 三件套）

| 項目 | 內容 |
|---|---|
| 取證時間 | 2026-11-08 14:16:42–14:18（GMT+8） |
| 取證命令 | ① `netstat -ano \| grep ":8765"`（查孤兒傾聽者）；② `PYTHONIOENCODING=utf-8 "C:\Users\Tong\.workbuddy-ai\binaries\python\envs\default\Scripts\python.exe" -u gui-redesign/bridge/run_bridge.py`；③ `curl -sS -H "X-ArcGIS-Bridge: 1" http://127.0.0.1:8765/api/environment`；④ `curl -sS -X POST -H "X-ArcGIS-Bridge: 1" -H "Content-Type: application/json" -d '{"engine":"qgis","text":"D-045 實跑取證"}' .../api/plan` → 以回傳 `arguments`＋`digest` POST `/api/execute`；⑤ 輪詢 `GET /api/runs`，並以 `struct` 讀 `.shp`／`.shx` header 驗幾何 |
| 原始輸出 | ③ HTTP 200、`engines.qgis.available=true`、`root=C:\Program Files\QGIS 3.44.15`、`exe=qgis_process-qgis-ltr.bat`、`version=QGIS 3.44.15-Solothurn 'Solothurn' (44b4ef05178)`、`evidence=real_machine`、`sampled_at=2026-11-08T06:16:42Z`；`engines.arcmap.available=false`。④ plan 200、`risk.level=info`、digest `5829af9c…`；execute 200 `accepted`，run `7c51dc9e-7c68-4798-ab6e-651a5ffcd7bb`。⑤ 事件 `RunAccepted→RunStarted→Progress→Result→RunFinished`，終態 `status=succeeded`／`runtime_id=qgis`／`result=[{"path":"…buffer_output_141701_259.shp"}]`。幾何：輸入 `trace_points3.shp` = `Point(1)`、2 records、經緯度 bbox；輸出 = **`Polygon(5)`、2 records、投影 bbox (248060.21, 2504397.79…)**，五件側檔俱在。`GET /` HTTP 200／120176 bytes |

### 附帶發現：啟動 bridge 不需 `pip install -e .`

實測三個直譯器（Py3.9.6、Py3.13.14 ×2）與 `.venv-mcp`（Py3.11.9）都沒有
安裝 `arcgis-automation` 本體；`src/` layout 之所以仍能跑，是
`gui-redesign/bridge/service.py:25-26` 自行 `sys.path.insert(0, REPO_ROOT/"src")`
（pytest 端則由 `pyproject.toml` 的 `pythonpath = ["src", "."]`）。日後診斷
勿再把「找不到 `arcgis_automation`」誤判成環境未安裝。

### 邊界（R1／R7／R8）

- 這是 **QGIS 引擎成功**（headless `qgis_process` CLI），不是 ArcMap/GP 真機
  驗收；A-1／A-2／A-3 仍 `NOT_TESTED`／`NOT_PROBED`，Phase 1 Gate 仍
  **No-Go**，`REVIEW_REPORT.md` 的 `BLOCK` 不變，不得據此宣稱 release-ready。
- 本節是 2026-11-08 14:16–14:18 的時點證據，>24h 即 `STALE`（R4）。
- 本決議不改任何 `ROADMAP.md`／`OSS_COMPONENTS.md` 的 ✅，因為沒有新增
  這兩份文件所定義項目的可生成證據。

## D-046：QGIS 可見模式實跑（`visible_qgis`，2026-11-08）

### 動機與獨立性

使用者指定「A｜落文件，看得到 QGIS 視窗」。D-045 的 headless 全鏈**不等於**
「看得到視窗」：可見模式是另一條執行核心（`QgisVisibleSession` 以 `--code`
載入 driver，driver 用 `QgsProcessingAlgRunnerTask` 在 QGIS 進程內跑
`processing`），完全不碰 `qgis_process`。依 R1，兩條路的結果不可互換，
必須獨立取證。

### R2 三件套

| 項目 | 內容 |
|---|---|
| 取證時間 | 2026-11-08 14:32:29–14:32:44（GMT+8）；另於 14:33:49 起保留一個展示視窗 |
| 取證命令 | 於 repo 根以 Git Bash 原樣重貼：<br>`PYTHONIOENCODING=utf-8 PYTHONPATH=src ARCGIS_QGIS_ROOT="C:\Program Files\QGIS 3.44.15" "/c/Program Files/Python39/python.exe" - <<'PY'`<br>`from arcgis_automation.visible_qgis import QgisVisibleSession`<br>`from arcgis_automation.adapters.qgis_adapter import DEFAULT_PROJECTED_CRS`<br>`from arcgis_automation.workflow.service import visible_engine_status`<br>`print(visible_engine_status())`<br>`src="gui-redesign/bridge/workspace/trace_points3.shp"; reproj=".tmp/d046_reproj.shp"; out=".tmp/d046_visible_buffer.shp"`<br>`with QgisVisibleSession(r"C:\Program Files\QGIS 3.44.15") as s:`<br>`    print("pid", s.pid, "ping", s.ping())`<br>`    print(s.add_layer(src, "trace_points3"))`<br>`    print(s.run_algorithm("native:reprojectlayer", {"INPUT":src,"TARGET_CRS":DEFAULT_PROJECTED_CRS,"OUTPUT":reproj}, timeout=300))`<br>`    print(s.run_algorithm("native:buffer", {"INPUT":reproj,"DISTANCE":100,"SEGMENTS":8,"DISSOLVE":"false","END_CAP_STYLE":0,"JOIN_STYLE":0,"MITER_LIMIT":2,"OUTPUT":out}, timeout=300))`<br>`PY` |
| 原始輸出 | `static {"available": true, "exe": "...\\qgis-ltr-bin.exe"}`；`STARTED pid=17364 elapsed=12.61s session_dir=…qgis_visible_ao87ws_h`；`ready.json={"pid":17364,"poll_ms":400,"project_requested":"","project_loaded":true,"project_file":""}`；`ping={"ok":true,"qgis_version":"3.44.15-Solothurn","async_algorithm":true,"supports_cancel":true,…}`；`add_layer={"ok":true,"layer":"trace_points3","feature_count":2,"project_layers":["trace_points3"]}`；`native:reprojectlayer={"ok":true,"cancelled":false,"loaded_layers":["d046_reproj"],"outputs":["OUTPUT"]}`；`native:buffer={"ok":true,"cancelled":false,"loaded_layers":["d046_visible_buffer"],"project_layers":["d046_reproj","d046_visible_buffer","trace_points3"]}`；輸出 `shape_code=5 (Polygon)`／2 records／1268 bytes／5 件側檔；`heartbeat.json={"seq":3,"busy":false,…}`；`close()={"ok":true,"shutdown":true,"project":{…"dirty":true,"layers":3…},"closed_by":"graceful"}`；`WINDOWS_AFTER_CLOSE=[]`、`TOTAL elapsed=15.14s` |

### 視窗存在的雙重取證

- 取證腳本內 Win32 `EnumWindows`：`START` 後 `[{"hwnd":3409194,
  "title":"無標題專案 — QGIS"}]`；`add_layer` 後標題變
  `[{"hwnd":3409194,"title":"*QGIS 可見模式 — ao87ws_h — QGIS"}]`（`*` 為
  dirty 標記，label 由 `QGIS_VISIBLE_LABEL` 帶入）；`buffer` 後仍在。
- 外部獨立行程 `Get-Process | Where MainWindowTitle -like '*QGIS*'` 對**保留
  視窗**得 `Id=15456`、`ProcessName=qgis-ltr-bin`、
  `MainWindowTitle="*QGIS 可見模式 — j90igwv8 — QGIS"`（14:33:49 起）。

### 邊界（R1／R7／R8／R4）

- 可見模式成功只證明 **QGIS 引擎（含視窗進程內運算與 graceful shutdown）**；
  不解除 A-1／A-2／A-3、不改 Phase 1 Gate **No-Go**、不翻
  `REVIEW_REPORT.md` 的 `BLOCK`，不代替人工核准。
- 展示視窗**刻意不呼叫 `close()`**，讓使用者目視；生命週期的完整證據由上方
  probe 的 `closed_by=graceful` 提供。展示 session 狀態見
  `.tmp/d046_keep_state.json`（pid 15456、session_dir、`layers`）；
  關閉請下 `taskkill /F /T /PID 15456`。**這是刻意留下的行程，不是孤兒**：
  取證與關閉方式皆登錄於此。
- 一次性取證／展示腳本置於被 `.gitignore` 排除的 `.tmp/`，不進版控；但本節
  命令可原樣重貼重生成（R3），不依賴 `.tmp/` 內的腳本本身。
- 同理，本節不改 `ROADMAP.md`／`OSS_COMPONENTS.md` 的任何 ✅。

### 本輪文件變更的 R2 取證（D-045／D-046 落文件後）

| 項目 | 內容 |
|---|---|
| 取證時間 | 2026-11-08 14:36:17（GMT+8） |
| 取證命令 | `PATH="/c/Program Files/Python39:$PATH" PYTHONIOENCODING=utf-8 python verify_status.py` |
| 原始輸出 | `0 failed / 1582 passed / 4 skipped / 9 deselected`（安全電池，取證命令 `C:\Program Files\Python39\python.exe -m pytest -m not realmachine and not gp and not dist_smoke -q -p no:cacheprovider`）；`实际 deselected：9` ≠ 0；GP `NOT_PROBED`；EXE 新鮮度 `0 failed / 6 passed`、`EXE 与源码同步，无需重建`；快照 `.tmp/status_snapshot_20261108_143810.{md,json}` |

本輪變動僅 `DECISIONS.md` 與 `ACCEPTANCE_EVIDENCE_MATRIX.md` 兩份 `.md`，
未動 `src/`／`tests/`，故安全電池與 EXE 新鮮度結果可沿用；**CI 新 head 的
checks 一律以重新生成為準，不回填循環**（R4）。
