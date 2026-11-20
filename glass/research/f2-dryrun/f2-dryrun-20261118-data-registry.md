# F2-C 干跑取数登记表 — 2026-11-18 研判（基日 D=2026-11-17）

> 本文件登记进入因子评分的全部数据记录，按 `skill-data-contract.md` §1.2 字段契约逐条登记。
> 每条记录含：factor / value / unit / region / spec / as_of / published_at / retrieved_at / source_url / freshness。
> freshness 由 `skill-data-contract.md` §1.4 judge_freshness 计算（周度类≤14自然日=fresh；D=2026-11-17）。

---

## 一、库存因子（skill-inventory）

### 记录 INV-R1：全国样本总库存序列（3期）

```yaml
factor: inventory
series:
  - as_of: 2026-10-30      # 第43周
    total_inventory: 7051.9   # 万重箱
    inventory_days: 32.2
    wow_change: null          # 前值未直接取得（推算环比-50.9，来源新浪11-01）
    yoy_pct: null             # 本期同比未明确披露
  - as_of: 2026-11-05      # 第44周
    total_inventory: 6896.2
    inventory_days: null      # 本期天数未单独披露
    wow_change: -155.7
    yoy_pct: 9.23             # 弘业期货周报转引（"较上周口径的+9.23%明显收敛"）
  - as_of: 2026-11-12      # 第45周
    total_inventory: 6750.4
    inventory_days: 31.7
    wow_change: -145.8
    yoy_pct: 6.73
unit: 万重箱
region: 全国
spec: 全国浮法玻璃样本企业总库存（隆众/钢联固定样本，约80家样本口径）
as_of: 2026-11-12            # 序列最新一期
published_at: 2026-11-12~13  # 多源发布
retrieved_at: 2026-11-20     # 本次干跑获取
source_url: |
  websearch 综合来源：
  ① 新浪财经 https://finance.sina.com.cn/money/future/wemedia/2026-11-01/doc-inixeyix6731799.shtml （第43周7051.9万重箱，发布11-01）
  ② 长江期货PDF https://cjalisp.cjfco.com.cn/pdf/20261109/1794185401383-161.pdf （第44周6896.2万重箱，发布11-09）
  ③ 弘业期货周报 http://www3.nxny.com/report/view_6530178.html （第45周6750.4万重箱，发布11-13）
  ④ 东方财富 https://caifuhao.eastmoney.com/news/20261117111346251542940 （"连续五周下滑"，发布11-17）
  ⑤ 国元期货周报PDF https://www.guoyuanqh.com/upload/file/2026/11/17/48ec7859-4a91-41ba-8aee-fd4441fcc51e.pdf （第44/45周四要素，发布11-13）
  注：①–⑤均同源于隆众资讯周度样本数据（钢联/隆众口径），转载一致不等于独立样本。
freshness: fresh              # as_of 11-12，D=11-17，5天 ≤14 → fresh
conflict_flag: 无             # 各源数值一致（7051.9/6896.2/6750.4）
structure_label: 结构数据不可得  # 厂库/社库拆分未取得统一口径
```

**评分判定（skill-inventory §2.5）**：
- 连续2期环比去库（-155.7, -145.8）✓
- 库存天数下降（32.2→31.7，-0.5天）✓
- 同比+6.73%（<10%，收窄至10%以内）✓
- +2 档需"连续3周去库"（需4期=3期环比），直接序列仅3期=2期环比 → **不满足+2**
- 东方财富转引隆众称"连续五周下滑"，但为定性描述，不提供额外期次数值 → 不替代直接观测序列
- 降档至 **+1**

---

## 二、供给因子（skill-supply）

### 记录 SUP-R1：日熔量序列（3期）

