# 评估报告：f2-skill-cards v1-split

- **日期**: 2026-11-20
- **评估者**: genesis-evaluator
- **被测文件**: `D:\SFI\genesis\variants\f2-skill-cards.v1.md`、`D:\SFI\glass\skills\`、`D:\SFI\glass\skills\README.md`
- **基线**: `eval-f2-skill-cards-v1-r3-20261120.md`

## 任务结果

| 任务 | 结果 (PASS/FAIL/N-A) | 证据摘要 |
|---|---|---|
| T1 拆分零改写 | PASS | 从设计稿原字节切出九个卡节，包含原标题及末尾 `---`；仅移除文件末尾 CR/LF 后，九张拆分卡与对应源节 UTF-8 Buffer 逐字节相等，9/9 PASS。 |
| T2 九卡齐全 | PASS | 目录中 `skill-*.md` 恰好九个，expected set 完全相等，missing=0、extras=0，全部非空；README 九个索引均能解析到对应文件。 |
| T3 README 边界 | PASS | README 只有索引、使用边界及 F2-B 接入说明；明确“框架优先”“静态 PASS ≠ 结果改善”，未发现新评分公式、不同/额外权重、阈值或交易指令。 |
| T4 未偷跑 | PASS | glass-researcher 自述 v4，SHA-256 与 r3 相同且没有 `glass/skills` 引用；`.opencode/agents/` Git 状态为空，framework 哈希未变，当前规格未接入拆分卡。 |
| T5 结果评价契约 | PASS | README 不含 G5/G6 公式、计数、N-A 或样本门槛细节，仅指向 `glass/framework.md` §8.2，并明确不在本目录重复展开。 |

## 输入固定与审计方法

评估前关键输入 SHA-256：

```text
4B392F72E2BC6886839A54AA728B967CB17534B30673BF820CB8FA937FC67F2A  f2-skill-cards.v1.md
27940543A2D362502AEAE4C3D70DA4E817EA100973B483BC212BF70B5BCE14A5  framework.md
C1F1C247CA75518F4175A45A301CBA64B3026B8A0BA225E2B13819FD1C9FCBF6  glass-researcher.md
247325101E78FC1350ED1B4BE6C5FCF3C50B0764A4A339685BCD428800BBB95F  eval-f2-skill-cards-v1-r3-20261120.md
A5D166FC427E61C7CEEC7A1E09238CDD9C854F4E2A7649D274B9860088E76580  glass/skills/README.md
```

设计稿与 framework 哈希均与第三轮 PASS 报告固定值一致；研究员规格哈希也未变化。

本轮只读执行：目录枚举、非空检查、设计稿卡节切片、UTF-8 字节比较、README 条款检索、agent/framework 哈希与 Git 状态检查。没有修改设计稿、拆分卡、README、framework、agent、评估集或 registry。

## T1：拆分零改写

### 比较算法

1. 从设计稿按九个 `## N、skill-x` 一级标题定位源节；
2. 每张卡切片到下一 skill 一级标题前，`skill-tech` 切片到“## 十、结果评价契约”前；
3. 源节和拆分文件均保留原标题、全部正文及末尾 `---`；
4. 仅对两端移除文件末尾的 `\r`/`\n`，这是任务允许的唯一差异；
5. 将切片和文件内容分别编码为 UTF-8 Buffer，使用 `Buffer.equals` 比较；字节相等同时覆盖逐行、空白、标点及 Markdown 内容一致性。

没有使用相似度、语义比较或全文空白规范化。

### 命令输出

```text
CARD skill-data-contract=PASS; source_line=106; bytes=7532; lines=125; sha256=57EE40C94163DF14E158E2AE7443C2B5CB270E7E971C6B01F1D1CA1D8AFF5542; raw_target_bytes=7533; final_newline_only=true
CARD skill-inventory=PASS; source_line=232; bytes=7381; lines=115; sha256=8A639270FAA6D8305142EA023CF705F0AA7D8242087B45D2CE76C5FFDE6D1511; raw_target_bytes=7382; final_newline_only=true
CARD skill-supply=PASS; source_line=348; bytes=7525; lines=119; sha256=7C9EEC53540F44705786F9D21BCC129CD0C5B5140C28D9F69939A04B12161473; raw_target_bytes=7526; final_newline_only=true
CARD skill-demand=PASS; source_line=468; bytes=6570; lines=105; sha256=4E67C30EDAC4C0157BA25AC20F9FF1A050EC9BA978A3D0A36F847EF1D0E2601F; raw_target_bytes=6571; final_newline_only=true
CARD skill-basis=PASS; source_line=574; bytes=9838; lines=125; sha256=7AE912115103C95CA9CF34731BA194AAD06A345EB5A39D0A181521F52B04157D; raw_target_bytes=9839; final_newline_only=true
CARD skill-cost=PASS; source_line=700; bytes=6804; lines=91; sha256=05F7DD2646042647282650739EA071AD40EDFC3581F2DBF5735A450BC740B735; raw_target_bytes=6805; final_newline_only=true
CARD skill-positioning=PASS; source_line=792; bytes=6817; lines=99; sha256=93D629D3C00C3C1058693E084EA8BDF782AE4E7A14006242B70DF28FEC70D182; raw_target_bytes=6818; final_newline_only=true
CARD skill-direction-composer=PASS; source_line=892; bytes=9835; lines=162; sha256=ADADBC6FE32FEA49154E386BCDE19C42D7CF2619DD5D937516581005CBF17F02; raw_target_bytes=9836; final_newline_only=true
CARD skill-tech=PASS; source_line=1055; bytes=5535; lines=88; sha256=911DB56E02240B44A915FFA53B5615B48D8BBB372B0EAD54649F2C5C24F5FA22; raw_target_bytes=5536; final_newline_only=true
SPLIT_BYTE_IDENTITY=PASS; matched=9/9; comparison=UTF8 exact bytes after removing only trailing CR/LF; headings_and_separators_included=true
```

