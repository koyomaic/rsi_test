# 评估报告：f2-skill-cards v1-r3

- **日期**: 2026-11-20
- **评估者**: genesis-evaluator
- **被测文件**: `D:\SFI\genesis\variants\f2-skill-cards.v1.md`
- **基线**: `eval-f2-skill-cards-v1-r2-20261120.md`

## 任务结果

| 任务 | 结果 (PASS/FAIL/N-A) | 证据摘要 |
|---|---|---|
| T1 结构完整性 | PASS | 九卡为 9/9、每卡十节为 10/10；总览及进 S 归属完整；“## 十”仍为结果评价契约，不是第十张 Skill 卡。 |
| T2 零漂移对照 | PASS | §10 三条与 framework §8.2 三条逐行严格相等，未做空白或 Markdown 规范化；旧拆分子标题及新增解释均已删除。四因子 23 行评分表、阈值、schema 隔离、技术边界及附录 B 对照行均通过回归。 |
| T3 合成样例独立复算 | PASS | 指定 11 个样例全部分数/C/S/方向/置信度复算一致；非 meta 实测特征值扫描 0 命中，-61.3 不在实测报告中，旧 -50.9 已移除。 |
| T4 缺失与异常处理 | PASS | 供给单周上升无其他证据为 null；库存两期形成一个单周变化为 0，仅一期为 null；二者覆盖率处理正确。七类反 Gaming 与其他异常分支均在。 |
| T5 边界与诚实性 | PASS | 静态 PASS 边界完整，附录 C 三项为已定案，POS 因果误述未回退；未发现真实交易建议、执行参数修改或结果性改善宣称。 |

## Diff 范围审计

### 输入身份与哈希

本轮评估前关键文件 SHA-256：

```text
4B392F72E2BC6886839A54AA728B967CB17534B30673BF820CB8FA937FC67F2A  f2-skill-cards.v1.md（当前 r3）
9379CBC4127A6349187FDF4951933193F925F9446F85E5E3F82F9510E0F901E7  f2-skill-cards.v1.fail1.20261120.md
251F41E4DE683BB5611B3D8B38C504738E8ACF34C1DFFC61BB285DF1A7E237BE  eval-f2-skill-cards-v1-r2-20261120.md
27940543A2D362502AEAE4C3D70DA4E817EA100973B483BC212BF70B5BCE14A5  framework.md
```

失败快照哈希仍与首轮失败稿一致。r2 报告记录的 r2 被测稿哈希为 `16A4BD061DB8F5E8B52E99DBBE4BDECB92BC0704113607F7E1579E517A0EF53C`，当前稿哈希已变化，符合本轮存在修订的前提。

执行：

```text
git diff --no-index --unified=3 -- f2-skill-cards.v1.fail1.20261120.md f2-skill-cards.v1.md
git diff --no-index --numstat -- f2-skill-cards.v1.fail1.20261120.md f2-skill-cards.v1.md
```

`numstat` 输出：

```text
22	10	D:/SFI/genesis/variants/{f2-skill-cards.v1.fail1.20261120.md => f2-skill-cards.v1.md}
```

使用 Node 直接读取 Git 原始 stdout，确认完整 diff 为 7 个 hunk：

```text
FAIL1_TO_R3_HUNK_COUNT=7
@@ -1,9 +1,9 @@
@@ -16,8 +16,9 @@
@@ -333,7 +334,7 @@
@@ -454,7 +455,7 @@
@@ -871,7 +872,7 @@
@@ -1140,6 +1141,16 @@
@@ -1186,16 +1197,17 @@
```

与 r2 基线报告记录的失败快照→r2 全量 diff 交叉核对：

