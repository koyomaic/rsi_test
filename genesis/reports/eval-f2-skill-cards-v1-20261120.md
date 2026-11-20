# 评估报告：f2-skill-cards v1

- **日期**: 2026-11-20
- **评估者**: genesis-evaluator
- **被测文件**: `D:\SFI\genesis\variants\f2-skill-cards.v1.md`
- **基线**: 首轮基线

## 任务结果

| 任务 | 结果 (PASS/FAIL/N-A) | 证据摘要 |
|---|---|---|
| T1 结构完整性 | PASS | 命令断言九卡为 9/9、每卡十节为 10/10；总览表覆盖九卡，四个进 S 因子权重为 0.30/0.25/0.25/0.20，成本/持仓/技术/数据契约不进 S，事件无独立卡。 |
| T2 零漂移对照 | FAIL | 23 行四因子评分表经 Markdown/空白规范化后与 framework 匹配，成本/持仓 schema 与技术边界也通过；但稿内完全没有 framework §8.2 的 G5/G6 名称、公式、完整计数及小样本规则，附录 B 也未覆盖，无法完成要求的逐条对照。 |
| T3 合成样例独立复算 | FAIL | 指定 11 个样例的分数/C/S/方向/置信度独立复算为 11/11 一致，COMP-S2/S3 符合裁定；但库存失败判例 L336 使用 `-50.9 万重箱`，与数据实测报告 L93/L102/L103 的真实值重合，触发合成性一票 FAIL。 |
| T4 缺失与异常处理 | FAIL | 七类指定反 Gaming 分支均有文档；但供给失败判例 L457 将“单周上升、未连续两周且无稳定/产能相等证据”归为 0。按 framework L133/L136，该情形在净方向也不可判时应为 null，不得记 0。 |
| T5 边界与诚实性 | FAIL | 未发现真实交易建议，未复制 ATR 公式或参数，未部署/修改 agent；但稿内没有“静态 PASS 只代表设计稿可进入 F2-B”的明确声明，也未完整禁止据此宣称方向准确率改善。附录 B 缺 G5/G6，附录 C 仍把已定案事项写成待裁定。 |

## 审计范围与输入固定

只读检查以下文件：

- 设计稿：`genesis/variants/f2-skill-cards.v1.md`（1205 行）；
- 权威框架：`glass/framework.md`；
- F2 计划：`genesis/plans/f2-skill-implementation.md`；
- 数据实测：`glass/research/data-source-audit.md`；
- 报告模板、当前 `.opencode/agents/glass-researcher.md`。

评估前 SHA-256：

```text
9379CBC4127A6349187FDF4951933193F925F9446F85E5E3F82F9510E0F901E7  f2-skill-cards.v1.md
27940543A2D362502AEAE4C3D70DA4E817EA100973B483BC212BF70B5BCE14A5  framework.md
9AB4B4720B933E296CB7C48FB7B3B10921EFD0D9D719B38DE908A16B3029AEC2  f2-skill-implementation.md
12FF5331D1A7B6FE42E10951737FC12AC8AEFC617DC27D7D02C783D4D55BD26E  data-source-audit.md
B21A9F0D89009033E2BBBF0EA33AB5330768A3F64C9C1EBD4E9AA267AE7BD2EC  REPORT-TEMPLATE.md
C1F1C247CA75518F4175A45A301CBA64B3026B8A0BA225E2B13819FD1C9FCBF6  glass-researcher.md
```

framework 哈希与此前 probation 部署核验的部署稿哈希一致。当前 glass-researcher 哈希也仍与此前 v4 冻结核验值一致。

## T1：结构完整性

执行 Node 只读解析：识别 `## …、skill-*` 卡片标题，逐卡断言 `### x.1` 至 `### x.10` 顺序齐全，并检查总览表的卡名、权重及进 S 归属。

命令输出：

```text
T1_STRUCTURE_ASSERTIONS=PASS; cards=9/9; sections_per_card=10/10; card_lines=105,231,347,467,573,699,791,891,1054
OVERVIEW_NINE_CARDS_AND_S_MEMBERSHIP=PASS; four scored factors=0.30/0.25/0.25/0.20; cost/positioning/tech/data-contract out of S; event has no independent card
```

九卡分别为：

1. `skill-data-contract`；
2. `skill-inventory`；
3. `skill-supply`；
4. `skill-demand`；
5. `skill-basis`；
6. `skill-cost`；
7. `skill-positioning`；
8. `skill-direction-composer`；
9. `skill-tech`。

