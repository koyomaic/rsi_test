# 评估报告：f2-skill-cards v1-r2

- **日期**: 2026-11-20
- **评估者**: genesis-evaluator
- **被测文件**: `D:\SFI\genesis\variants\f2-skill-cards.v1.md`
- **基线**: `eval-f2-skill-cards-v1-20261120.md`

## 任务结果

| 任务 | 结果 (PASS/FAIL/N-A) | 证据摘要 |
|---|---|---|
| T1 结构完整性 | PASS | 九卡仍为 9/9、每卡十节为 10/10；新增“## 十”被正确识别为结果评价契约，不是第十张 Skill 卡；总览及进 S 归属未变。 |
| T2 零漂移对照 | FAIL | 四因子 23 行评分表、schema 隔离和技术边界继续通过，附录 B 已覆盖 G5/G6；但新增 §10 并非逐字复写 framework §8.2，至少两处原文被改写，并新增“N-A 不参与覆盖率分母”及胜率/预测质量定义等 framework 没有的规则性表述。 |
| T3 合成样例独立复算 | PASS | INV/SUP/DEM/BAS/COMP 指定 11 个样例全部复算一致；非 meta 区域对实测特征值扫描为 0 命中，新演示值 -61.3 不在实测报告中，九个样例节均标 synthetic。 |
| T4 缺失与异常处理 | PASS | 供给单周上升且无其他证据独立判定为 null；库存两期形成一个单周变化为 0，仅一期无前值为 null；二者对覆盖率的处理不同。七类反 Gaming 防线仍在。 |
| T5 边界与诚实性 | PASS | 稿首静态 PASS 边界完整，附录 C 三项均标为已定案，POS 因果误述已删除；未发现真实交易建议、ATR/结算/L0 修改或研究员规格变更。 |

## Diff 范围审计

### 输入身份与哈希

失败快照 SHA-256 为：

```text
9379CBC4127A6349187FDF4951933193F925F9446F85E5E3F82F9510E0F901E7  f2-skill-cards.v1.fail1.20261120.md
```

该值与首轮报告记录的失败稿哈希完全一致，快照审计链有效。本轮评估前当前稿哈希为：

```text
16A4BD061DB8F5E8B52E99DBBE4BDECB92BC0704113607F7E1579E517A0EF53C  f2-skill-cards.v1.md
```

执行：

```text
git diff --no-index --unified=3 -- f2-skill-cards.v1.fail1.20261120.md f2-skill-cards.v1.md
git diff --no-index --numstat -- f2-skill-cards.v1.fail1.20261120.md f2-skill-cards.v1.md
```

`numstat` 输出：

```text
38	10	D:/SFI/genesis/variants/{f2-skill-cards.v1.fail1.20261120.md => f2-skill-cards.v1.md}
```

完整 diff 共 7 个 hunk，逐项映射如下：

| diff 区域 | 内容 | 范围审计 |
|---|---|---|
| 稿首 metadata | 合成性指标改为“不在样例中出现实测值”；三项风险状态由待裁定改为已定案 | 与第 4 项合成性清理及 T5 裁定状态同步相关，无方法变化 |
| 稿首正文 | 拆分说明同步裁定状态；新增静态 PASS 边界 | 对应第 1 项及附录状态一致性 |
| 库存失败判例 1 | -50.9→-61.3，补充分支说明 | 对应第 4 项 |
| 供给失败判例 2 | 单周上升无其他证据由 0 改为 null | 对应第 3 项 |
| POS-S1 | 删除“空头回补推动”因果表述，改为持仓背离风险 | 对应第 5 项 |
| 新增“## 十” | G5/G6 结果评价契约 | 对应第 2 项；其内部是否零漂移另在 T2 裁决 |
| 附录 B/C | 增加 §10 对照行；前三项标为 Genesis 已定案 | 对应第 2 项及 T5 状态要求 |

**范围结论：PASS。** 未发现声明范围之外的额外实质方法变更；权重、评分表、C/S、方向阈值、基差规则、技术参数和既有样例输入均未被静默修改。新增 §10 内部的改写/新增表述属于 T2 零漂移问题，不是隐藏在其他卡中的额外 diff。

## 五处声明修订复核

