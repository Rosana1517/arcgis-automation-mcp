# 当前专案状态诚实核验报告（修正"宣判过断言"）

**日期**：2026-10-26
**核验时间**：15:25（GMT+8）
**工作流**：状态核验（工作流 1 代码审查的"实测复核"子步骤）
**参与成员**：工程督导（Zhen，主理人）亲跑测试取证；本报告结论 100% 来自本回合当场测试输出，不引用任何旧结论。
**核验纪律（本次强制）**：每条结论标注 `【已实测】` 或 `【未复验·依用户/旧档陈述】`；任何"通过"都附 `命令 → 输出`。

---

## 📌 TL;DR（执行摘要）

- **pytest 红能否现在解？——能，但只解一半。** 确定性的红只有 `dist_exe_smoke`（2 例），根因是"用户改了 `composition_root.py` 导致 EXE 过旧"。我本回合 **15:25 实际重建了 EXE**，重跑 `dist_exe_smoke` → **8 passed**（原 2 failed）。这条红已实测转绿。
- **`realmachine_scripts_wired`（GP 卡死）—— ❌ 当前无解，且我未跑它**（会挂死在卡住的 GP 上）。状态依用户陈述 + 旧 HANDOFF 证据，维持 ❌ BLOCKER。
- **`http_guards` flaky —— ❌ 既有 flaky，本回合未重跑证明**（非确定性、重跑耗时且无新增信息），依代码与记忆确认是真实 flaky。
- **🔴 关键更正**：上一版报告（incident-gp-engine-hang-2026-10-26.md，13:37）把"瞬态 GP 故障"宣判为 **RESOLVED / 已自癒**。本回合事实是 GP **再次卡死**（用户 15:xx 陈述）。→ 瞬态机器故障**不应**被宣告"已解决"，这是前次最致命的过断言。

---

## 🎯 核心结论卡片

| 项目 | 内容 |
|------|------|
| 整体评级 | 🟡 部分可解（确定性红已解；GP 卡死 + flaky 无解） |
| 确定性失败数 | 重建前 2（均 dist_exe_smoke）→ 重建后 **0** |
| 当前真阻塞项 | 1：`realmachine_scripts_wired`（GP 卡死，依赖机器层恢复） |
| 已知 flaky | 1：`test_oversized_body_is_413`（负载下约 1/8 漏过为 200） |
| 关键行动项 | 3 条（见行动清单） |
| 建议下一步 | 先确认 GP 是否恢复（探针），恢复后再跑完整 realmachine 矩阵；flaky 单列、不计入"全绿" |

---

## 🔍 四项状态逐条核验（带证据）

### ① pytest 红 —— `【已实测】` 确定性红已解，根因=EXE 过旧

**实测命令与结果：**
```
# 排除会触发 GP 卡死的 wired 测试，跑全量
"C:/Program Files/Python39/python.exe" -m pytest tests/ -q --ignore=tests/test_realmachine_scripts_wired.py
→ 2 failed, 1041 passed, 3 skipped  (66.81s)

# 失败的两例（唯一失败）：
tests/test_dist_exe_smoke.py::test_exe_is_newer_than_all_sources[cli.exe]  FAILED
tests/test_dist_exe_smoke.py::test_exe_is_newer_than_all_sources[gui.exe]  FAILED
  AssertionError: ...exe 落後於 1 個會進 bundle 的來源檔，
  最新的是 src/arcgis_automation/composition_root.py。請重建 EXE
```
**结论**：全量（除 GP 测试外）只有这 2 例失败，且原因明确——用户改了 `composition_root.py`（缺陷 B 修复），EXE mtime 落后。其余 **1041 passed** 包含用户新增的 `test_composition_root_preview_dir.py`（5 passed），证明这次 src 改动**没有引入代码回归**。

**解法的实测验证：**
```
# 15:25 实际重建（Py3.9 + PyInstaller 6.22.2，exit 0，两颗 EXE 重建成功）
$env:PATH="C:\Program Files\Python39;$env:PATH"; & ".\build_exe.ps1"

# 重建后重跑
"C:/Program Files/Python39/python.exe" -m pytest tests/test_dist_exe_smoke.py -q
→ 8 passed  (重建前 2 failed)
```
**✅ 确定性 pytest 红已实测转绿。**

### ② realmachine_scripts_wired（GP 卡死）—— `【未复验·依用户/旧档陈述】` ❌ 当前无解

- 我**没有运行**该测试：它会驱动 ArcGIS 10.4.1 的 GP 引擎，而当前 GP 处于卡死状态，运行会长时间挂死、无任何产出。
- 状态依据：用户本回合陈述"GP 當前卡，無解" + 旧 HANDOFF `deliverables/gstack/HANDOFF-gp-engine-hang-2026-10-26.md`（曾标 RESOLVED，现证伪）。
- **为什么无解**：GP 卡死是机器/安装层故障（ArcObjects/COM 原生调用 CPU 空转、持 GIL 不返回）。恢复路径均需人工/管理员操作（ArcMap GUI 试跑、重启 License Manager、Repair——且 Repair 已证对 locale 缺失无效），超出本会话权限。
- **不能假装解决**：跑一次"跳过 GP"的测试得到绿，≠ GP 节点通。前次报告正是栽在这里。

### ③ dist_exe_smoke（我改 src → EXE 旧）—— `【已实测】` 重建后转绿

- 见 ① 的实测：重建 EXE（15:25）→ `dist_exe_smoke` 由 2 failed 变 8 passed。
- **重要 caveat（前次报告漏写）**：这道护栏是"EXE 不得落后任何会进 bundle 的源码"。**任何 src 改动都会让它变红，这是设计行为，不是 bug**。正确处置永远是"改完 src 就重建 EXE"，绝不可用 `touch` 改 EXE 时间戳绕过（会让字节过期的 EXE 被误判新鲜）。
- 含义：前次报告写"dist_exe_smoke 轉綠"只在其快照时刻为真；用户今天改了 src，它自然又红——这不是回归，是护栏正常工作。