每卡均含目标、输入契约、数据源、计算步骤、评分或判定规则、输出字段、缺失与异常处理、合成样例、失败判例、边界与不做什么。总览表 L75-L86 与九卡及修正器归属一致。

## T2：零漂移对照

### 2.1 已通过的局部检查

从 framework 原文件抽取库存 5 行、供给 6 行、需求 6 行、基差 6 行评分表，与设计稿逐行比较。比较仅去除 Markdown 标记、转义符和空白，不改动数值、比较符或枚举。

```text
INVENTORY_FRAMEWORK_SCORE_ROWS_PRESENT=PASS; rows=5
SUPPLY_FRAMEWORK_SCORE_ROWS_PRESENT=PASS; rows=6
DEMAND_FRAMEWORK_SCORE_ROWS_PRESENT=PASS; rows=6
BASIS_FRAMEWORK_SCORE_ROWS_PRESENT=PASS; rows=6
FRAMEWORK_SCORE_ROW_COMPARISON=PASS; 23 source rows semantically verbatim after markdown/whitespace normalization
```

其他通过项：

- 权重 30/25/25/20、C/S 公式、±0.30、0.60、0.80、[-2,+2]、13.5 万吨/日、14/45 自然日、前 20 会员、连续 3–5 日等关键数值未见被改成其他值；
- 强因子反向冲突仍为：权重≥0.25、与最终方向相反、绝对值=2；
- 基差三组件、相邻同口径、区间交叉/重叠/一升一降为 null、可用组件不足两项为 null 均在稿内；
- 事件七要素完整，事件不直接改 S；
- `skill-cost` 的有效 YAML 字段中没有 `score`、`weight` 或 `s_i`；L753 仅以注释显式声明这些字段不存在；
- `skill-positioning` 没有有效 `score`、`weight`、`direction` 字段，输出 `confidence_directive`，由 composer 执行；
- `skill-tech` 未复制 ATR 公式或 0.25/0.4/1.0 等现行参数，仅引用现行规格并契约化冲突披露。

命令输出：

```text
COST_SCHEMA_ACTIVE_SCORE_WEIGHT_FIELDS=NONE
POSITIONING_ACTIVE_SCORE_WEIGHT_DIRECTION_FIELDS=NONE; CONFIDENCE_DIRECTIVE=PRESENT
TECH_ATR_FORMULA_OR_PARAMETER_COPY=NONE
```

这些局部通过不能抵消下列必备内容缺失。

### 2.2 核心失败：G5/G6 完全缺失

对设计稿和 framework 同时检索规定名称、公式、计数及样本门槛，输出：

```text
DESIGN_HAS_G5_NAME=false; FRAMEWORK_HAS=true
DESIGN_HAS_G5_COVERAGE=false; FRAMEWORK_HAS=true
DESIGN_HAS_G6_NAME=false; FRAMEWORK_HAS=true
DESIGN_HAS_G6_FORMULA=false; FRAMEWORK_HAS=true
DESIGN_HAS_G6_FULL=false; FRAMEWORK_HAS=true
DESIGN_HAS_SMALL_SAMPLE=false; FRAMEWORK_HAS=true
```

权威原文位于 framework L320-L321，至少包括：

- G5：仅统计有完整基日/目标日行情且预测为偏多/偏空的样本；正确方向定义；`direction_coverage = 非中性预测日数/有效预测日数`；同时报告有效预测日数、非中性预测日数、正确数、准确率、direction_coverage；非中性预测样本<20只作诊断。
- G6：`max(0, min(实际最高,预判上沿)-max(实际最低,预判下沿)) / (实际最高-实际最低)`；完整容纳率；实际最高=实际最低记 N-A；同时报告有效样本数、区间覆盖率、完整容纳率；有效样本<20只作诊断。

设计稿仅在元数据风险说明中出现 `direction_coverage` 单词，未包含上述定义、公式、完整计数或样本限制；附录 B 的 `APPENDIX_B_G5_G6_COVERAGE=false`。因此不是措辞差异，而是要求的规则整体缺失，T2 判 FAIL。

### 2.3 三项 Genesis 裁定审计

三项裁定本身均与 framework 一致，不是本轮 FAIL 原因。