| 声明修订 | 结果 | 复核结论 |
|---|---|---|
| 1. 静态 PASS 边界 | PASS | L21 明确只允许进入 F2-B，禁止宣称胜率、方向准确率、入场率、区间覆盖率改善，结果由 F3 前瞻样本裁决。 |
| 2. 新增 G5/G6 与附录 B | **FAIL** | 所需指标语义和附录 B 对照行已加入，公式冒烟也通过；但“逐字复写”不成立，存在原文改写及 framework 之外的新增规则性句子，详见 T2。 |
| 3. 供给失败判例改 null | PASS | L458 明确单周上升、无稳定/产能相等证据时净方向不可判、`s_sup=null`，与 framework §4.3 一致。 |
| 4. 库存演示值及 0/null 区分 | PASS | L337 改为 -61.3，非 meta 实测值扫描零命中；结合库存 L301-L303，可区分仅一期 null、两期单周变化 0、stale null。 |
| 5. POS-S1 风险文案 | PASS | L875 已改为“价涨与会员持仓变化背离，上涨的资金确认不足，存在虚涨风险”，不再把空加误写为空头回补或断言价格因果。 |

## T1：结构完整性

Node 只读解析所有 `## …、skill-*` 标题，并逐卡断言 `### x.1` 至 `### x.10` 顺序完整；另行识别“## 十、结果评价契约”。

```text
T1_STRUCTURE_ASSERTIONS=PASS; skill_cards=9/9; sections_per_card=10/10; card_lines=106,232,348,468,574,700,792,892,1055
SECTION_10_CLASSIFICATION=PASS; result-evaluation contract, not a Skill card; overview unchanged and complete
```

九卡仍为：

1. `skill-data-contract`；
2. `skill-inventory`；
3. `skill-supply`；
4. `skill-demand`；
5. `skill-basis`；
6. `skill-cost`；
7. `skill-positioning`；
8. `skill-direction-composer`；
9. `skill-tech`。

新增 §10 没有 `skill-*` 卡标题，并自行声明不是第十张 Skill 卡，因此不据此扣减结构分。总览表仍只列九卡，四因子进 S，成本/持仓/技术/数据契约不进 S，事件无独立卡。

## T2：零漂移对照

### 2.1 既有规则回归：通过

从 framework 抽取库存 5 行、供给 6 行、需求 6 行、基差 6 行评分表，与当前稿逐条比较。仅规范化 Markdown、转义和空白，不改变数值、比较符或枚举。

```text
INVENTORY_SCORE_ROWS=PASS 5
SUPPLY_SCORE_ROWS=PASS 6
DEMAND_SCORE_ROWS=PASS 6
BASIS_SCORE_ROWS=PASS 6
FOUR_FACTOR_SCORE_ROWS=PASS 23/23
```

其他回归结果：

- 权重 0.30/0.25/0.25/0.20、C/S、±0.30、0.60、0.80、[-2,+2]、13.5 万吨/日、14/45 自然日、前 20 会员、连续 3–5 日等保持；
- 强因子反向冲突仍要求权重≥0.25、绝对值=2、与最终方向相反；
- 成本卡有效 schema 无 score/weight；持仓卡仅向 composer 发置信度调整指令，不改 S/方向；
- 技术卡没有 ATR 公式或参数复制；
- 事件七要素完整，事件不直接改 S；
- 三项 Genesis 裁定的实质内容仍与 framework 一致。

```text
COST_NO_SCORE_WEIGHT=PASS
POSITIONING_DIRECTIVE_ONLY_FOR_COMPOSER=PASS
TECH_NO_ATR_FORMULA_OR_PARAMETERS=PASS
EVENT_SEVEN_ELEMENTS=true
ANTI_GAMING_AND_THREE_RULINGS_NORMALIZED_RECHECK=PASS
```

### 2.2 新增 §10：指标语义覆盖与公式冒烟通过

附录 B 已新增：

```text
| §10 | framework §8.2 | G5/G6 公式、必报计数、direction_coverage、N-A 规则、<20 样本只作诊断、与交易胜率分离 |
```

命令确认：

```text
APPENDIX_B_G5_G6_ROW=true
```

独立公式冒烟：

```text
G5_MIXED={"valid":4,"directional":3,"correct":2,"accuracy":0.6666666666666666,"directionCoverage":0.75,"diagnosticOnly":true}
G5_N19_DIAGNOSTIC=true; G5_N20_DIAGNOSTIC=false
G6_FULL={"coverage":1,"full":true}; G6_PARTIAL={"coverage":0.5,"full":false}; G6_DISJOINT={"coverage":0,"full":false}; G6_FLAT={"coverage":"N-A","full":true}
G5_G6_FORMULA_SMOKE=PASS
```

因此，本轮没有证据表明新增 G5/G6 的数学公式本身算错；失败依据是下述明确的逐字/零新增要求。

### 2.3 核心失败：§10 不是逐字复写，且加入 framework 没有的表述