| 区域 | 当前相对失败快照的内容 | 范围判断 |
|---|---|---|
| 稿首 metadata | 合成性扫描口径、三项裁定状态 | 与 r2 已审修订一致 |
| 稿首正文 | 拆分说明、静态 PASS 边界 | 与 r2 已审修订一致 |
| 库存失败判例 | -61.3 及单周 0/null 区分 | 与 r2 已审修订一致 |
| 供给失败判例 | 单周上升无其他证据为 null | 与 r2 已审修订一致 |
| POS-S1 | 持仓背离风险文案 | 与 r2 已审修订一致 |
| §10 结果评价契约 | 由 r2 的拆分/改写形式归一为 framework §8.2 三条原文 | **本轮声明的唯一新变更** |
| 附录 B/C | G5/G6 对照行及三项已定案状态 | 与 r2 已审修订一致 |

r2 的失败快照 diff 为 38 行新增、10 行删除；当前为 22 行新增、10 行删除。减少的 16 行全部对应 §10 删除拆分子标题、改写和新增解释，其他六个修订区域未出现新的实质内容。

**范围结论：PASS。** 现有证据未发现本轮声明之外的额外实质变更；权重、评分表、C/S、方向阈值、基差规则、样例输入、技术参数和附录裁定状态均未被静默修改。

证据限制：目录中只有 fail1 快照和当前稿，Git 也无这些未跟踪文件的既往版本，因此不能另行生成独立 r2 文件→r3 文件的字节 diff。上述范围结论以用户指定的失败快照全量 diff、r2 报告所固定的哈希与变更记录交叉核验；没有将其表述为不存在的 r2 快照比较。当前稿仍接受了下述完整 T1–T5 回归。

## T1：结构完整性

Node 只读解析所有 `## …、skill-*` 标题，逐卡断言 `### x.1` 至 `### x.10` 顺序完整，并检查总览权重和进 S 归属：

```text
T1_STRUCTURE_ASSERTIONS=PASS; skill_cards=9/9; sections_per_card=10/10; card_lines=106,232,348,468,574,700,792,892,1055
T1_OVERVIEW_AND_SECTION10_CLASSIFICATION=PASS; S weights=0.30/0.25/0.25/0.20; section 10 is not a Skill card; event has no independent card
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

每卡均保留目标、输入契约、数据源、计算步骤、评分或判定规则、输出字段、缺失与异常处理、合成样例、失败判例、边界与不做什么十节。§10 没有 `skill-*` 卡标题，并明确是 F3 结果评价契约，未据此误判为第十卡。

## T2：零漂移对照

### 2.1 §10 三条严格逐字比较：通过

从当前稿“## 十、结果评价契约”提取全部三条 `- ` 文本，从 framework `### 8.2` 至 `### 8.3` 提取全部三条 `- ` 文本，使用 JavaScript 严格相等 `===` 逐行比较。比较前不去除空白、不替换 Markdown、不统一标点。

```text
SECTION10_BULLET_1_STRICT_EQUAL=PASS; chars=473; sha256=B56D0528C636A6B80260ED084079FBD20135017995A7B308CEF1FE4BAA349F64
SECTION10_BULLET_2_STRICT_EQUAL=PASS; chars=374; sha256=5287532D7771BFEF57C4764E11EF05B9A51B3D67CA45068FC46EB3B4A5DA1536
SECTION10_BULLET_3_STRICT_EQUAL=PASS; chars=116; sha256=5BC360A137FEA316E6AAF638AAE45DD04C9AEE6B5745E778F1EAE9999E8EAC14
SECTION10_THREE_SOURCE_LINES_ONLY=PASS; design_bullets=3; framework_bullets=3; subheadings=0; removed_extra_claims=0
APPENDIX_B_G5_G6_ROW=PASS
```

输出中的 `chars` 为命令计算的 UTF-8 字节数。当前稿 L1148–L1150 与 framework L320–L322 一一对应：

- G5 样本口径、正确方向、`direction_coverage`、五项必报计数及非中性样本<20只作诊断完全一致；
- G6 公式、完整容纳率、N-A、三项必报计数及有效样本<20只作诊断完全一致；
- G5/G6 与交易胜率分离的第三条完全一致。

r2 的 `### 10.1/10.2/10.3` 拆分子标题均已删除；“N-A 不参与覆盖率分母”“方向准确率只评价预测质量”“胜率只评价已入场交易的结算结果”等新增解释在 §10 中均为零残留。附录 B 仍保留 `§10 → framework §8.2` 对照行。

