# 玻璃研究员（glass-researcher）运行时资产与自进化手册

> 本目录是 `glass-researcher` 的**唯一运行时事实源**，也是 genesis 自进化闭环的外部可验证证据库。
> 当前生效规格：**v5（probation）**，部署于 `.opencode/agents/glass-researcher.md`，登记于 `genesis/registry.json`。

---

## 一、这个目录在自进化体系中的位置

```text
genesis（主脑，唯一部署权）
  └─ glass-researcher（研究员，只输出研判与策略，不执行真实交易）
       ├─ glass/framework.md      ← 方法契约 v1.0（probation，只读）
       ├─ glass/skills/           ← 九张 Skill 卡 v1.0（probation，只读）
       ├─ glass/daily/            ← 每日研判报告（v5 起含基本面因子评分表）
       ├─ glass/journal.md        ← 结算台账（唯一事实源，15 列，含规格版本）
       ├─ glass/performance.json  ← 指标账本（幂等重算）
       ├─ glass/research/         ← 方法论调研、数据源实测、F2 历史干跑
       ├─ glass/push/             ← 钉钉播报产物（研判通知 + 复盘简报）
       └─ glass/logs/             ← 日度 pipeline 日志
```

**核心原则**：

1. `journal.md` 是**唯一事实源**，已结算行不回改、不美化。
2. `performance.json` 从 journal 幂等重算，任何时候可重放审计。
3. `framework.md` 与 `skills/` 是**方法资产**，研究员只读使用，无权改写。
4. 所有进化必须走协议：architect 起草 → evaluator 裁决 → PASS 部署 → registry 追加。

---

## 二、当前版本状态

| 资产 | 版本 | 状态 | 说明 |
|---|---|---|---|
| glass-researcher | v5 | probation | 读取 framework + 九卡，输出因子评分表 |
| glass-framework | v1.0 | probation | 三层研判框架：方向先验 / 技术区间 / 入场执行 |
| glass-skills | v1.0 | probation | 九张 Skill 卡，方法层可独立回归 |
| 日度 pipeline | 五段式 | 运行中 | 结算 → 进化 → 研判 → 播报 → 自归档 |

版本链（registry 只追加）：

```text
v1 → v2 → v3 → v4 → v5
```

- v1：初版日线技术面
- v2：两阶段日结 + 15 列台账
- v3：crude-data MCP 接入
- v4：MCP resource 权限修复
- v5：F2 方法层接入（framework + 九卡 + 因子评分表）

---

## 三、日度自进化循环（每工作日 19:30）

```text
① 结算     昨日信号按 L0 规则结算，重算 performance.json
② 进化     差距 → 归因 → 五维度立项（参数/提示词/数据源/技能/MCP）
③ 研判     用当前版本产出下一交易日信号（v5 起含因子评分表）
④ 播报     钉钉双通知：【RSI】研判 + 【RSI】复盘
⑤ 自归档   三道检查（JSON / 敏感扫描 / 变更确认）→ git commit + push
```

**进化铁律**：真正的进化 = 结果距衡量标准持续收窄。文本变漂亮、流程变复杂、版本号变大，都不算进化。

---

## 四、衡量标准

### 交易结果指标（正式台账）

| # | 标准 | 目标值 | 验证方式 |
|---|---|---|---|
| G1 | 按日结算 | 每个交易日产出 daily 报告并结算 | daily/ 文件 + journal 结算行 |
| G2 | 策略胜率 | > 85% | performance.json 的 win_rate，与 journal 逐笔一致 |
| G3 | 入场覆盖 | ≥ 80% | entry_rate = entered/trading_days（严格口径=触发价被触及） |
| G4 | 零扛单 | violation_count = 0 | journal 无止损被触及却未离场条目 |

### 方法质量指标（F3 起上线）

| # | 标准 | 目标值 | 验证方式 |
|---|---|---|---|
| G5 | 方向准确率 | ≥ 60% | 非中性预测 vs 实际涨跌；同步报告 direction_coverage |
| G6 | 区间覆盖率 | ≥ 70% | 预判区间与实际高低点重叠率 + 完整容纳率 |

**小样本纪律**：方向或区间有效样本 < 20 时，只作诊断，不作“结果性进化”宣称。

---

## 五、v5 新增：基本面因子评分表

从 v5 起，每份研判日报在「明日研判」节下包含：

```yaml
因子评分表：库存 / 供给 / 需求 / 基差（各 -2…+2 或 null）
合成结果：score_S / coverage_C / fundamental_direction / confidence
修正器：cost_overlay / positioning_overlay
```

计算规则：

- 权重：库存 30% / 供给 25% / 需求 25% / 基差 20%
- 覆盖率 C < 0.60 → 方向锁中性、置信度锁低
- 缺失或 stale 因子 = null，**不进分子分母**
- 成本、持仓、事件只作修正器，不直接改 S

权威源：`glass/framework.md` §5.1 / §5.2 / §7.1 / §7.2

---

## 六、结算规则（L0 冻结，防口径漂移）

1. **入场判定**：按触发价成交——开盘价已过触发价按开盘价，否则盘中触及按触发价；忽略滑点
2. **离场判定**：止损价触及 → 止损离场（跳空穿越按开盘价成交）；目标价触及 → 目标离场；两者皆未触及 → 收盘平仓
3. **保守原则**：当日高低点同时覆盖止损与目标 → 一律按止损记亏
4. **盈亏（点）**：多头=离场价−入场价；空头=入场价−离场价
5. **扛单违规**：止损条件被触及却未按止损离场 → violation=是
6. **数据缺失日**：计入 trading_days 与 data_missing_days，不计入胜率与入场率分母
7. **记账细则**属 L1 可迭代项，但只允许更保守，不允许更宽松（单向棘轮）

---

## 七、目录结构

| 路径 | 说明 | 更新者 |
|---|---|---|
| `framework.md` | 研判框架 v1.0（方向/区间/执行三层） | genesis（只读资产） |
| `skills/` | 九张 Skill 卡 + README 索引 | genesis（只读资产） |
| `daily/YYYYMMDD.md` | 每日研判报告（六节 + 因子评分表） | glass-researcher |
| `journal.md` | 交易信号台账（15 列，含规格版本） | glass-researcher |
| `performance.json` | 指标账本（幂等重算） | glass-researcher |
| `research/` | 方法论调研、数据源实测、历史干跑 | genesis / evaluator |
| `push/` | 钉钉播报产物（研判 + 复盘） | glass-researcher |
| `logs/` | 日度 pipeline 日志 | pipeline |

---

## 八、审计与回滚

- **评估报告**：`genesis/reports/eval-glass-researcher-v*.md`
- **进化日志**：`genesis/reports/daily-evolve-*.md`
- **版本草稿**：`genesis/variants/glass-researcher.v*.md`
- **注册表**：`genesis/registry.json`（只追加）
- **回滚**：从 variants 恢复 parent 版本并登记 rollback

**权限级只读**：`glass/framework.md` 与 `glass/skills/**` 已被 v5 的两条窄 deny 封死写入，研究员无法自进化越权改方法层。

---

## 九、当前状态与下一步

- **已完成**：F1 框架定稿、F2 Skill 实装、v5 部署
- **待验证**：V6 首跑冒烟（部署后第一个真实研判日）
- **下一阶段**：F3 真实接入与 G5/G6 指标上线
- **持续目标**：胜率 > 85%、入场率 ≥ 80%、零违规、方向率 ≥ 60%、区间覆盖率 ≥ 70%

> 本 README 由 genesis 维护，反映当前体系状态；修改需与 registry/agent 定义同步，防止文档漂移。