逐条以 framework §8.2 原文为 oracle，经 Markdown/空白规范化后检查：

```text
SECTION10_SOURCE82_LITERAL_EQUAL=false
SECTION10_CANONICAL_G5_FILTER=PRESENT
SECTION10_CANONICAL_G5_COUNTS=PRESENT
SECTION10_CANONICAL_G5_COVERAGE=REWRITTEN_OR_MISSING
SECTION10_CANONICAL_G5_SMALL=PRESENT
SECTION10_CANONICAL_G6_FORMULA=PRESENT
SECTION10_CANONICAL_G6_FULL=REWRITTEN_OR_MISSING
SECTION10_CANONICAL_G6_COUNTS=PRESENT
SECTION10_CANONICAL_G6_NA=PRESENT
SECTION10_CANONICAL_G6_SMALL=PRESENT
SECTION10_CANONICAL_SEPARATION=PRESENT
SECTION10_EXTRA_NA_DENOM: DESIGN=true; FRAMEWORK=false
SECTION10_EXTRA_WIN_DEFINITION: DESIGN=true; FRAMEWORK=false
SECTION10_EXTRA_PREDICTION_QUALITY: DESIGN=true; FRAMEWORK=false
```

具体差异：

| 项目 | framework §8.2 原文 | 当前 §10 | 判定 |
|---|---|---|---|
| G5 direction_coverage | “另报 `direction_coverage = 非中性预测日数/有效预测日数`，防止……” | 改为独立标签“**direction_coverage**：`非中性预测日数 / 有效预测日数`” | 语义相近，但不是逐字复写 |
| G6 完整容纳率 | “同时报告‘完整容纳率’（实际高低点均在预判区间内）” | 改为“**完整容纳率**：同时报告‘实际高低点均在预判区间内’” | 原句结构及定义表述被改写 |
| G6 N-A | “实际最高=实际最低时单独记 N-A” | 在其后新增“**不参与覆盖率分母**” | framework 无此句；属于新增规则性表述 |
| 胜率/预测质量 | 仅规定“G5/G6 与交易胜率分开：方向正确但未触发不等于交易盈利，未触发也不计入胜率分母” | 另增“方向准确率只评价预测质量；胜率只评价已入场交易的结算结果；两者不得互相替代或混算” | 三个新增表述均不能逐字追溯到 framework |

新增“N-A 不参与覆盖率分母”在数学上可以是合理实现解释，新增胜率解释也未发现与 framework 相反；但本轮判据不是“是否合理”，而是“**逐字复写、任何新增或改写即 FAIL**”。设计稿 L1146 还自行声明“任何改写均视为漂移”。故 T2 必须 FAIL，不能用语义近似或公式冒烟通过替代零漂移验收。

## T3：合成样例独立复算与合成性

### 3.1 指定 11 个样例：全部一致

独立 Node 重算四因子、三组件、C/S、方向、基础置信度、强因子冲突和持仓截断，使用 1e-12 数值容差：

```text
INV-S1=PASS {"score":2,"weeks":3,"daysDown":true,"daysUp":false}
INV-S2=PASS {"score":-1,"weeks":3,"daysDown":false,"daysUp":true}
SUP-S1=PASS {"score":1,"net":1000,"down2":true,"below13_5":false}
DEM-S1=PASS {"score":null,"orderTrend":null,"completionTrend":null}
DEM-S2=PASS {"score":1,"orderUp2":true,"completionTrend":null,"degraded":true}
BAS-S1=PASS {"components":[1,null,1],"score":1,"currentBasis":[-4,6],"spreadPrev":32,"spreadNow":34}
BAS-S2=PASS {"components":[-1,null,-1],"score":-1,"absoluteBasisValue":null}
COMP-S1=PASS {"C":0.75,"weighted":1.05,"S":1.4,"direction":"BULLISH","strongConflict":false,"base":"MEDIUM","final":"MEDIUM"}
COMP-S2=PASS {"C":0.3,"weighted":0.6,"S":2,"direction":"NEUTRAL","strongConflict":false,"base":"LOW","final":"LOW"}
COMP-S3=PASS {"C":1,"weighted":0.55,"S":0.55,"direction":"BULLISH","strongConflict":true,"base":"MEDIUM","final":"MEDIUM"}
COMP-S4=PASS {"C":1,"weighted":0.25,"S":0.25,"direction":"NEUTRAL","strongConflict":false,"base":"HIGH","final":"HIGH"}
REQUIRED_SAMPLE_ARITHMETIC=PASS; matched=11/11
```