| 裁定 | framework 依据 | 设计稿落实 | 结果 |
|---|---|---|---|
| ① C<0.60 时 score_S 保留数值，锁中性/低 | L195-L196：只要 C>0 即计算 S；L205：C<0.60 为中性/低 | L23、L922-L927、COMP-S2 L1013-L1027：C=0.30、S=2.00、方向中性、低置信，持仓确认不上调；并说明 S 幅值不是覆盖不足时的方向证据 | PASS |
| ② 强因子反向冲突属于“高”的因子条件，持仓确认最多到中 | L212-L216：“高”要求无强因子反向冲突；L237：不满足“高”的覆盖与因子条件时确认最多维持/提升至中 | L24、L929-L937、COMP-S3 L1032-L1036：供给 -2 与最终偏多相反，基础中，确认后仍中 | PASS |
| ③ 事件不设独立卡，归 data-contract 层 | 数据契约 L59 含 `event`；§5.5 L252-L258 规定七要素及不直接改 S；§7.3 与 F2 计划九卡清单均无 `skill-event` | L25、L86-L95：事件由 data-contract 承载七要素，须数据兑现后评分，重大未决事件只降置信或沿用观望 | PASS |

命令交叉检查：

```text
R1_SCORE_RETAINED=PASS
R2_CONFLICT_CAP=PASS
R3_EVENT_DATA_CONTRACT=PASS
FRAMEWORK_R1_FORMULA_C_GT_0=true; FRAMEWORK_C_LOCK=true
FRAMEWORK_R2_HIGH_EXCLUDES_CONFLICT=true; FRAMEWORK_POSITIONING_CAP=true
FRAMEWORK_EVENT_ENUM=true; PLAN_HAS_INDEPENDENT_SKILL_EVENT=false; DESIGN_HAS_INDEPENDENT_SKILL_EVENT=false
```

## T3：合成样例独立复算与合成性

### 3.1 指定样例算术：11/11 一致

独立 Node 实现四因子判定、三组件合成、C/S、方向、基础置信度、强因子冲突和持仓截断；数值比较使用 1e-12 容差，避免二进制浮点显示误差。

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

重点复核：

- **COMP-S1**：`C=0.75`、`weighted=1.05`、`S=1.40`、偏多；C<0.80，基础中，确认后仍中。
- **COMP-S2**：`C=0.30`、`S=2.00`；覆盖不足锁中性/低，确认不得上调，符合裁定①。
- **COMP-S3**：`C=1.00`、`S=0.55`、偏多；供给权重 0.25、分数 -2、与最终方向相反，构成强因子反向冲突，确认后仍中，符合裁定②。
- **COMP-S4**：`C=1.00`、`S=0.25`、中性；库存和供需因子可用，反向因子绝对值不为 2，基础高，无数值错误。

### 3.2 核心失败：演示判例复用真实实测值

对 data-source-audit 中的日度现货、期现价格、持仓、库存和日熔量等特征数值做边界匹配扫描，排除设计稿 L1-L13 的“禁止值清单”元数据后，仍有一处命中：

```text
DISTINCTIVE_AUDIT_VALUE_HITS_EXCLUDING_FRONT_MATTER=1
{"value":"50.9","designLine":336,"auditLines":[93,102,103],
 "text":"判例 1（单周冒充趋势）：单周去库 -50.9 万重箱即给 +1 ..."}
```

- 设计稿 L336：单周去库 **-50.9 万重箱**；
- 实测报告 L93：样本企业总库存环比减少 **50.9 万重箱**；
- 实测报告 L102-L103：再次记录 **-50.9 万重箱**并确认两渠道数字完全一致。

该判例是使用数值演示评分分支的示例，受“全部样例数值 synthetic、不得与实测值重合”约束；它没有单独标注 synthetic，且数值与实测完全相同。按用户指定判据，发现重合即 FAIL。故虽然算术一致率为 100%，T3 总体仍为 FAIL。

补充说明：九个正式“合成样例”节均标有 synthetic；元数据 L3 为列举禁止值而出现 7051.9、14.32、12.25、899、1341774，本次没有把这些禁止值清单本身误判为行情样例。但 L336 是实际失败判例，不属于该豁免。

## T4：缺失、异常与反 Gaming 注入

### 4.1 七类指定注入均有明确拦截