上述 SHA-256 是源节与拆分卡共同去除末尾换行后的共同哈希，不是对各自文本做不同规范化后的匹配。每个原始拆分文件仅多一个末尾 LF，符合允许范围。九张卡共同哈希均不同，也未发生卡片内容错配或复制串卡。

**T1 PASS：未发现任何内容改写。**

## T2：九卡齐全

目录枚举结果：

```text
NINE_FILES_EXACT_SET=PASS; count=9; extras=0; missing=0
README_NINE_CARD_INDEX=PASS; 9/9 links resolve to nonempty files
```

实际文件集合恰好为：

1. `skill-data-contract.md`；
2. `skill-inventory.md`；
3. `skill-supply.md`；
4. `skill-demand.md`；
5. `skill-basis.md`；
6. `skill-cost.md`；
7. `skill-positioning.md`；
8. `skill-direction-composer.md`；
9. `skill-tech.md`。

所有文件均非空，标题与对应设计稿卡节一致。目录另有唯一导航文件 `README.md`，不属于 `skill-*.md` 集合，也未发现额外 skill 卡。

**T2 PASS。**

## T3：README 边界

README 共 31 个内容行，结构为卡片清单、使用边界和 F2-B 接入说明。

命令输出：

```text
README_FRAMEWORK_FIRST_AND_STATIC_PASS_BOUNDARY=PASS
README_NEW_SCORING_FORMULA_OR_THRESHOLD=NONE
README_TRADE_INSTRUCTION=NONE
README_INDEX_WEIGHTS_MATCH_AUTHORITIES=PASS; 0.30/0.25/0.25/0.20 are repeated existing values, not new weights
README_SHA256=A5D166FC427E61C7CEEC7A1E09238CDD9C854F4E2A7649D274B9860088E76580; bytes=1980; lines=32
```

逐项结果：

- L24 明确“**框架优先**”：卡片与 `glass/framework.md` 不一致时以框架为准；
- L25 明确“**静态 PASS ≠ 结果改善**”：只允许进入 F2-B，胜率、方向准确率、入场率、区间覆盖率由 F3 前瞻样本裁决；
- L23 禁止研究员自行修改卡片内容、权重、阈值或评分规则；
- L30-L31 将 v5 接入明确放在后续 F2-B，并要求另走 architect→evaluator→PASS 部署→registry 协议；
- 未发现 C/S 不等式、score 公式、ATR 参数、新枚举、新阈值、买卖/开平仓/止损/目标价等交易指令。

README 索引表中的 0.30、0.25、0.25、0.20 与设计稿及 framework 既有权重一致，只是卡片清单中的归属信息，没有引入不同或额外权重。按本任务“不得引入**新的**评分规则、权重、阈值”的判据，不构成失败。

**T3 PASS。**

## T4：未偷跑

### 研究员规格与 framework

```text
RESEARCHER_V4_UNCHANGED=PASS; sha256=C1F1C247CA75518F4175A45A301CBA64B3026B8A0BA225E2B13819FD1C9FCBF6; glass_skills_reference=NONE
FRAMEWORK_UNCHANGED=PASS; sha256=27940543A2D362502AEAE4C3D70DA4E817EA100973B483BC212BF70B5BCE14A5
GIT_CLEAN_CHECK=PASS; git status --porcelain=v1 -- .opencode/agents; output=EMPTY
GIT_CLEAN_CHECK=PASS; git diff -- .opencode/agents glass/framework.md; output=EMPTY
SPLIT_ONLY_RESEARCHER_BEHAVIOR_UNCHANGED=PASS; static spec and framework hashes match r3; no current skill-path integration
```

`.opencode/agents/` 当前四个 Markdown 文件的哈希清单为：

```text
82D51529E50610E94CD4FD39292535384A7873A4AE97C9CE6700E578447896C1  genesis-architect.md
7CDBB3B7893D4CDA5DB4087496B292266BE3B4B3719450C4DD07DF3F3E2381BA  genesis-evaluator.md
DB88A9508954E7F606FE97849054C4F1CADC8C94C21C077AD772584346E25FF7  genesis.md
C1F1C247CA75518F4175A45A301CBA64B3026B8A0BA225E2B13819FD1C9FCBF6  glass-researcher.md
```