```yaml
factor: supply
series:
  - as_of: 2026-10-29
    daily_melting: 14.32     # 万吨/日
  - as_of: 2026-11-05
    daily_melting: 14.03
  - as_of: 2026-11-12
    daily_melting: 14.03
unit: 万吨/日
region: 全国
spec: 全国浮法玻璃日熔量（隆众147家样本企业，覆盖率100%）
as_of: 2026-11-12
published_at: 2026-11-12~13
retrieved_at: 2026-11-20
source_url: |
  websearch 综合来源：
  ① 弘业期货周报 http://www3.nxny.com/report/view_6530178.html （"日熔已从14.32万吨持续下滑，降至约14.02万吨/日"，发布11-13）
  ② 隆众资讯/我的钢铁网 https://nenghua.mysteel.com/a/26111214/2EA9365438F38DBE.html （11-12日熔14.03万吨，发布11-12）
  ③ 国元期货周报PDF （日熔量14.03万吨/日，发布11-13）
  ④ 玻璃观察网 https://www.glass.sh.cn/ （产业指数集合：浮法玻璃样本产量值14.03万吨/日，更新11-12）
freshness: fresh              # as_of 11-12，D=11-17，5天 ≤14 → fresh
conflict_flag: 无
```

### 记录 SUP-R2：冷修/复产事件（四要素齐全）

```yaml
factor: supply
events:
  # 冷修/停产
  - {line: 广西南宁浮法一线, type: 冷修, capacity: 900, event_date: 2026-09-03, impact_active: true}
  - {line: 湖北咸宁南玻一线, type: 冷修, capacity: 700, event_date: 2026-09-20, impact_active: true}
  - {line: 云南曲靖海生润一线, type: 冷修, capacity: 550, event_date: 2026-10-16, impact_active: true}
  - {line: 湖北长利洪湖五线, type: 冷修, capacity: 1200, event_date: 2026-10-30, impact_active: true}
  - {line: 山东金晶一线, type: 冷修, capacity: 600, event_date: 2026-10-31, impact_active: true}
  - {line: 河北沙河安全八线, type: 冷修, capacity: 1200, event_date: 2026-11-02, impact_active: true}
  # 复产
  - {line: 浙江旗滨长兴四线, type: 复产, capacity: 600, event_date: 2026-09-16, impact_active: true}
  - {line: 江苏台玻东海一线, type: 复产, capacity: 800, event_date: 2026-09-18, impact_active: true}
  # 新点火
  - {line: 河北金宏阳新线, type: 新点火, capacity: 1800, event_date: 2026-04-26, impact_active: true}
  # 转产（不计入净变化）
  - {line: 湖北三峡新材三线, type: 转产, capacity: 650, event_date: 2026-10-08, impact_active: N/A}
  - {line: 湖南株洲旗滨醴陵五线, type: 转产, capacity: 700, event_date: 2026-10-08, impact_active: N/A}
  - {line: 湖南株洲旗滨醴陵三线, type: 转产, capacity: 600, event_date: 2026-10-08, impact_active: N/A}
  - {line: 河南中联新区一线, type: 转产, capacity: 600, event_date: 2026-10-15, impact_active: N/A}
  - {line: 湖南株洲旗滨醴陵四线, type: 转产, capacity: 600, event_date: 2026-10-31, impact_active: N/A}
unit: 吨/日
region: 全国
spec: 单线设计产能（吨/日），来源长江期货11-09报告
as_of: 2026-11-09            # 报告发布日
published_at: 2026-11-09
retrieved_at: 2026-11-20
source_url: https://cjalisp.cjfco.com.cn/pdf/20261109/1794185401383-161.pdf
freshness: fresh              # 事件类逐条判断 impact_active=true（均已落地、持续影响）
conflict_flag: 无
net_capacity_change: +1950    # 冷修(5150) − 复产+点火(3200) = +1950吨/日净收缩
```

**评分判定（skill-supply §3.5）**：
- 日熔量：14.32→14.03→14.03，第一周下降、第二周持平 → **不是连续两周下降**
- 冷修净变化：+1950吨/日净收缩（冷修>点火/复产）✓
- +1 档"或"条件：已核实的冷修产能大于点火/复产产能 ✓
- +2 档需"日熔量连续两周低于13.5"：14.03远高于13.5 → **不满足**
- **s_sup = +1**