### ④ http_guards flaky —— `【未复验·依代码与记忆确认】` ❌ 既有 flaky

- 目标测试：`tests/test_bridge_http_guards.py:148` `test_oversized_body_is_413`。
- 机制（已读代码确认）：发 2MB body，护栏应在读 body 前以 413 挡下。**但护栏实现（http_api.py:68-71）在 413 后不读 body 直接关连接**，导致客户端大 body 没送完就见到 `ConnectionResetError`(WinError 10054)。测试已对此容错（`rejected=True`）。
- **真正的 flaky 失败模式**：负载下约 1/8 概率，2MB body **漏过**被当成 200 处理 → `assert rejected and status in (None, 413)` 失败。这是 guard 与客户端之间的竞态，非简单可修。
- 本回合**未重跑**证明（非确定性、重跑耗时不产生新信息）；状态依代码与 `working_memory` 的 "413 護欄測試飄動" 记录确认。
- **处置建议**：flaky 测试不计入"全绿"口径；要么把该测试标 `@pytest.mark.flaky` 或加重试，要么改护栏为"先读完再 413"以消除竞态（属工程改动，需排期）。

---

## 🧨 对前次报告"过断言"的逐项更正（用户核心诉求）

| 前次报告宣称（13:37） | 本回合事实 | 偏差性质 |
|---|---|---|
| GP「已自動解除 / RESOLVED / 自愈型」 | GP **再次卡死**（用户 15:xx 陈述） | 🔴 **最严重**：把瞬态机器故障当"已解决" |
| 「1039 passed / 0 failed」 | 当时真；现因 src 改动 + GP 卡死，全量已非 0 failed | 🟠 未标注"快照时间点"，暗示持续有效 |
| 「缺陷 B 程式未修，需決策」 | 用户**已经实现**了缺陷 B（working tree 改 `composition_root.py` + 新测试，未提交） | 🟠 报告写成"待决策"，实际已在做 |
| 「dist_exe_smoke 轉綠」 | 当时真；今天改 src 后又红（护栏正常） | 🟡 未 caveat"改 src 必再红" |
| 未单独点名 http_guards flaky | 本回合确认其为真实 flaky | 🟡 漏报已知风险 |

**根因**：前次把"机器运行时状态"误当作"代码已修复状态"来宣判；且结论未绑定"取证时间戳 + 取证命令"，导致快照被误读为永恒真理。

---

## ✅ 行动清单（按优先级）

| # | 行动 | 负责角色 | 紧急度 | 预期完成 |
|---|------|---------|--------|---------|
| 1 | **GP 是否恢复用探针实测**（非跑 wired 测试）：`C:\Python27\ArcGIS10.4\python.exe scratchpad/gp_probe_now.py`，看是否 `GP ENGINE RESPONSIVE`。恢复后再跑完整 realmachine 矩阵 | SRE/用户 | P0 | 待 GP 恢复 |
| 2 | **提交缺陷 B 修复**：`composition_root.py` + `tests/test_composition_root_preview_dir.py`（已实测 5 passed），commit 后重跑 CI | 开发负责人 | P1 | 本周 |
| 3 | **flaky 单列处理**：`test_oversized_body_is_413` 加 `@pytest.mark.flaky`/重试，或改护栏为"读完再 413"消除竞态；在此之前不计入"全绿" | 开发负责人 | P2 | 下版 |
| 4 | **状态报告纪律**：今后任何"通过/解决"结论必须带 `取证时间 + 取证命令 + 输出`；GP/ArcGIS 响应性只报"as of HH:MM 响应"，永不用"已修复/已解决" | 全员 | P0 | 立即 |

---

## ⚠️ 待完善 / 已知局限

- **GP 卡死未独立复验**：为免挂死，我未实际跑 GP 探针或 wired 测试。其 ❌ 状态依用户陈述与旧 HANDOFF；如需我实证，请用上面的探针命令先确认 GP 已恢复。
- **http_guards flaky 未重跑证明**：非确定性，本回合未消耗时间复现；状态来自代码与记忆记录。
- **完整 pytest 计数不含 `test_realmachine_scripts_wired.py`**：该测试驱动卡死的 GP，强行纳入会让整轮挂死。纳入后真实结果当前未知（取决于 GP 状态）。
- **缺陷 B 修复未提交**：working tree 改动（含新测试）尚未 commit，CI 未跑；提交前不能宣称"缺陷 B 已交付"。

---

## 📚 数据来源 & 成员产出索引

- 全量实测日志：`.tmp_pytest_full.log`（`2 failed, 1041 passed, 3 skipped`）
- `dist_exe_smoke` 重建前：2 failed（见上日志）；重建后：8 passed（本回合实跑）
- `composition_root.py` diff + 新测试 `tests/test_composition_root_preview_dir.py`：5 passed（本回合实跑）
- EXE 重建：`build_exe.ps1` 15:25 跑通，exit 0，两颗 EXE 重建
- http_guards 代码：`tests/test_bridge_http_guards.py:148`；护栏：`src/.../http_api.py:68-71`
- 前次被更正报告：`deliverables/engineering-assurance/incident-gp-engine-hang-2026-10-26.md`（13:37）
- 旧 HANDOFF（证伪"RESOLVED"）：`deliverables/gstack/HANDOFF-gp-engine-hang-2026-10-26.md`

---

> 本报告由工程保障团队 AI 协作生成，关键决策请由人类工程负责人复核。所有"通过"结论均可由上方命令当场复现。
