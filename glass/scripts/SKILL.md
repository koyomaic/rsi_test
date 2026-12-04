---
name: glass-scripts
description: 玻璃(FG)确定性数据与结算脚本层——CZCE 日表/99qh 席位取数、L0 结算规则执行、台账紧凑读数、performance 幂等重算。取数与算术全部固化,研究员只做复核、研判与叙事(v6 手工接入,用户授权 2026-12-04)。关键词:玻璃、FG、结算、台账、行情、席位、ATR、performance。
---

# glass-scripts 用法卡（读输出,不读源码；失败才降级 webfetch）

**原则**：本目录脚本承载全部确定性工作（取数/解析/结算算术/指标重算），输出紧凑 JSON/表格——**禁止整读 CZCE 原表、整读 journal.md、反复 webfetch 同一 URL**。脚本失败（exit≠0）→ 按各阶段流程降级 websearch/webfetch,并在汇报中注明降级原因。缓存幂等：同日数据在 `glass/data-cache/`,重复调用零流量零 token。

## 标准调用

```bash
# A1 / B1 行情取数（单合约当日;全码 FG2701 自动转短码 FG701）
python3 -X utf8 glass/scripts/czce_daily.py --date 20261204 --contract FG701
python3 -X utf8 glass/scripts/czce_daily.py --date 20261204 --contract FG       # 全合约,持仓降序=主力在前

# B1 近 N 交易日 + ATR5 + 近5日高低区间 + 持仓增幅%(主力逆向警示)
python3 -X utf8 glass/scripts/czce_daily.py --date 20261204 --contract FG701 --days 10

# B1 席位（99qh 玻璃多/空排行 TOP8 + 增减合计;口径矛盾历史已知,脚本原样输出,取舍由研究员裁定）
python3 -X utf8 glass/scripts/seats_rank.py --top 8

# A2+A3 结算模式：一键结算待结算行(含遗留行) + 重算 performance,判定链写入行备注
python3 -X utf8 glass/scripts/settle_ledger.py --date 20261204
python3 -X utf8 glass/scripts/settle_ledger.py --date 20261204 --dry-run   # 只看判定链不落盘
python3 -X utf8 glass/scripts/settle_ledger.py --perf-only                 # 仅幂等重算 performance

# 台账读数（替代 journal.md 整读;60KB→~2KB）
python3 -X utf8 glass/scripts/journal_tail.py                 # 尾部20行+待结算+实时指标
python3 -X utf8 glass/scripts/journal_tail.py --row 2026-12-03 # 单行完整视图(含备注)
```

## 数据口径

- **czce_daily.py**：CZCE 官方每日行情表（昨结/开/高/低/收/今结/涨跌/量/仓/增减）。`--days` 的 ATR5=近5个TR均值,TR=max(H−L, |H−昨结|, |L−昨结|);`latest_oi_change_pct`=当日增减量/前日持仓(主力逆向警示阈值>5%)。
- **settle_ledger.py**：L0 冻结规则已逐条编码(入场开盘/触发价判定、跳空按开盘、保守原则双覆按止损、盈亏方向、违规构造性=否)。只结算「状态=待结算 且 目标日≤--date」的行;已结算行一律不碰;行情不可得→数据缺失。performance 口径:trading_days=非缺失总行数,signal_days=其中多/空,entry_rate=entered/trading_days,win_rate=wins/entered,数据缺失不入分母。
- **journal_tail.py**：只读;实时指标=全量重算(不是读旧 json)。

## 边界与红线

- 结算复核责任仍在研究员：脚本判定链落在行备注【结算A …执行·glass/scripts】,汇报前逐行核对(尤其跳空/双覆边角),异议→如实汇报并在备注追加复核意见,**不回改脚本结果伪造一致**。
- L0 数据诚信不变：数值来源=CZCE/99qh 官方页面(脚本直取,source 字段带 URL);取不到=数据缺失,严禁估算。
- 本目录为方法资产：**禁止改写 glass/scripts/**(权限已 deny,与 framework/skills 同级保护)。