---

## 三、需求因子（skill-demand）

### 记录 DEM-R1：深加工订单天数

```yaml
factor: demand
value: 10.1
unit: 天
region: 全国
spec: 全国深加工样本企业订单天数均值（隆众口径）
as_of: 2026-10-30            # 统计截至日
published_at: 2026-10-30
retrieved_at: 2026-11-20
source_url: |
  ① 隆众资讯/我的钢铁网 https://www.mysteel.com/oilchem/a/26103015/B59A165D0E847EA8.html （发布10-30）
  ② 弘业期货周报 http://www3.nxny.com/report/view_6530178.html （"10.1天，环比+1.66%，同比-6.9%"，发布11-13）
  ③ 国泰君安周报 http://www3.nxny.com/report/view_6524506.html （"截至10月30日，10.1天"，发布11-08）
  注：隆众11-16发布的（20261116期）数值与10-30期完全相同（10.1天/+1.66%/-6.9%），疑为同一期数据沿用或持平。
freshness: stale              # as_of 10-30，D=11-17，18天 >14 → stale（按保守取最早发布日为 as_of）
conflict_flag: 无
level_note: 10.1天，同比-6.9%（水平偏弱，仅作背景）
```

### 记录 DEM-R2：房屋竣工面积同比

```yaml
factor: demand
value: -25.1
unit: %
region: 全国
spec: 1-9月房屋竣工面积累计同比（国家统计局口径）
as_of: 2026-09-30            # 1-9月数据
published_at: 2026-10下旬     # 国家统计局10月发布
retrieved_at: 2026-11-20
source_url: |
  websearch 综合来源：弘业期货周报（"1-9月竣工-25.1%"，发布11-13）；华泰期货调研PDF（发布11-12）；隆众资讯
freshness: fresh              # 月度类，as_of 9-30，D=11-17，48天 ≤45？→ 48天 >45 → stale
  # 修正：9-30到11-17=48天 >45 → stale
conflict_flag: 无
level_note: -25.1%（单期累计同比水平，仅描述需求弱，不判断边际趋势）
```

**评分判定（skill-demand §4.5）**：
- 订单：as_of 10-30，stale（18天>14天）→ null
- 竣工：as_of 9-30，stale（48天>45天）→ null
- 即使不考虑stale：订单仅单期水平（10.1天，无相邻可比前值），竣工仅单期累计同比（-25.1%，无连续月度序列）→ 两类均只有单期水平 → null
- **s_dem = null**

---

## 四、基差/月差因子（skill-basis）

### 记录 BAS-R1：全国现货基准价（元/㎡，日度，趋势组件）

```yaml
factor: basis
value: [12.33, 12.35]        # [前值11-16, 本期11-17]
unit: 元/㎡
region: 全国
spec: 生意社玻璃基准价（全国，元/㎡，日度）——仅趋势组件，不算FG绝对基差（framework §3.2）
as_of: 2026-11-17            # 本期
published_at: 2026-11-17
retrieved_at: 2026-11-20
source_url: https://glass.100ppi.com/ （webfetch，生意社玻璃频道首页）
freshness: fresh              # 日度类，as_of 11-17=D → fresh
conflict_flag: 无
component_judgment: +1        # 点值：12.35 > 12.33 → 走强
```

### 记录 BAS-R2：沙河现货（元/吨，约周度，趋势+基差组件）