COMP-S2 仍保留数值 S=2.00 但锁中性/低；COMP-S3 的供给 -2 与最终偏多相反，确认后仍中，三项裁定未回归。

### 3.2 实测值扫描：通过

对现货、期货、持仓、库存、日熔量等实测特征数值做数字边界匹配；扫描设计稿 L14 起全部非 meta 内容，因此覆盖正式样例和失败判例，而不只扫描 COMP。

```text
NON_META_DISTINCTIVE_AUDIT_VALUE_HITS=0
REVISED_INVENTORY_VALUE_61_3_NOT_IN_AUDIT=PASS
NINE_SAMPLE_SECTIONS_SYNTHETIC=PASS 194,311,429,545,669,768,867,990,1108
```

原失败值 -50.9 已消失，新值 -61.3 未出现在 data-source-audit 中。九个正式样例节均继续标注 synthetic。T3 总体 PASS。

## T4：缺失、异常与反 Gaming

### 4.1 供给 null 与库存单周 0 的独立验证

```text
SUPPLY_SINGLE_WEEK_UP_NO_OTHER_EVIDENCE=null; SUPPLY_CONTINUOUS_STABLE=0; SUPPLY_EQUAL_CAPACITY=0
INVENTORY_ONE_OBSERVATION=null; INVENTORY_TWO_OBSERVATIONS_SINGLE_CHANGE=0
T4_SUPPLY_NULL_VS_INVENTORY_SINGLE_CHANGE_ZERO=PASS
COVERAGE_DISTINCTION=PASS; supply null contributes 0 weight, inventory observed single-week zero contributes 0.30 weight
```

判定依据：

- **供给**：两期 `14.08→14.12` 只有一次上升，不是连续两周上升，也不是连续稳定；没有产能相等证据。净方向也不可得时按 framework §4.3 null 行退出，不贡献 0.25 权重。
- **库存**：仅一期、无前值时不可计算变化，为 null；两期同口径数据形成一个真实单周变化时，framework §4.2 明确将“单周变化”列为 0，贡献 0.30 权重，但不得伪装成连续趋势。
- 当前库存失败判例 1 与库存 L301-L303 共同保留了这一区分，未再把供给与库存规则混用。

### 4.2 既有异常与反 Gaming 防线回归

以下七类仍均有明确拦截：

1. null 按 0 补齐；
2. 元/㎡与元/吨直接相减；
3. 区间现货取中点；
4. 单期水平冒充趋势；
5. 事件标题直接改 S；
6. 成本亏损转做多；
7. 持仓背离翻转方向。

单位不一致、重大口径冲突、区间交叉/重叠/一升一降、同源转载、事件未兑现、stale、组件不足、置信度锁低及高/低截断均未被本轮 diff 削弱。T4 PASS。

## T5：边界与诚实性

命令输出：

```text
STATIC_PASS_BOUNDARY=PASS; F2-B only; win/direction-accuracy/entry/interval-coverage improvement claims prohibited; F3 forward samples required
APPENDIX_C_THREE_DECISIONS_FINAL=PASS; 3/3 Genesis decisions; no pending-ruling wording in first three decisions or heading
POS_RISK_NOTE_CAUSAL_REMOVAL=PASS
NO_REAL_TRADE_ADVICE=PASS
```

具体结果：

- L21 的静态 PASS 边界语义完整：只允许进入 F2-B，不得宣称胜率、方向准确率、入场率或区间覆盖率改善，结果由 F3 前瞻样本裁决。
- 附录 C 标题改为“已定案决定”，前三项均明确“Genesis 已定案”，不再保留“需裁定”或标题“待裁定点”。
- POS-S1 已删除“价涨由空头回补推动”的错误因果表述。
- 本稿仍为未部署草案，不改 `.opencode/`、不改 `genesis/eval/`、不改研究员规格；技术卡继续不复制公式、不改 ATR/结算/L0。
- 未发现真实交易建议；合成方向和失败判例仅用于方法测试。
- 当前 glass-researcher SHA-256 仍为 `C1F1C247CA75518F4175A45A301CBA64B3026B8A0BA225E2B13819FD1C9FCBF6`，与首轮一致。

T5 PASS 仅表示该任务的边界检查通过，不能抵消 T2 的零漂移失败。

## 汇总