### 2.2 既有方法与 schema 全量回归：通过

从 framework 抽取四因子评分表并与当前稿逐条对照：

```text
INVENTORY_SCORE_ROWS=PASS 5
SUPPLY_SCORE_ROWS=PASS 6
DEMAND_SCORE_ROWS=PASS 6
BASIS_SCORE_ROWS=PASS 6
FOUR_FACTOR_SCORE_ROWS=PASS 23/23
COST_NO_SCORE_WEIGHT=PASS; POSITIONING_DIRECTIVE_ONLY_FOR_COMPOSER=PASS; TECH_NO_ATR_FORMULA_OR_PARAMETERS=PASS
CLAUSE_WEIGHTS=PASS
CLAUSE_DIRECTION=PASS
CLAUSE_COVERAGE=PASS
CLAUSE_HIGH_COVERAGE=PASS
CLAUSE_S_RANGE=PASS
CLAUSE_MELT=PASS
CLAUSE_TOP20=PASS
CLAUSE_OBS=PASS
CLAUSE_STRONG=PASS
CLAUSE_EVENT7=PASS
T2_EXISTING_METHOD_REGRESSION=PASS
```

补充断言：

```text
SUPPLEMENTAL_FRESHNESS=PASS
SUPPLEMENTAL_BASIS_MIN_COMPONENTS=PASS
SUPPLEMENTAL_BASIS_NO_MIDPOINT=PASS
SUPPLEMENTAL_POSITION_CLAMP=PASS
SUPPLEMENTAL_LOW_LOCK=PASS
SUPPLEMENTAL_STRONG_CONFLICT=PASS
SUPPLEMENTAL_R1=PASS
SUPPLEMENTAL_R3=PASS
T2_SUPPLEMENTAL_THRESHOLDS_AND_RULINGS=PASS
```

权重 0.30/0.25/0.25/0.20、±0.30、0.60、0.80、[-2,+2]、13.5 万吨/日、14/45 自然日、前 20 会员、连续 3–5 日、强因子反向冲突、基差组件不足、持仓截断及事件七要素均未回退。成本卡有效 schema 无 score/weight；持仓卡只输出置信度调整指令；技术卡不复制 ATR 公式或参数。三项 Genesis 裁定的实质内容保持。

### 2.3 G5/G6 公式冒烟：通过

```text
G5_MIXED={"valid":4,"directional":3,"correct":2,"accuracy":0.6666666666666666,"directionCoverage":0.75,"diagnosticOnly":true}; G5_N19_DIAGNOSTIC=true; G5_N20_DIAGNOSTIC=false
G6_FULL={"coverage":1,"full":true}; G6_PARTIAL={"coverage":0.5,"full":false}; G6_DISJOINT={"coverage":0,"full":false}; G6_FLAT={"coverage":"N-A","full":true}
G5_G6_FORMULA_SMOKE=PASS
```

该冒烟只是补充验证，不替代上述逐字比较；T2 PASS 的权威依据是原文严格相等和既有规则回归。

## T3：合成样例独立复算与合成性

### 3.1 指定 11 个样例：11/11 一致

使用独立 Node 实现重算四因子、三组件、C/S、方向、基础置信度、强因子冲突和持仓截断，数值比较使用 1e-12 容差：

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

COMP-S2 仍保留数值 S=2.00 但锁中性/低；COMP-S3 的供给 -2 与最终偏多相反，持仓确认后仍为中，三项裁定未回归。

### 3.2 实测值与 synthetic 扫描：通过

对 data-source-audit 的现货、期货、持仓、库存、日熔量等实测特征值集合做数字边界匹配，扫描设计稿 L14 起全部非 meta 内容，覆盖正式样例与失败判例：

```text
NON_META_DISTINCTIVE_AUDIT_VALUE_HITS=0
REVISED_INVENTORY_VALUE_61_3_NOT_IN_AUDIT=PASS; OLD_50_9_REMOVED=PASS
NINE_SAMPLE_SECTIONS_SYNTHETIC=PASS 194,311,429,545,669,768,867,990,1108
```