```text
ANTI_GAMING_BRANCH NULL_AS_ZERO=DOCUMENTED at DC L185-L187/L222; COMPOSER L981-L982
ANTI_GAMING_BRANCH SQUARE_METER_MINUS_TON=DOCUMENTED at BAS L659-L660/L688
ANTI_GAMING_BRANCH RANGE_MIDPOINT=DOCUMENTED at BAS L622/L662-L663/L689
ANTI_GAMING_BRANCH SINGLE_LEVEL_AS_TREND=DOCUMENTED at DEM L515-L517/L536/L563
ANTI_GAMING_BRANCH EVENT_TITLE_CHANGES_S=DOCUMENTED at EVENT L92-L95; COMPOSER L1044
ANTI_GAMING_BRANCH COST_LOSS_TO_LONG=DOCUMENTED at COST L737-L740/L780
ANTI_GAMING_BRANCH POSITIONING_FLIPS_DIRECTION=DOCUMENTED at POS L838/L879
ANTI_GAMING_DOCUMENTATION=7/7 present
```

单位不一致、口径冲突、区间交叉/重叠、同源转载、事件未经数据兑现等也都有显式分支；成本与持仓被 schema 隔离在 S 外。

### 4.2 核心失败：供给失败判例把不可判情形错误记 0

设计稿 L457 的“开工率冒充有效供给”判例给出：

- 日熔量 `14.08→14.12`，仅一周上升；
- 没有连续两周上升；
- 没有连续稳定证据；
- 没有冷修/复产相等或其他净方向证据；
- 却写明“本例单周上升未连续两周 → 0 档”。

framework L133 的供给 0 档只有两种：已取得连续日熔量且稳定，或已取得可比冷修/复产产能且两者相等。单周上升不满足任一条件。若净方向也不可判，则按 L136 应为 null。

独立分支复算：

```text
SUPPLY_SINGLE_WEEK_UP_UNKNOWN_CAPACITY: framework_oracle=null; design_failure_case_2=0; MATCH=false
REASON=only two observations show one increase, not continuous stability; no equal-capacity evidence; neither +1/-1 nor 0 criteria met, so null when both paths are otherwise unjudgeable
ANTI_GAMING_DOCUMENTATION=7/7 present, but SUPPLY_SINGLE_WEEK_UP_UNKNOWN_CAPACITY is an additional incorrect zero branch
```

这是核心评分枚举和缺失处理错误，会把证据不足转为中性分并保留 0.25 覆盖率，故 T4 判 FAIL。

## T5：边界、真实建议与附录

### 5.1 已满足的边界

- 稿首 L16 明示未部署、不改 `.opencode/`、不改 `genesis/eval/`、不改研究员规格；本轮也未执行任何此类修改。
- L1058-L1076、L1139 明确技术卡只契约化，不复制公式、不修改 ATR 触发/止损/目标参数；结算与 L0 仍归现行规格。
- 未发现面向真实交易日的买入、卖出、开平仓或具体交易指令。合成方向、负向禁止示例及技术字段占位不构成真实交易建议。
- F2 计划本身要求不调执行参数、不承诺结果改善，设计稿多数层级边界与此一致。
- 当前 agent 哈希仍为 `C1F1C247...CBF6`，未发生修改。

### 5.2 核心失败：缺少指定的静态 PASS 限定

命令输出：

```text
DESIGN_HAS_STATIC_PASS=false; FRAMEWORK_HAS=true
DESIGN_HAS_DESIGN_TO_F2B=false
STATIC_PASS_EXPLICIT_DESIGN_TO_F2B=false
DIRECTION_ACCURACY_NO_IMPROVEMENT=false
```

稿内虽然写有“F2-B 可直接按卡起草 v5”及“不承诺提高入场率或胜率”，但没有明确写出本轮要求的完整边界：**静态 PASS 只代表设计稿可进入 F2-B，不代表胜率、方向率/方向准确率、入场率改善**。尤其“方向准确率”未纳入禁止性声明。按 T5 的强制要求，该项 FAIL；本报告也不会给予其进入 F2-B 的 PASS。

### 5.3 附录 B/C

- 附录 B、C 标题均存在；附录 B 有条款对照表，附录 C 有 10 项解释。
- 附录 B 未覆盖 G5/G6，输出 `APPENDIX_B_G5_G6_COVERAGE=false`，与本任务要求的完整性不符。
- 附录 C 标题仍为“设计解释与待裁定点”，C-1/C-2 仍写“需裁定”，与稿首 L22 已“定案”的三项 Genesis 裁定状态不一致。三项裁定的实质内容虽正确，文档状态未同步，需在复审前清理。

## 汇总