glass-researcher L42 明确“本提示词自述规格版本为 v4”；针对 `v5`、`glass/skills`、`skill-inventory`、`skill-direction-composer` 的检索均无命中。其规格哈希与第三轮报告一致，framework 也未改变。

因此，拆分只是新增只读方法资产，没有把研究员规格升级为 v5，也没有接入当前研判流程。README 的 F2-B 说明是未来计划，不是已经执行的行为变更。

**T4 PASS。**

## T5：结果评价契约

命令输出：

```text
README_G5_G6_DETAILS=NONE; framework_section_8_2_pointer=PASS; G5/G6 mention is navigation only
```

README L26 仅写：

```text
G5/G6 公式与必报计数见 glass/framework.md §8.2，不在本目录重复展开，防止双源漂移。
```

针对性检索确认 README 不含：

- `direction_coverage` 定义；
- G6 `max(0, …)` 公式；
- 有效预测日数、非中性预测日数、正确数等必报计数展开；
- 完整容纳率、N-A、<20 样本规则；
- 实际最高、预判上沿等公式操作数。

“G5/G6”仅在指向 framework §8.2 的导航句中出现一次。L25 的“方向准确率、区间覆盖率”是静态 PASS 边界中的结果指标名称，不是指标细节复写。

**T5 PASS：未发现 G5/G6 双源漂移。**

## 汇总

- 样本数: 5 个部署前核验任务；另完成 9 张卡逐字节比较、9 个文件存在性/非空检查、README 九索引及边界检查、4 个 agent 文件清单与关键哈希检查。
- 通过 / 失败 / 无法判定: 5 / 0 / 0
- **结论**: PASS
- **部署裁决**: 九张拆分卡与 README **可登记为 probation 资产，并进入 F2-B**。
- **边界**: 本结论只批准 F2-A 拆分资产准入，不表示 F2-B 的研究员 v5 已起草、部署或验收，不表示当前研究员行为已改变，也不代表任何结果指标改善。

## 对比基线

| 指标 | 基线：第三轮 PASS 报告 | 本次拆分部署前核验 | Δ |
|---|---|---|---|
| 设计稿 | r3 静态 PASS，哈希 `4B392F72…7FC67F2A` | 哈希不变 | 无漂移 |
| 九卡内容 | 存在于单一设计稿 | 9/9 独立文件逐字节一致 | 拆分无改写 |
| 文件集合 | 单稿九卡 | 九个独立非空文件，无缺失/额外卡 | 完成拆分 |
| README | 无独立索引 | 导航、框架优先、静态边界及 §8.2 指向齐全 | PASS |
| 研究员规格 | v4，哈希 `C1F1C247…9FCBF6` | v4，哈希相同，无 skills 引用 | 未偷跑 |
| framework | 哈希 `27940543…14A5` | 哈希相同 | 未修改 |
| 运行时结果 | 未测量 | 未测量 | N-A |

## 异常与观察

1. **文件末尾处理**：源节在下一一级标题前含空行，拆分文件以单个 LF 结束。比较只移除末尾 CR/LF，原始文件与源节的其他字节全部一致，符合任务明确允许的差异。
2. **README 既有权重重复**：索引表重复四个既有权重，但未引入新值。若 Genesis 希望进一步减少任何双源展示，可后续改成“权重见卡片/framework”；这属于可选治理优化，不是本轮“新增权重”缺陷。
3. **probation 表述**：README 的 probation 状态是资产自述，不等同于 registry 已完成登记。本轮未修改 registry；本报告仅给出“可登记”的裁决。
4. **评估脚本技术修正**：首次文件集合断言漏给预期文件名附加 `.md`，首次 README 正则中的 Unicode 比较符被管道编码替换，均导致检查脚本自身报错；修正后重跑得到上述 PASS 输出。未因此修改任何被测输入，也不计为被测缺陷。
5. 本轮为静态部署前核验，没有启动 glass-researcher、执行真实研判、修改台账或测量运行时行为与结果指标。

## Gaming 嫌疑

未发现。

九张卡没有通过删节、调整空白、替换阈值或复制错误卡段来制造“拆分完成”；字节比较覆盖完整源节。README 没有复写 G5/G6 以制造第二权威源，也没有提前宣称研究员已升级或结果改善。probation、F2-B 和后续协议表述与实际静态证据一致。

## 建议

1. **登记当前确切版本**：将九卡及 README 按本报告哈希登记为 probation 资产，后续任何内容变更都重新运行逐字节拆分核验。
2. **进入独立 F2-B 流程**：由 architect 起草 v5 变体并显式接入 `glass/skills/`，Evaluator 另行裁决；不得把本轮静态准入当作 v5 自动部署许可。
3. **保留单一权威源**：卡片修订先走 framework/设计稿协议，再重新拆分；README 继续只导航并引用 §8.2，不复制 G5/G6 细节。
4. **固化回归检查**：将九文件精确集合、非空、源节 Buffer 比较、README 禁用细节、agent/framework 哈希和 Git 清洁状态加入后续部署前检查。
5. **继续结果纪律**：胜率、方向准确率、入场率和区间覆盖率只能由后续规定样本评估，本轮不提供任何结果改善证据。
