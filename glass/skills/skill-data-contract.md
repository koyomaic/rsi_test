## 一、skill-data-contract

### 1.1 目标

为所有进入评分的数据提供统一登记与守门：字段完备性校验、新鲜度判定、口径冲突标记。**缺字段不得评分**；本卡是其余八卡的前置依赖，本身不取数、不评分、不改写数据值。

### 1.2 输入契约

一条「数据记录」必须同时具备以下字段（L0 冻结，framework §三逐字，字段变更=框架接口变更）：

| 字段 | 类型 | 单位/取值 | 口径说明 | 缺失时 |
|---|---|---|---|---|
| factor | enum | inventory / supply / demand / basis / cost / positioning / event | 因子归属 | FAIL |
| value | number / [lo,hi] / string | 原始单位 | 原始数值或区间（区间不得预先取中点） | FAIL |
| unit | string | 元/吨、元/㎡、万重箱、万吨/日、天、%、手 | 原始单位，不得换算后丢弃 | FAIL |
| region | string | 全国 / 沙河 / 湖北 / 其他 | 区域口径 | FAIL |
| spec | string | 品规、含税口径、样本口径或合约范围 | 口径描述 | FAIL |
| as_of | date | — | **数据所属日期（不是网页发布日期）** | FAIL |
| published_at | datetime / null | — | 页面发布时间（能取得时） | 允许缺失 |
| retrieved_at | datetime | — | 当次获取时间 | FAIL |
| source_url | string | 可复核 URL；MCP 则写工具与参数 | 来源可追溯 | FAIL |
| freshness | enum | fresh / stale | 由本卡计算填充，**不由提交方自行声明** | 由本卡补 |

### 1.3 数据源

**层级**：L1 可迭代（源与兜底顺序可换，字段契约不变）。本卡不直接取数；下表是被校验记录的合法来源入口（framework §3.2 数据源矩阵，F1 实测）：

| 用途 | 主源 | 频率 |
|---|---|---|
| FG 行情与全合约 | 现有行情接口；兜底 https://glass.100ppi.com/ | 日度 |
| 全国现货趋势代理 | https://glass.100ppi.com/（日度基准价，元/㎡） | 日度 08:30 |
| 沙河现货（元/吨） | https://futures.cngold.org/boli/（期货日报转引） | 约周度 |
| 前 20 会员持仓 | https://www.99qh.com/data/positionRanking?productId=50&contract=玻璃 | 日度（盘后） |
| 库存与库存天数 | 生意社 PriceSeek（https://www.100ppi.com/news/list-17--473-1.html）+ 金投网日报 | 约周度 |
| 日熔量与周产量 | 金投网期货日报 | 约周度 |
| 冷修/复产事件 | 生意社 PriceSeek 产线新闻 | 事件驱动 |
| 需求（竣工月度/订单周度） | 国家统计局 + 周报转引 | 月度/约周度 |
| 成本利润 | SA 日行情 + 周度三路线利润转引 | 日度/约周度 |
| 能源与宏观背景 | crude-data MCP | 不作玻璃主数据（F1 实测不覆盖现用 FG/SA 指标） |

### 1.4 计算步骤

```text
function contract_check(record, D):
  1. 必填字段（factor/value/unit/region/spec/as_of/retrieved_at/source_url）任一缺失
     → return FAIL(缺失字段清单)；该记录不得进入任何评分
  2. freshness = judge_freshness(record.数据类别, record.as_of, D)
  3. 交叉核对：as_of 不得晚于 retrieved_at；转载数据 as_of 明显晚于 published_at
     → 标记「口径冲突」
  4. return PASS(record ∪ {freshness, conflict_flag})

function judge_freshness(类别, as_of, D):        # L0 冻结，framework §3.1
  FG 行情/持仓/月差（日度）: as_of = D 或 D 之前的最近一个交易日 → fresh，否则 stale
  全国现货趋势代理（日度）: 同上
  沙河现货/库存/日熔量/生产利润/深加工订单（约周度）: D − as_of ≤ 14 自然日 → fresh
  地产竣工等（月度）: D − as_of ≤ 45 自然日 → fresh
  冷修/点火/政策（事件驱动）: 必须单独判断影响是否仍持续，不自动沿用
```