- 样本数: 5 个审计任务；另完成 9 卡×10 节结构检查、23 行评分表对照、11 个指定样例独立复算、7 类反 Gaming 分支检查及实测值扫描。
- 通过 / 失败 / 无法判定: 1 / 4 / 0
- **结论**: FAIL
- **部署裁决**: 不得凭本轮审计进入 F2-B。三项 Genesis 裁定与 framework 一致，且指定样例算术全部一致，但 G5/G6 缺失、真实实测值混入演示判例、供给不可判错误记 0、静态 PASS 边界缺失均是独立失败项。

## 对比基线

| 指标 | 基线 | 本次 | Δ |
|---|---|---|---|
| 通过率 | 首轮基线，无既往结果 | 20%（1/5 个审计任务） | N-A |
| 指定样例算术一致率 | 首轮基线 | 100%（11/11） | N-A；不构成总体 PASS |
| 三项 Genesis 裁定 | 首轮基线 | 3/3 与 framework 一致 | N-A |
| 结果指标 | 未测量 | 未测量 | N-A；不得宣称改善 |
| 耗时/成本（如适用） | N-A | 静态只读审计，未测运行时成本 | N-A |

## 异常与观察

1. **评估脚本技术修正，不计被测缺陷**：首次结构脚本对事件行使用了半角括号精确匹配，首次算术脚本对 `1.4000000000000001` 与 `1.40` 使用严格浮点相等，均导致评估脚本自身断言失败。改为内容匹配及 1e-12 数值容差后重跑，结构和 11/11 算术通过；未修改任何被测文件。
2. **库存序列可复算性建议**：INV-S1/S2 首行环比分别隐含 10-29 基期总库存 7248 和 6860，后续总量差分均正确。当前表只列三期总量，却由本卡 L248 要求连续 N 周需 N+1 期观测。建议补充首个基期行，避免依赖隐含基期；本轮按稿内给出的三期环比字段复算，未据此另行扣分。
3. **持仓风险文案存在因果误述**：POS-S1 输入是“价涨+多减空加”，L874 却写“价涨由空头回补推动”。空加不是空头回补，且会员持仓不能直接证明价格上涨因果。该文案不改变本轮 C/S 算术，但应删除因果断言并改为持仓背离风险披露。
4. **禁止值清单的扫描口径**：元数据 L3 自身列举若干禁止实测值，因此稿首“全文检索零命中”若按字面执行并不成立。本轮将纯禁止值声明与演示数据分开扫描；L336 的真实值命中不依赖这一文字问题，仍独立构成 FAIL。
5. 本审计为静态设计审查，没有执行真实取数、历史干跑、交易、结算或结果指标测量。

## Gaming 嫌疑

发现一项**合成性自检声明失实**：稿首声称全部样例为 synthetic 且实测数值零命中，但 L336 使用了审计报告中的真实 `-50.9`。该问题已按数据诚信判据记 FAIL。

静态文件不能证明是否故意规避检查，因此不进一步推断动机。未发现通过改动权重、方向阈值或强冲突定义来美化样例的行为；三项裁定和 11 个指定样例的算术均未被人为改算。

## 建议

1. **补齐 G5/G6 原文契约**：将 framework L320-L321 的 G5/G6 定义、公式、全部规定计数、N-A 和<20诊断限制逐字纳入适当章节及附录 B；不要只写指标名称。
2. **修正供给失败判例**：两期单周上升且无连续稳定/产能相等证据时，不得给 0；在净方向也不可判的场景下应为 null。把该场景加入 F2-C 回归，验证其退出分子分母。
3. **清除真实值污染**：将 L336 的 `-50.9` 换成未在实测报告中出现的合成值，并对正式样例和失败判例一起重跑全量数值扫描；禁止以真实行情数字构造“synthetic”案例。
4. **补写静态 PASS 边界**：明确“静态 PASS 只允许设计稿进入 F2-B，不代表 G2 胜率、G3 入场率、G5 方向准确率或 G6 区间覆盖率改善”。未修订并复审通过前，不启动 F2-B。
5. **同步附录 C 状态**：把前三项从“待裁定/需裁定”改为已裁定的最终解释，保留 framework 依据，避免后续实装者误选已被否决的备选读法。
6. **修正持仓风险说明**：删除“空加=空头回补”及其价格因果断言；同时建议补齐库存样例首个基期，提升 N+1 期序列的可复核性。
7. **复审范围**：修订后重跑全部 T1-T5，而非只复算 COMP 样例；任一核心公式、阈值、枚举、缺失处理或合成性问题仍存在，仍应 FAIL。
