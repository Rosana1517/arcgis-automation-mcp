# 宣判卫生协议（VERDICT HYGIENE PROTOCOL）与防复发计划

**日期**：2026-10-26
**工作流**：流程/纪律整改（对应工程保障「技术债 / 流程」维度）
**参与成员**：工程督导（Zhen，主理人）拟定；本文件为可落地规范，非一次性报告。
**触发**：用户反馈"之前的宣判太断言，很多没解决却显示解决"，且**此状况频繁出现**。

---

## 📌 TL;DR

- 反复过断言的根因不是某人粗心，而是**缺少把"机器状态"与"代码状态"分开、以及把"状态生成"替代"状态断言"的机制**。
- 本计划交付 3 个 durable 工件（均已落地、零回归风险）：
  1. `verify_status.py` —— 随时再生**带时间戳、带取证命令**的状态快照，取代人工宣称。
  2. `tests/FLAKY_REGISTRY.txt` —— flaky 隔离注册表，不计入"全绿"。
  3. 本协议（VERDICT HYGIENE PROTOCOL）—— 八条铁律，纳入 review 门。
- 此后"pytest 绿不绿？""GP 通不通？"的答案**只能来自 `verify_status.py` 的输出**，不得口头断言。

---

## 🎯 核心结论卡片

| 项目 | 内容 |
|------|------|
| 整体评级 | 🟡 机制已建，待团队执行纪律 |
| 复发风险（建机制前） | 🔴 高（已多次发生） |
| 复发风险（建机制后） | 🟢 低（状态靠生成、靠证据、靠时间戳） |
| 关键工件 | verify_status.py / FLAKY_REGISTRY.txt / 本协议 |
| 建议下一步 | 把本协议第 8 条纳入 PR/review 门；CI 接 verify_status.py |

---

## 🔥 根因（为什么"频繁出现"）

1. **机器瞬态状态被当代码正确性**：GP 引擎卡死→恢复→又卡，每次恢复都被写成"已解决/自愈"。机器状态是**挥发性**的，代码状态才是**可复现**的，两者被混为一谈。
2. **状态宣称不绑定取证**：旧报告写"1039 passed / 0 failed"但不附"取证于 HH:MM、命令、输出"，读者默认它此刻仍成立。
3. **"某时刻绿"被当"现在绿"**：src 改动、EXE 过期、GP 再次卡死都会让旧快照失效，却无人重跑。
4. **flaky 与真实失败混算**：`test_oversized_body_is_413` 偶发失败被当成"红"，或偶发通过被当成"全绿"，口径不稳。

---

## 📜 八条铁律（VERDICT HYGIENE PROTOCOL）

- **R1 机器运行时 ≠ 代码正确性**：GP / ArcGIS 响应性单独成节，只报 `RESPONSIVE as of <ts>` 或 `STUCK/TIMED OUT`，**禁止**"已修复/已解决/自愈"。
- **R2 每条"通过/解决"必须带三件套**：`取证时间 + 取证命令 + 原始输出`。缺任一即视为无效宣称。
- **R3 状态必须"生成"而非"断言"**：统一用 `python verify_status.py` 产出时间戳快照；口头"全绿"不被接受。
- **R4 新鲜度过期**：任何状态快照 > 24h 自动标 `STALE`；review/CI 必须重生成。
- **R5 Flaky 隔离**：已知 flaky 入 `tests/FLAKY_REGISTRY.txt`，**不计入**"全绿"，单列跟踪 + 记录 flake 率。
- **R6 EXE 护栏 literacy**：`dist_exe_smoke` 在改 src 后变红是**预期行为**（护栏要求 EXE 不落后源码），重建即可，**不是回归**；不得用 `touch` 改 EXE 时间戳绕过。
- **R7 瞬态故障只描述、不宣判**：GP 卡死只能记"as of HH:MM 卡死，依赖机器层恢复（ArcMap GUI / 重启 License Manager / Repair）"，不得写"已解决"。
- **R8 审查门**：任何状态宣称缺 R2 三件套或过期（R4），review 必须打回，不得在"未验证"上盖通过章。

---

## 🛠️ 已落地工件

| 工件 | 作用 | 风险 |
|------|------|------|
| `verify_status.py` | 跑全量 pytest（排除 GP wired 测试）+ dist_exe_smoke + 可选 GP 探针，输出带时间戳的 md/json 快照；自动隔离 flaky | 零（不碰 src/、不碰测试逻辑） |
| `tests/FLAKY_REGISTRY.txt` | flaky 注册表，子串匹配隔离 | 零（纯 txt，不被 pytest 收集） |
| 本协议 | 八条铁律 + review 门 | 零 |

### 用法
```bash
# 安全电池（不驱动可能卡死的 GP）
"C:/Program Files/Python39/python.exe" verify_status.py

# 顺带实测 GP 是否恢复（GP 卡时会超时，不会无限挂）
"C:/Program Files/Python39/python.exe" verify_status.py --probe-gp
```
输出落在 `.tmp/status_snapshot_<时间戳>.md` 与 `.json`，可作为"当前状态"的唯一证据源。

---

## ✅ 行动清单（按优先级）

| # | 行动 | 负责角色 | 紧急度 | 预期完成 |
|---|------|---------|--------|---------|
| 1 | 将本协议 R1–R8 纳入 PR/review 清单（缺证据+时间戳打回） | 主理人/Reviewer | P0 | 立即 |
| 2 | CI 接 `verify_status.py`，PR 必须附新鲜快照（或自动生成） | SRE | P1 | 本周 |
| 3 | 提交 `verify_status.py` + `FLAKY_REGISTRY.txt`（当前未提交） | 开发负责人 | P1 | 本周 |
| 4 | `test_oversized_body_is_413` 排期：改护栏为"读完再 413"消除竞态，或加 `@pytest.mark.flaky`/重试；在此之前靠 R5 隔离 | 开发负责人 | P2 | 下版 |
| 5 | 任何"GP 恢复"类宣称改走 `--probe-gp` 实测，禁止凭旧快照宣称 | 全员 | P0 | 立即 |

---

## ⚠️ 已知局限

- `verify_status.py` 默认**不驱动 GP**（避免卡死时挂死）；GP 状态需 `--probe-gp` 显式实测，且超时即判 STUCK，不下"失败"误读。
- 快照不含 `test_realmachine_scripts_wired.py`（驱动 GP）；该测试的真实结果取决于 GP 当下状态，需单独在 GP 恢复后跑。
- 本协议是纪律层，无法替代真机验证；真机验收仍走既有 `realmachine_*` 矩阵。

---

## 📚 数据来源

- 触发上下文：`deliverables/engineering-assurance/incident-gp-engine-hang-2026-10-26.md`（13:37 把 GP 瞬态故障宣判 RESOLVED，后被证伪）
- 本回合诚实核验：`deliverables/engineering-assurance/status-verification-honest-2026-10-26.md`
- 工件：`verify_status.py`、`tests/FLAKY_REGISTRY.txt`

---

> 本报告由工程保障团队 AI 协作生成，关键决策请由人类工程负责人复核。