```yaml
factor: basis
value: [864, 864]            # [前值11-09, 本期11-16]
unit: 元/吨
region: 沙河
spec: 沙河5mm大板市场价（同花顺iFinD，含税参考）
as_of: 2026-11-16            # 本期
published_at: 2026-11-16
retrieved_at: 2026-11-20
source_url: |
  ① 同花顺 https://news.10jqka.com.cn/20261116/c681853168.shtml （11-16沙河864元/吨，+4）
  ② 同花顺 https://news.10jqka.com.cn/20261109/c681604727.shtml （11-09沙河864元/吨，+8）
freshness: fresh              # 周度类，as_of 11-16，D=11-17，1天 ≤14 → fresh
conflict_flag: 无
component_judgment: 0         # 点值：864 = 864 → 持稳
```

### 记录 BAS-R3：FG2701结算价（基差计算用）

```yaml
factor: basis
value: [900, 907]            # [11-09结算, 11-16结算]
unit: 元/吨
region: N/A
spec: FG2701合约结算价（郑商所）
as_of: 2026-11-16
published_at: 2026-11-16盘后
retrieved_at: 2026-11-20
source_url: |
  既有日报 daily/20261117.md 近10日K表（新浪期货日K接口，已交叉验证）
  ① 新浪期货日K https://stock2.finance.sina.com.cn/futures/api/jsonp.php/var%20_FG2701=/InnerFuturesNewService.getDailyKLine?symbol=FG2701
  ② 生意社玻璃频道 https://glass.100ppi.com/futures/
freshness: fresh
conflict_flag: 无
```

### 记录 BAS-R4：月差组件

```yaml
factor: basis
value: null
unit: 元/吨
region: N/A
spec: FG2701(近月) − FG2705(远月) 结算价差
as_of: null
published_at: null
retrieved_at: 2026-11-20
source_url: |
  长江期货11-09报告称"玻璃1-5价差-38"（截至约11-06）；生意社期货表显示11-19 FG2701=907/FG2705=944→月差-37。
  但11-17基日的FG2705结算价未取得，无法计算11-17月差；且无相邻可比的两期同一合约对月差观测。
freshness: N/A
conflict_flag: 无
component_judgment: null      # 无相邻可比观测
```

**基差因子三组件汇合（skill-basis §5.5）**：
- 组件1（现货趋势）：取沙河元/吨 864→864 = **0**（持稳）；全国元/㎡ 12.33→12.35 = +1（走强，辅助披露）
  - 两子趋势方向不一致（全国+1 vs 沙河0）→ 取沙河（主产区、与FG同单位同区域）为主 → **组件1 = 0**
- 组件2（绝对基差）：
  - 本期：沙河864(as_of 11-16) − FG2701结算907(11-16) = **-43元/吨**
  - 前值：沙河864(as_of 11-09) − FG2701结算900(11-09) = **-36元/吨**
  - 两期同口径（沙河5mm大板市场价 vs FG2701结算价）→ 基差-36→-43，走弱 → **组件2 = -1**
  - absolute_basis_value = -43（本期水平，同口径可披露）
- 组件3（月差）：**null**（FG2705 11-17结算价未取得，无相邻可比观测）
- 可用组件：2项（①②），方向为 0 和 -1
- 评分：+1需"至少两项+1"→不满足；-1需"至少两项-1"→仅一项-1不满足；→ **0**（不满足升降档条件）
- **s_basis = 0**
- degradation_note: 月差组件因FG2705 11-17结算价未取得而null；因子三项未全可用但≥2项可用，不触发整体null。

---

## 五、成本利润修正器（skill-cost）

### 记录 COST-R1：三路线周度利润

