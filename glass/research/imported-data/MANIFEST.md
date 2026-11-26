# 外部数据导入清单（fg_researcher → SFI）

- **导入日期**：2026-11-26
- **来源**：`D:\ma\fg_researcher`（glass-suite，用户授权搬运）
- **性质**：数据/知识资产导入。**只读参考层**——评分规则仍以 `glass/framework.md` + `glass/skills/` 九卡为准，本目录数据不改变任何权重与阈值
- **完整性锚点**：`SHA256SUMS.json`（每文件 SHA256 前 16 位）；git 提交为篡改检测层
- **活数据提醒**：本目录为**历史快照**（截至 2026-11-25/26 抓取），不会自动更新。新鲜数据仍按九卡数据源矩阵日常采集；本目录价值在**历史深度**（趋势/分位/事件库）

## 各目录口径（摘自文件自带 `_说明`/`_口径` 字段）

| 目录/文件 | 内容 | 口径要点 | 对我们的用途 |
|---|---|---|---|
| `basis/shahe_basis_series.json` | 沙河基差日度序列，1180 点 | 沙河玻璃价格指数（出厂含税 basket）− FG0 连续收盘。**与生意社默认源基差不同口径，勿混用** | skill-basis 因子的历史分位/趋势上下文（我们的绝对基差组件用隆众口径，本序列做第二视角交叉） |
| `basis/basis_history_long.json` | 生意社现货−期货基差长历史 | dom_basis = 主力结算价 − 现货（负=期货贴水） | 基差历史分位基准 |
| `collector/price_series.json` | 沙河价格指数日度 1789 点 | 出厂含税口径，元/吨 | 现货趋势组件的长期基准 |
| `collector/supply_demand_series.json` | 周度供需 254 周 | 供应/上游表需=全国浮法万吨/日（周 key）；沙河厂家库存=万重箱。**上游表需由 Δ库存倒推，不构成独立交叉验证** | 库存/供给因子的历史序列（注意：其 README 已声明表需非独立腿） |
| `collector/inventory_series.json` | 库存三序列（厂家/社库/全国） | 万重箱，周度；厂家库存另见 indices.json | 库存因子历史分位 + 三层库存背离检查 |
| `collector/glass_lines.json` | 产线动态事件库 | {日期: [事件]}，同日多事件；含厂名吨位 | skill-supply 事件的四要素核实参考（冷修/点火历史库） |
| `collector/profit_history.json` + `backfill/profit_history_backfill.json` | 沙河样本利润历史 | 综合指数行（完全利润，沙河样本折合盘面口径）；**现金利润/成本不可得（正文 VIP）** | skill-cost 修正器历史（"铁底"概念：期货跌穿现金成本=冷修逻辑区——注意此为对方体系概念，不进我方评分） |
| `collector/soda_ppi.json` | 纯碱基准价+周度情报 | 生意社 100ppi | 纯碱 F0 审计的补充历史（soda-researcher 立项时用） |
| `seats/variety_seat_series.json` + `seat_history_long.json` | FG 品种级 top5/10/15/20 长历史 | 郑商所每日持仓排名汇总行（akshare get_rank_sum_daily）；**经纪席位口径，非净敞口** | skill-positioning 因子的历史分布基准 |
| `seats/seat_history_pre2015.json` | 品种级席位 2012-12-03~2015-10-07 | 郑商所旧格式 txt 独立解析 | 深历史研究 |
| `seats/seat_member_history.json`（31MB，git 排除） | 逐会员 top20 明细 2015-10-08 起 | 每日期×会员行；**git 不入库，哈希锚点在 SHA256SUMS.json** | 会员 alpha 深研究（F4 级课题） |
| `seats/seat_member_history_pre2015.json`（7.8MB，git 排除） | 逐会员明细 2012-2015 | 同上 | 同上 |
| `seats/seat_member_aliases.json` | 会员更名别名映射 | **未核对交易所公告，置信度分级**——跨更名拼接需谨慎 | 深研究辅助，标注不可信度 |
| `calendar/trading_calendar.json` | 交易日历 8797 键 | akshare trade_date_hist | 结算日/交易日判定兜底 |
| `backfill/regime_latest.json` | 四因子 regime 检验快照 | 首跑 2026-11-03 结论：库存水平无区分度、基差唯一有效但 2026 失效 | **framework v1.0 的外部先验证据**（见 references/） |

## references/（过程知识资产）

- `lessons_L.md`：FG-L-001~015 LLM 视图失误教训库（append-only，一条一日期一 miss）——格式值得我方借鉴
- `INCIDENT_20261126_DATA_POISONING.md`：数据投毒事故复盘（新浪半冻结快照→主力识别错乱；verify 拦截；台账手术）——**可对照我方 O10 郑商所官方源实践**
- `REPRODUCIBILITY_REPORT.md` + 各 VERDICT 文档：四因子证伪、会员 alpha、几何确认、沙河领先性等回测裁决——**framework v1.0 权重的外部警示先验**
- 其余为双轨 ML 方案、scout channel 等设计文档

## 使用纪律

1. **引用必须带口径**：每个数据文件自带 `_说明`/`_口径` 字段，日报引用本目录数值时须注明"imported-data（口径：…，as_of：…）"
2. **不作为唯一来源**：历史快照不新鲜，评分数据仍以当日九卡采集为准；本目录用于分位/趋势/交叉
3. **上游表需陷阱**：supply_demand 序列的表需由库存倒推（同源），不构成独立验证——对方 README 已声明，我方沿用该警示
4. **席位=经纪口径**：多空席位差非净敞口，与 99qh 前 20 会员口径同理
5. 大文件（>5MB，git 排除）：`seats/seat_member_history.json`、`seats/seat_member_history_pre2015.json`——完整性靠 SHA256SUMS.json 锚点 + 原仓库 `D:\ma\fg_researcher` 保有
