# meal/ — 豆粕（M，大商所）在创世体系内的运行区

建立日期：2026-12-16（用户授权：「豆粕，要在 RSI 的进化下」；数据源条件「找到另外三个就开工」已满足）。
本目录是**豆粕研究员 meal-researcher 的唯一产出区**，与 `glass/` 完全平行、互不读写。

## 一、它是什么

| 项 | 口径 |
|---|---|
| 品种 | 豆粕 M（大商所），1 手 = 10 吨 |
| 台账 | `meal/journal.md`，15 列追加式，与 glass 逐列同构 |
| 指标 | `meal/performance.json`，从台账幂等重算 |
| 北极星 | 净盈亏点数 ÷ 交易日（= 入场率 × 每笔入场平均盈亏），与 `genesis/goals.md` 逐字同定义 |
| 结算 | `meal/scripts/settle_ledger.py`（L0 规则编码，与 glass 一字未改） |
| 读数 | `meal/scripts/north_star_meal.py`（只读，不写文件） |
| 校验 | `meal/scripts/lint_meal.py`（结构不合格就拒绝结算） |
| 仓位 | `meal/scripts/sizing.py`（5 万本金 / 单笔风险 2% = 1000 元，与 scheduler 虚拟账本同口径） |
| 规格 | `.opencode/agents/meal-researcher.md`，登记于 `genesis/registry.json` 的 `meal-researcher` |

**为什么豆粕的北极星脚本是独立的**：`genesis/scripts/gate_lib.py` 把 `JOURNAL`/`PERF`/`DAILY_DIR`/`AGENT_ID`
全部硬编码成 glass。在岗关/影子关的判定路径上动它，等于动玻璃现役版本的裁决链——今晚不做。
所以豆粕 v1 用平行的 `north_star_meal.py` 取同一口径的读数，**glass 的 `north_star.py` / `gate_lib.py` / `deploy.py` 一字未改**。

## 二、数据源（2026-12-16 实测）

| 用途 | 源 | 状态 |
|---|---|---|
| 日线 OHLC/成交/持仓/结算（结算真值） | 新浪 `futures_zh_daily_sina(Mxxxx)` | OK |
| 现货 / 主力合约 / 基差 | 生意社 `futures_spot_price_previous(date=)` | OK |
| 仓单 | 东财 `futures_inventory_em` | OK |
| 外盘（美豆/美豆粕/美豆油） | 新浪外盘日线 + 东财全球快照 | OK |
| 需求端（大豆/玉米/饲料/生猪） | 搜猪 | OK |
| 期权链（情绪/波动） | 新浪豆粕期权 | OK |
| 全球平衡表 | USDA PSD API（**仅此腿走 mihomo 代理**） | OK |
| 宏观 | akshare 农业指数 | OK |
| 席位/仓单/交割官方 | 大商所 dce.com.cn | **不可用**（直连与代理均 000） |
| 钢联 mysteel | — | **禁用**（用户裁定） |

结算只用新浪合约日线；生意社做交叉核对（仅当其主力合约与台账合约一致时比对，不一致说明换月，比对无意义）。
大商所官方不可达意味着**豆粕缺席位腿**，这一条如实写进日报风险节与指标 notes，不得用别家数据冒充官方。

跨仓只读依赖：全量快照走 `/root/projects/scheduler/bin/m_data.py --json`（只读采集器，不写 virtual-book、
不推微信、不改排班）。默认 bundle 报 **10 源**；数据层的第 11 条腿是世行 Pink Sheet，需 `--pink` 显式开启
且数据陈旧（文件标注 2025-01-03 更新、末值 2024M12），**v1 不启用**。
`meal/scripts/meal_data.py` 是它的薄封装，落缓存到 `meal/data-cache/`（已 gitignore）。
数据层搬进 rsi_test 属于改代码，需要用户批准，今晚不做。

## 三、结算规则（L0 冻结，与 glass 逐字同口径）

入场：多 开盘≥触发→开盘价；elif 最高≥触发→触发价；否则未触发。空镜像。
离场：多 最低≤止损→止损（跳空低开低于止损按开盘价）；elif 最高≥目标→目标；else 收盘。空镜像。
**保守原则**：当日高低同时覆盖止损与目标 → 一律按止损结算。
盈亏（点）：多 = 离场 − 入场；空 = 入场 − 离场；>0 计盈。违规：止损被触及却未按止损离场 → 是。
已结算行不得回改；如实纠错只能由派遣方明示并在该行备注注明原因。

## 四、当前状态（2026-12-16）

- 智能体 `meal-researcher` **v1 登记为现役基线**（`genesis/goals.md`：新建智能体的首个版本直接登记为现役，作为此后比较的基线）。
- 台账 0 行，`performance.json` 尚未生成；北极星读数为 0（无样本），不代表策略好坏。
- 日度线：`scheduler/jobs/meal_pipeline.sh`，cron `45 20 * * 1-5`（2026-12-16 用户裁定由 21:15 提前，赶 21:00 夜盘开盘；与玻璃链撞上时按用户裁定并发）。
- **v1 不推微信日报**（不新增每日推送流），只在失败时告警；是否开每晚豆粕简报由用户定。

## 五、已知缺口（如实列出，不假装已完成）

1. **豆粕的三道关脚本尚未建立**：`deploy.py` / `gate_lib.py` 绑死 glass，豆粕的修复关/影子关/在岗关自动判定还不存在。
   因此 v1 只登记基线，**任何 v2 候选在 `meal_gate.py`（另写、additive）落地前不得进入影子对照**。
   按北极星判断：现在没有样本（0 笔），先建关卡等于空转，先攒样本。
2. **席位腿缺失**（大商所官方不可达），持仓类信号只能做辅助证据。
3. **换月口径**：生意社基差序列在 2026-12-08 换月（2701→2705），做序列必须先统一合约口径。
4. ~~豆粕 v1 未接入 `scheduler/bin/virtual_book.py`~~ **已接入**（2026-12-16 用户批准「豆粕也加入虚拟仓每天的PK」）：
   `virtual_book.py` 新增 meal 账（PROD/TICK/LOT_STEP/FEE 补 M 条目；信号只读本台账，口径镜像 L0
   突破单当日进当日出；行情只读 `meal/data-cache/sina-*.json`，绝不在出榜时联网）。
   每交易日 18:30 随 `track_pk.sh` 出榜；建仓/平仓事件由 `book_notify.py` 一并播报。
   meal/scripts 一字未改。

## 六、目录

```
meal/
├── README.md            本文件
├── journal.md           台账（唯一事实源）
├── performance.json     指标（脚本幂等重算，v1 尚无）
├── daily/               日报 YYYYMMDD.md（由 pipeline 创建）
├── data-cache/          取数缓存（gitignore）
└── scripts/
    ├── lib_meal.py        数据层 + 结算规则 + 指标重算
    ├── settle_ledger.py   阶段A 结算执行
    ├── north_star_meal.py 北极星只读读数
    ├── meal_data.py       取数入口（全量快照 / 单合约）
    ├── lint_meal.py       台账与指标结构校验
    └── sizing.py          5 万 / 2% 仓位换算
```