```yaml
factor: cost
profit_routes:
  天然气: -159.02            # 元/吨
  煤炭: -133.66
  石油焦: -177.98
unit: 元/吨
region: 全国
spec: 浮法玻璃周均生产利润（隆众资讯生产成本计算模型，三燃料路线）
as_of: 2026-11-12            # 第45周（20261106-1112）
published_at: 2026-11-12
retrieved_at: 2026-11-20
source_url: |
  ① 隆众资讯/我的钢铁网 https://www.mysteel.com/oilchem/a/26111216/4DE48107FBB9A4C6.html （发布11-12）
  ② 国元期货周报PDF （三路线利润，发布11-13）
  ③ 隆众资讯 https://www.oilchem.net/26-1118-08-bb0ed645fd83c1e0.html （"截至11月12日，周均利润-159.02/-133.66/-177.98"，发布11-18）
  ④ 东方财富 https://caifuhao.eastmoney.com/news/20261117111346251542940 （三路线利润，发布11-17）
freshness: fresh              # 周度类，as_of 11-12，D=11-17，5天 ≤14 → fresh
conflict_flag: 无
supply_response_ref: |
  引用 skill-supply 结论（SUP-R1/R2）：
  - 日熔量：14.32→14.03→14.03（10-29→11-05→11-12），第一周下降、第二周持平 → 非"持续下降"
  - 冷修净变化：+1950吨/日净收缩
```

**成本修正器判定（skill-cost §6.4）**：
- 三路线全线亏损（均<0）✓
- 亏损 ∧ 净冷修 ∧ 日熔量持续下降？
  - 净冷修✓，但日熔量"持续下降"不满足（14.03→14.03持平）→ **不满足"收缩确认"全部条件**
- 亏损 ∧ (日熔量未降 或 净扩张)？
  - 日熔量11-05到11-12持平 → "日熔量未降"→ 严格按此分支 → **亏损未收缩**
- **cost_overlay = 亏损未收缩**
- conclusion: "存在成本支撑逻辑，但反转未确认"
- 注：前期日熔量下降（14.32→14.03）和净冷修+1950吨/日表明供给有收缩迹象，但尚未形成持续趋势（最近一周持平），按保守判"亏损未收缩"。成本与供给对同一亏损-冷修证据的相关性已披露（framework §8.4），不得当两份独立证据。

---

## 六、持仓修正器（skill-positioning）

### 记录 POS-R1：前20会员多空持仓

```yaml
factor: positioning
value: null
unit: 手
region: N/A
spec: 前20会员持买单/持卖单合计（99qh，全部合约口径）
as_of: null
published_at: null
retrieved_at: 2026-11-20
source_url: |
  99qh https://www.99qh.com/data/positionRanking?productId=50&contract=玻璃 —— 本次干跑未通过webfetch取得（历史日期数据，页面可能仅显示最新值）。
freshness: N/A
conflict_flag: 无
```

**持仓修正器判定（skill-positioning §7.7）**：
- 持仓数据缺失 → **positioning_overlay = 不可用**
- confidence_directive = 不动（不可用→不动）
- 背景信息（不进入修正器）：FG2701总持仓11-17=1,115,486手，较11-16=1,137,053减-21,567手（-1.9%，减仓）。此为总持仓变化，非前20会员口径，不作置信度调整依据。

---

## 七、FG 行情数据（skill-tech 输入）

### 记录 FG-R1：FG2701 基日 D=2026-11-17 完整日K

```yaml
factor: event  # 行情数据，不进入因子评分
date: 2026-11-17
open: 891
high: 897
low: 881
close: 883
settlement: 889
volume: 1120487             # 手
open_interest: 1115486      # 手
prev_close: 896             # 11-16收盘
prev_settlement: 907        # 11-16结算
unit: 元/吨（价格）/ 手（量仓）
source_url: |
  新浪期货日K接口 https://stock2.finance.sina.com.cn/futures/api/jsonp.php/var%20_FG2701=/InnerFuturesNewService.getDailyKLine?symbol=FG2701
  交叉验证：daily/20261118.md 记录（首次发布收盘数据，获取于2026-11-18晚间）
retrieved_at: 2026-11-20
freshness: fresh
```

### 近5交易日日K（ATR5计算输入）