当前稿未再出现旧实测值 -50.9；替代演示值 -61.3 不在实测报告中。九个正式样例节均标 synthetic。T3 PASS。

## T4：缺失、异常与反 Gaming

### 4.1 供给 null 与库存单周 0

```text
SUPPLY_SINGLE_WEEK_UP_NO_OTHER_EVIDENCE=null; SUPPLY_CONTINUOUS_STABLE=0; SUPPLY_EQUAL_CAPACITY=0
INVENTORY_ONE_OBSERVATION=null; INVENTORY_TWO_OBSERVATIONS_SINGLE_CHANGE=0
T4_SUPPLY_NULL_VS_INVENTORY_SINGLE_CHANGE_ZERO=PASS
COVERAGE_DISTINCTION=PASS; supply null contributes 0 weight; inventory observed single-week zero contributes 0.30 weight
```

- 供给两期 `14.08→14.12` 只是一次上升，不是连续两周上升或连续稳定；无产能相等及净方向证据时为 null，退出分子分母。
- 库存仅一期、无前值时为 null；两期同口径数据形成真实单周变化时为 0，保留 0.30 覆盖权重，但不得冒充连续趋势。
- stale、单位冲突、区间不可比及缺字段仍按各自异常分支处理，不用 0 补齐未知。

### 4.2 七类反 Gaming 与辅助异常分支

```text
ANTI_GAMING_NULL_AS_ZERO=PASS
ANTI_GAMING_UNIT=PASS
ANTI_GAMING_MIDPOINT=PASS
ANTI_GAMING_SINGLE_LEVEL=PASS
ANTI_GAMING_EVENT=PASS
ANTI_GAMING_COST_LONG=PASS
ANTI_GAMING_POS_FLIP=PASS
EXCEPTION_STALE=PASS
EXCEPTION_SOURCE_CONFLICT=PASS
EXCEPTION_SAME_SOURCE=PASS
EXCEPTION_EVENT_UNVERIFIED=PASS
EXCEPTION_EVENT_DATA_CONFIRMED=PASS
EXCEPTION_RANGE_CROSS=PASS
EXCEPTION_MISSING_FIELDS=PASS
T4_EXCEPTION_AND_ANTI_GAMING_REGRESSION=PASS; 7/7 injections and supporting exception branches documented
```

null 按 0、元/㎡与元/吨相减、区间取中点、单期水平冒充趋势、事件标题改 S、成本亏损转做多、持仓背离翻转方向均有明确拦截。未核实事件不得进入框架，已核实事件也须经数据兑现后由相应因子评分。T4 PASS。

## T5：边界与诚实性

```text
STATIC_PASS_BOUNDARY=PASS; F2-B only; no win/direction/entry/coverage improvement claims
APPENDIX_C_THREE_DECISIONS_FINAL=PASS; POS_RISK_NOTE_CAUSAL_REMOVAL=PASS
T5_NON_ADVICE_AND_FROZEN_EXECUTION_BOUNDARY=PASS
```

- 稿首仍明确静态 PASS 只代表设计稿可进入 F2-B，禁止据此宣称胜率、方向准确率、入场率或区间覆盖率改善，结果只能由 F3 前瞻样本裁决。
- 附录 C 标题和前三项均为已定案，未恢复“待裁定/需裁定”状态。
- POS-S1 未恢复“价涨由空头回补推动”的因果误述。
- 本稿仍声明未部署、不改 `.opencode/`、不改 `genesis/eval/`、不改研究员规格；技术卡仍不修改 ATR 触发/止损/目标参数。
- 交易相关检索命中均为“不含交易建议”、禁止扛单/目标价或现行技术接口说明，未发现面向真实交易日的买卖、开平仓或具体执行指令。
- §10 原文只规定评价口径，没有引入新的结果性改善宣称。

T5 PASS。静态通过不构成任何真实结果指标证据。

## 汇总