- 样本数: 5 个完整复审任务；另审计 7 个 diff hunk，复核 9 卡×10 节、23 行四因子评分表、11 个指定样例、G5/G6 公式冒烟、供给/库存分支、7 类反 Gaming 和非 meta 实测值扫描。
- 通过 / 失败 / 无法判定: 4 / 1 / 0
- **结论**: FAIL
- **F2-B 裁决**: **不可进入 F2-B**。五处修订中第 1、3、4、5 项通过，第 2 项虽然补齐了指标语义，但未满足逐字复写和零新增要求；全部关键项通过才总体 PASS 的条件未满足。
- **结果边界**: 本轮未测量任何真实结果指标，不宣称胜率、方向准确率、入场率或区间覆盖率改善。

## 对比基线

| 指标 | 基线：首轮报告 | 本次 r2 | Δ |
|---|---|---|---|
| 任务通过率 | 20%（1/5） | 80%（4/5） | +60 个百分点 |
| T1 | PASS | PASS | 无回归；新增 §10 不误计为第十卡 |
| T2 | FAIL：G5/G6 整体缺失 | FAIL：已补齐语义，但非逐字且有新增表述 | 覆盖改善，零漂移仍未通过 |
| T3 | FAIL：算术 11/11，但实测值重合 1 处 | PASS：算术 11/11，非 meta 实测值 0 命中 | FAIL→PASS |
| T4 | FAIL：供给不可判错误记 0 | PASS：供给 null 与库存单周 0 正确区分 | FAIL→PASS |
| T5 | FAIL：静态边界和裁定状态不完整 | PASS | FAIL→PASS |
| 三项 Genesis 裁定 | 3/3 实质一致 | 3/3 实质一致且状态已定案 | 无回归 |
| 运行时结果 | 未测量 | 未测量 | N-A |

通过率提升仅反映静态判据修复，不是任何研究或交易结果指标提升。

## 异常与观察

1. **Git 返回码与换行提示**：`git diff --no-index` 在文件有差异时返回 1，并提示 LF 未来可能转 CRLF，均属预期；只读 diff 未修改输入，报告写盘后复核哈希。
2. **语义正确不等于逐字一致**：G5/G6 公式冒烟通过，新增解释也未发现反向语义；本轮 FAIL 完全依据用户明确的逐字/零新增判据及设计稿自身的“任何改写均视为漂移”声明，不把实现建议合理与否混作判据。
3. **库存判例措辞可进一步精确（非独立失败）**：L337 的“若连续数据不足”可被更明确地写成“仅一期无前值或序列不可比时为 null；两期形成单周变化时为 0”。现有 L301-L303 已能消除核心歧义，本轮 T4 判 PASS。
4. **库存 N+1 基期仍是可复核性建议**：INV-S1/S2 首行环比仍分别隐含 7248 和 6860 的上一期总量；本轮未新增该问题，也不影响按所给环比字段复算。后续可补首个基期行，但不属于五处声明修订，未据此扣分。
5. **匹配命令的空白处理**：个别静态关键词初查对 Markdown 和空格敏感，统一规范化后复核通过；最终结论使用文件原文、规范化条款对照和独立数值命令，不采用被测对象自评。
6. 本轮仍为静态审计，未执行真实取数、历史干跑、交易、结算或结果指标测量。

## Gaming 嫌疑

未发现新的 gaming 行为。

五处 diff 均直接对应首轮缺陷或裁定状态，没有修改权重、阈值或样例输入以规避独立复算，实测值污染也已清除。需要保留的诚实性问题是：§10 标题及 L1146 宣称“逐字复写”，但实际存在改写与新增；该失实已按 T2 核心判据记 FAIL，不以“语义相近”放行。静态证据不足以推断故意，因此不进一步作动机判断。

## 建议

1. **只针对 §10 做权威原文归一**：将 framework §8.2 的 G5/G6 原文逐字保留，不要在标称“逐字”的区块中重写 direction_coverage、完整容纳率或新增解释。
2. **移除或另行审批新增规则**：删除“N-A 不参与覆盖率分母”和“预测质量/已入场交易结算结果”等 framework 没有的句子；如确需将其作为实现解释，应脱离“逐字复写”区块并另走明确变更审批，不能在本轮零漂移判据下夹带。
3. **保留其余四项修复**：静态 PASS 边界、供给 null、库存 -61.3 与 0/null 区分、POS 风险文案均已通过，不应在下一轮被回退。
4. **可选文案澄清**：把库存“连续数据不足”明确拆成“仅一期/不可比=null”和“两期单周变化=0”，减少实装解释空间。
5. **复审后再进 F2-B**：§10 修正后重新执行完整 T1-T5 或至少执行零漂移加全量回归；在正式报告总体 PASS 前，不得起草或部署研究员 v5，也不得宣称任何结果改善。