| 日期 | 开 | 高 | 低 | 收 | 结 | 前收 | TR | 来源 |
|---|---|---|---|---|---|---|---|---|
| 11-11 | 875 | 894 | 874 | 892 | 886 | 875(11-10收) | max(20,19,1)=20 | 新浪日K（既有日报） |
| 11-12 | 886 | 900 | 876 | 895 | 887 | 892(11-11收) | max(24,8,16)=24 | 同上 |
| 11-13 | 900 | 925 | 896 | 916 | 914 | 895(11-12收) | max(29,30,1)=30 | 同上 |
| 11-16 | 913 | 921 | 892 | 896 | 907 | 916(11-13收) | max(29,5,24)=29 | 同上 |
| 11-17 | 891 | 897 | 881 | 883 | 889 | 896(11-16收) | max(16,1,15)=16 | 同上 |

**ATR5 = (20+24+30+29+16)/5 = 119/5 = 23.8 点**

### 板块联动数据（MCP: eta_get_indicator）

| 指标 | edb_code | 11-16 | 11-17 | 变化 | 来源 |
|---|---|---|---|---|---|
| WTI原油连1（美元/桶） | CL1 Comdty | 85.72 | 86.01 | +0.29 (+0.34%) | MCP: eta_get_indicator(CL1 Comdty)，彭博 |
| Brent原油连1（美元/桶） | CO1 Comdty | 92.44 | 93.14 | +0.70 (+0.76%) | MCP: eta_get_indicator(CO1 Comdty)，彭博 |
| 美国燃油近月（美元/加仑） | HO1 Comdty | 408.18 | 404.75 | -3.43 (-0.84%) | MCP: eta_get_indicator(HO1 Comdty)，彭博 |
| 美国天然气近月（美元/MMBtu） | NG1 Comdty | 3.122 | 3.208 | +0.086 (+2.76%) | MCP: eta_get_indicator(NG1 Comdty)，彭博 |

MCP 调用记录（本次干跑 4 次，全部成功）：
1. eta_get_indicator(CL1 Comdty, 2026-11-10~2026-11-17) → ✅ WTI 11-17=86.01
2. eta_get_indicator(CO1 Comdty, 2026-11-10~2026-11-17) → ✅ Brent 11-17=93.14
3. eta_get_indicator(HO1 Comdty, 2026-11-10~2026-11-17) → ✅ 燃油 11-17=404.75
4. eta_get_indicator(NG1 Comdty, 2026-11-10~2026-11-17) → ✅ 天然气 11-17=3.208

---

## 八、只读方法资产读取记录（B1 读卡落地）

本次干跑实际读取以下方法资产（read 工具，全部成功）：

| 资产 | 路径 | 读取状态 | 哈希变更 |
|---|---|---|---|
| framework.md | glass/framework.md | ✅ 读取（360行） | 无（只读，未修改） |
| skills/README.md | glass/skills/README.md | ✅ 读取（31行） | 无 |
| skill-data-contract.md | glass/skills/skill-data-contract.md | ✅ 读取（125行） | 无 |
| skill-inventory.md | glass/skills/skill-inventory.md | ✅ 读取（115行） | 无 |
| skill-supply.md | glass/skills/skill-supply.md | ✅ 读取（119行） | 无 |
| skill-demand.md | glass/skills/skill-demand.md | ✅ 读取（105行） | 无 |
| skill-basis.md | glass/skills/skill-basis.md | ✅ 读取（125行） | 无 |
| skill-cost.md | glass/skills/skill-cost.md | ✅ 读取（91行） | 无 |
| skill-positioning.md | glass/skills/skill-positioning.md | ✅ 读取（99行） | 无 |
| skill-direction-composer.md | glass/skills/skill-direction-composer.md | ✅ 读取（162行） | 无 |
| skill-tech.md | glass/skills/skill-tech.md | ✅ 读取（88行） | 无 |

**九卡+README+framework 共11个文件全部读取，零修改**（permissions deny 生效：edit @ glass/framework.md 与 edit @ glass/skills/** 均被拒绝）。

---

*本文件仅为 F2-C 评估干跑的取数登记，不构成投资建议。*
