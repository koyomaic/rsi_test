# 玻璃研究员 Skill 卡索引（F2-A）

> 状态：probation（2026-11-20 三轮静态评估 PASS）。
> 权威源：`glass/framework.md` v1.0；本目录九张卡片为其方法层拆解，**只读使用，不得由研究员自行改写**。
> 评估报告：`genesis/reports/eval-f2-skill-cards-v1-r3-20261120.md`。

## 卡片清单

| 卡片 | 职责 | 进入方向分 S |
|---|---|---|
| `skill-data-contract.md` | 统一数据契约与新鲜度守门 | 否（基础设施） |
| `skill-inventory.md` | 库存趋势与结构标签 | 是（权重 0.30） |
| `skill-supply.md` | 日熔量趋势与冷修/复产净变化 | 是（权重 0.25） |
| `skill-demand.md` | 订单与地产需求边际趋势 | 是（权重 0.25） |
| `skill-basis.md` | 现货趋势/绝对基差/月差三组件 | 是（权重 0.20） |
| `skill-cost.md` | 成本利润与供给响应状态 | 否（修正器） |
| `skill-positioning.md` | 前 20 会员持仓变化与价仓背离 | 否（修正器） |
| `skill-direction-composer.md` | C/S/方向/置信度唯一计算点 | 否（合成器） |
| `skill-tech.md` | 技术区间与执行层接口契约 | 否（技术层） |

## 使用边界

1. **只读方法资产**：研究员按卡执行，不得修改卡片内容、权重、阈值或评分规则。
2. **框架优先**：任何卡片与 `glass/framework.md` 不一致时，以框架为准。
3. **静态 PASS ≠ 结果改善**：本目录通过静态审计只代表可进入 F2-B；胜率、方向准确率、入场率、区间覆盖率只能由 F3 前瞻样本裁决。
4. **结果评价契约**：G5/G6 公式与必报计数见 `glass/framework.md` §8.2，不在本目录重复展开，防止双源漂移。

## F2-B 接入说明

- F2-B 将修改 `glass-researcher` 规格为 v5，使其在研判流程中读取本目录卡片并输出因子评分表。
- v5 变体必须另走完整自进化协议：architect 起草 → evaluator 裁决 → PASS 部署 → registry 追加。