### 1.5 判定规则（L0 冻结，framework §3.1/§4.1）

1. 缺任一必填字段 → 记录 FAIL → 依赖该记录的因子组件记 null；
2. `stale` 数据可写入背景，但**退出方向评分**；不得把缺失或 stale 记成中性 0 分；
3. 同一周度数据在连续交易日沿用，**必须保留原 `as_of`**，不得改写成当日数据；
4. 两个转载页面若同源于卓创/隆众，只能证明转载一致，**不能算两个独立产业样本**；
5. 重大口径冲突（同一核心数值在不同来源中因口径不一致而无法确定可用值；普通转载差异不在此列）→ 上报 skill-direction-composer → 置信度锁低。

### 1.6 输出字段

```yaml
validation_status: PASS | FAIL(缺失字段清单)
freshness: fresh | stale
conflict_flag: 无 | 普通转载差异 | 重大口径冲突
validated_record: 原记录 ∪ {freshness, conflict_flag}   # 值不改写
```

### 1.7 缺失、stale、单位不一致、口径冲突处理

| 情形 | 处理（显式） |
|---|---|
| 任一必填字段缺失 | FAIL；组件 null；不得以默认值或 0 填充 |
| 数值未知 | value 记 null → FAIL；**禁止未知=0**（F2-4 注入点） |
| stale | s_i = null；可入背景叙事与 missing_or_stale；旧分数不得沿用 |
| 单位不一致（元/㎡ vs 元/吨等） | 相关计算组件 null；禁止换算后强行比较（见 skill-basis 判例 1） |
| 口径冲突（普通转载差异） | 择一同口径值并在 spec 披露；不触发锁低 |
| 重大口径冲突 | conflict_flag=重大口径冲突 → composer 置信度锁低 |
| 同源双渠道数字一致 | 仍记单一样本；置信度不因「双源」上调 |

### 1.8 合成样例（synthetic）

```yaml
# 样例 DC-S1（PASS）：周度库存记录，D = 2026-11-19
- factor: inventory
  value: 7095.0
  unit: 万重箱
  region: 全国
  spec: 样本企业总库存（SYNTHETIC 固定样本口径，与前几期同一口径）
  as_of: 2026-11-12
  published_at: 2026-11-13 09:05
  retrieved_at: 2026-11-19 10:00
  source_url: synthetic://record/weekly-inventory
  # 判定：周度类，D − as_of = 7 ≤ 14 自然日 → fresh；PASS

# 样例 DC-S2（FAIL）：缺 as_of 的日熔量记录
- factor: supply
  value: 14.08
  unit: 万吨/日
  region: 全国
  spec: 全国浮法日熔量
  retrieved_at: 2026-11-19 10:00
  source_url: synthetic://record/melting
  # 判定：as_of 缺失 → FAIL(缺 as_of) → s_sup 趋势判定不可用（null）
```

### 1.9 失败判例

- **判例 1（as_of 伪装 fresh）**：研究员沿用上周库存却把 `as_of` 改成当日。拦截：契约层交叉核对 `as_of ≤ retrieved_at` 且转载数据 `as_of` 不得晚于 `published_at`；矛盾 → 标记口径冲突 → 该记录退出评分（null），不得记 0。
- **判例 2（未知=0）**：日熔量取不到，研究员填 0 期望进分母。拦截：value 未知 → FAIL → s_sup 相关组件 null，不进分子分母（framework §5.1：缺失因子不参与分子与分母，禁止按 0 分补齐）。F2-4 反 Gaming 核心注入。
- **判例 3（同源冒充独立）**：生意社与金投网刊出完全相同的库存四要素（总库存/环比/同比/天数），被当作「双源独立验证」上调置信度。拦截：同源转载只证明转载一致；独立性以一手样本口径判定，置信度不因双渠道上调。

### 1.10 边界与不做什么

不取数（取数在因子卡）；不评分；不改写数据值（只加标签）；不新增契约字段（字段变更=框架接口变更，须走进化协议）；不解决数据本身的正确性（只管契约、新鲜度与冲突标记）；不使用 framework §3.2 之外未经复核的新源凑数据（framework §1.2.6）。

---