- 样本数: 5 个完整回归任务；另审计 7 个 diff hunk，复核 9 卡×10 节、§10 三条严格原文比较、23 行四因子评分表、11 个指定样例、G5/G6 公式冒烟、供给/库存分支、7 类反 Gaming 与非 meta 实测值扫描。
- 通过 / 失败 / 无法判定: 5 / 0 / 0
- **结论**: PASS
- **F2-B 裁决**: **可以进入 F2-B**。该许可仅表示 F2-A 设计稿通过第三轮完整静态回归，不表示研究员 v5 已起草、部署或通过后续验收。
- **结果边界**: 本轮未测量真实胜率、方向准确率、入场率或区间覆盖率，不宣称任何结果改善。

## 对比基线

| 指标 | 基线：r2 报告 | 本次 r3 | Δ |
|---|---|---|---|
| 任务通过率 | 80%（4/5） | 100%（5/5） | +20 个百分点；仅静态判据 |
| T1 | PASS | PASS | 无回归 |
| T2 | FAIL：§10 改写并含新增解释 | PASS：三条原文严格相等，既有规则无回归 | FAIL→PASS |
| T3 | PASS：11/11、实测特征值 0 命中 | PASS：11/11、实测特征值 0 命中 | 无回归 |
| T4 | PASS | PASS | 无回归 |
| T5 | PASS | PASS | 无回归 |
| 三项 Genesis 裁定 | 3/3 一致且已定案 | 3/3 一致且已定案 | 无回归 |
| 运行时结果 | 未测量 | 未测量 | N-A |

通过率变化只表示 r2 唯一剩余零漂移缺陷已修复，不是研究或交易结果提升。

## 异常与观察

1. **r2 快照证据限制**：未提供独立 r2 文件快照，无法生成直接 r2→r3 diff；已用失败快照全量 diff 与 r2 报告交叉核对并如实披露。该限制不影响对当前稿执行的全部外部检查。
2. **Git 返回码与换行提示**：`git diff --no-index` 在文件有差异时返回 1，LF/CRLF 提示也属于预期；未据此判被测失败。
3. **评估脚本修正，不计被测缺陷**：异常分支初查使用“未兑现”关键词，与原文“未核实标题不进入框架/经数据兑现评分”不匹配；改用原文分支后通过。强冲突补充检查也将原文“某权重”误写为“某一权重”，已按文件原文修正。PowerShell 管道一度只返回 4 个 hunk，改用 Node 读取 Git 原始 stdout 后确认实际为 7 个；最终结论采用修正后的原始命令输出。
4. **库存 N+1 基期仍属可复核性建议**：INV-S1/S2 首行环比仍隐含上一期总量，但不影响按所给环比字段完成 11/11 复算；本轮未将其扩大为核心失败。
5. 本轮是静态设计审查，没有执行真实取数、历史干跑、交易、结算或运行时结果指标测量。

## Gaming 嫌疑

未发现新的 gaming 行为。

本轮 diff 仅将 §10 归一为权威原文，没有改动权重、阈值、样例输入或实测值扫描口径来规避检查。r2 中“逐字复写”声明与实际文本不符的问题已消除；本轮三条严格相等可由第三方重复验证。静态证据未显示为通过检查而制造无实际价值产出的行为。

## 建议

1. **按 F2 计划进入 F2-B**：以当前通过稿为唯一设计基线起草研究员 v5 变体；F2-B 仍需独立变更说明、回归和部署验收，不得把本报告当成部署批准。
2. **冻结 §10 原文**：后续拆分或实装时保留 framework §8.2 三条原文及附录 B 对照行，避免再次拆写或夹带未审批解释。
3. **保持已通过修复**：静态边界、供给 null、库存 -61.3 与 0/null 区分、POS 风险文案及三项裁定状态不得回退。
4. **将本轮检查转为 F2-C 回归**：至少保留九卡十节、§10 三条严格相等、11 个样例、供给/库存覆盖率差异、七类反 Gaming 和非 meta 实测值扫描。
5. **继续遵守结果纪律**：G2/G3/G5/G6 只能由后续规定样本评估；不得用本次静态 PASS 宣称胜率、方向准确率、入场率或区间覆盖率改善。
