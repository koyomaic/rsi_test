# SCOUT_CHANNEL 验收报告（几何侦察单通道接线 · 2026-11-24）

> 规格：`references/SCOUT_CHANNEL_SPEC.md`（预注册冻结）。执行：fg-researcher。验收裁判：L（主会话）。
> 环境：`D:\ma\.venv\Scripts\python.exe`，FGDATA_FREEZE=1 离线缓存；全部测试走 sandbox，不写生产台账/报告，不推送，不下单。
> 测试脚本：`C:\Users\kmagic\AppData\Local\Temp\opencode\scout_acceptance.py`（输出 `scout_acceptance_out.txt`）。
> 审计脚本：`scout_diff_audit3.py`（输出 `scout_diff_audit_out.txt`）；合并 hunk 逐行核对 `scout_dump391/417/170.py`。

## 0. 结论

**验收测试 30/30 PASS；diff 审计 PASS。** 规格 §6 七项全过。偏离与假设见 §8（全部显式披露，无静默降级）。
**第二轮（裁判纠正修复 #3/#6）：重验 41/41 PASS，见 §11。** 原 §8.3/§8.6 已被 §11 取代。

## 1. 改动清单（上游产出端，下游零改动）

| 文件 | 改动 | 性质 |
|---|---|---|
| `scripts/main.py` | `_scout_squeeze_event(d)`（+51 行，旧侧 L764 后纯插入）；策略 1.5 几何侦察卡块（+70 行，旧侧 L965/966 之间纯插入，含数据缺降级卡） | 纯插入，del=0 |
| `scripts/llm_view_gen.py` | ⑥b 侦察单姿态接线（-244 hunk：原 `posture="条件单" if strat else "监控态"` 一行移入 else 分支原样保留）；关键位.下方侦察挂单价（+1 行）；入场路径/盈亏预期/扛单控制 ①b 侦察增项（条件块，scout_strat 为 None 时零影响） | 增量，非侦察路径行为不变 |
| `scripts/intraday_watch.py` | `_scout_confirm`（U桶多窗确认判定，兼容截断行）；`_events` 侦察姿态确认闸（触及 AND 确认✅，fail-closed）；`_scout_touch_step` + `scout_touch_log.json` sidecar（触及时刻确认状态记录）；docstring/loop 接线 | 外壳治理，固化件零改动 |
| `SKILL.md` | 策略表 +策略1.5 行；SCOUT_CHANNEL SOP 条目（+7 行） | SOP |
| 下游 ledger/dual_track/settle_check/intraday_check/stance | **零改动** | 复用 |

## 2. §6.1 dry-run 产侦察卡（回放 2026-08-17，最后一个挤压事件日）

夹具：真实 FG0 日线（`_common/.cache`）+ 真实席位缓存（seatsum1_FG_20260811~17，tier_block 同口径）；glasssh={}、期权/产业存档显式缺。`lvg.gen`（run_daily --skip-edit 同路径）产出：

- 姿态=**侦察单**，编号 1.5，状态=等待入场
- 入场 **906.2**（中轨 889.2+0.75×ATR 22.7）/ 止损 **872.1**（−1.5×ATR）/ 手数 **2.4**（N3=10000/6÷(1.5×22.7×20)）
- 全清线 889.2（收盘<中轨）；失效线 900.3（U桶多窗区下沿，破=撤单早于成交）
- 下单清单裸数字：「今晚夜盘 21:00 起挂，10 个交易日有效」；备选 B1.0 印卡注明非主口径
- 口诀行：`方向 多；侦察 2.4手@906.2 损872.1；收盘889.2全清`
- 报告渲染含几何侦察卡 + order-ticket（T5b.1-3 PASS）

**非干扰（T5）**：今日真实 bundle/timing（数据日 2026-11-23）无挤压事件 → 无活跃侦察卡；策略1=观察中（席位闸独立运行）。事件判定与产卡一致。

## 3. §6.2 schema 兼容（sandbox 台账）

- `dual_track`：原始预填版 schema errs=[]；铁律1=FAIL（弱偏多→策略多，既有 quirk，见 §8.6）→ 设计内 L 增量编辑（弱偏多→偏多，评分 1→2，理由+分歧声明带机械证据 bwp=0.00<0.3/收>上轨）后 **schema+A1+B1 PASS，铁律1/1b PASS**（T2.7-9）
- `ledger.record_l` → **scout=True**，l_strategy 完整（entry 906.2/stop 872.1/t1/lots 2.4/settle_rule）（T2.10-11）
- `ledger.settle()` → **R=+0.9465**，入场 2026-08-19，止损/跟踪出场 2026-09-14（T2.12）
- `ledger.review()` → **L_scout 独立桶 settled=1, avg_R=0.9465**，不计达标线（T2.13）
- **固化 settle_check 零改动**（sandbox ROOT）跑通侦察视图：`挂单[night]: 906.2 ×2.4手（2026-08-18~2026-08-31，10/10日）✅ 已触及`（T3.1-2）

## 4. §6.3 触发口径逐字核对（T1.0-2）

`main._scout_squeeze_event` 自算 FG0 日线：mid=20日均、sd=std(ddof=1)、up/dn=mid±2sd、bw=(up-dn)/mid×100、bwp[i]=mean(bw[i-61:i-1].dropna()<bw[i-1])、ATR=TR14简单均值；事件=bwp<0.3 & 收>上轨 & 前收≤前上轨。

- 事件数 **n=30**（2020-05-06~2026-08-17）= 裁决书基线
- **186 日逐日核对**（30 事件全查 + 156 非事件抽样）：判定零不一致；事件日 bwp/mid/atr/up/close 与回测公式差 <1e-9
- 口径披露：实盘 i≥65 即可触发（回测 EV 上界 N-21 是结算可行性约束，非事件定义）；timing 模块布林 ddof=0 与回测 ddof=1 有差 → 触发自算 ddof=1，mid/ATR 两口径数值相同

## 5. §6.4 策略1闸未动 + v7.3 未回退（diff 审计）

基线 diff（编辑前快照）经控制台码页转码不可逆损坏 → 审计改用 **hunk 头结构 + 偏移算术 + 逐字区域核对**（基线 hunk 头为纯 ASCII，完整可信）：

- **策略1席位共振闸**：HEAD L823-965（143 行）**逐字存在**于当前 main.py L911-1053（纯插入后移，零删改）；闸区无任何 diff hunk 落入；关键标识（空头单边撤退/net_covering/_daily_gate）在位
- **charts.py**（v7.3）：当前 hunk 头 (155,9→11)/(294,7→7) 与基线**完全一致**，我未碰
- **main.py v7.3**：hunk 659/676/2337 旧侧范围+新侧尺寸与基线一致，内容无 scout 渗入（synth_price_bands 方向感知重构原样）
- **llm_view_gen.py v7.3**：hunk 93 尺寸一致；391（关键位方向感知）逐行核对=基线+我的 1 行侦察挂单价；418/428（入场路径 {_floor_txt}/扛单控制方向感知）与我的 ①b 块合并，逐行核对 v7.3 全保留
- **intraday_watch.py v7.3**：hunk 49/96/144/434 尺寸一致无渗入；170（_open_dirs/_is_warn 全清线方向闸/_events dirs）与我的确认闸合并，逐行核对方向闸全保留（`_is_warn(s, dirs)` 在 elif 分支）
- 各文件偏移算术自洽（无隐藏改动）；我的 hunk 全为纯插入或 scout 标记增项；-244 唯一删除行在 else 分支原样保留

## 6. §6.5 固化件零改动

`intraday_check.py / stance.py / settle_check.py`：**git diff 为零**；mtime 均 **2026-11-17 15:59:57**（与基线一致）。

## 7. §6.6 无真实单

不接交易接口、不下真实单。下单清单为建议格式（限价裸数字+有效期），扣扳机归用户；实际成交以 position.py 登记为准（裁判≠选手）。git 不 commit 不 push（HEAD=ce3b759 未动）。

## 8. 披露（偏离·假设·夹具伪影）

1. **确认状态记录位置偏离 §4 字面**：规格写「记入 settlement」，实现为外壳 sidecar `data/scout_touch_log.json`（触及时刻记 ✅/✗，按 日期+窗口+入场价 与 settlement 可 join）。理由：ledger/settle_check 零改动硬约束优先；机械结算 F0 不受确认 filter（确认是用户执行的风险闸，不是机械样本 filter）。
2. **确认闸 fail-closed**：多窗判定行缺失/降级/⚠态势告警 → 不算确认，触及静默（T4.1-8 全过：确认✅进入场信号；✗/告警/缺行静默；条件单姿态行为不变；持仓预警不受闸影响；截断行兼容；sidecar 去重）。
3. **U桶区几何张力**：多窗区=[lo1,lo1+3]（区间下沿），侦察入场价 mid+0.75×ATR 可能不在区内 → 触及时刻确认常✗。按规格复用 U桶不改建区；前瞻数据将揭示确认闸对侦察单的实际通过率（这正是 sidecar 要测的）。
4. **回放夹具缺项**：glasssh={}（产业存档缺）；分钟线 live/降级；席位集中度%=None（08-17 无全合约同日 OI 存档，该字段仅展示、不在 A1 必填/任何闸）；席位明细缺（策略2解锁榜无存档）。回放 record_l late=True（历史回放必然迟录）→ 不计独立样本，仅验 schema/结算链路。
5. **席位真实数据影响**：08-11~17 top20 多 +79,064/空 +180,626（双边增仓）→ 席位腿中性票 + 价格位置多票 = M 弱偏多单票（与无席位夹具同标签，L 编辑分支不变）。
6. **dual_track 铁律1既有 quirk（不改闸）**：L366 `expected="多" if l_dir=="偏多" else "空"` → 弱偏多/分歧+多头策略=FAIL。策略1因席位闸保证 M 偏多从未踩到；侦察通道会踩。解法=设计内 L 增量编辑（升级标签+评分+理由+分歧声明带机械证据），dual_track 零改动。建议主会话后续裁定是否修 quirk（固化件相关，须用户钦定）。
7. **基线 diff 文件码页损坏**：PowerShell 重定向 UTF-16 + GBK 控制台码页 → 中文不可逆乱码、部分行合并。审计改用 hunk 头（纯 ASCII）+ 偏移算术 + 逐字区域核对 + 合并 hunk 逐行人工核对，证据链完整。原始文件留档 `scout_baseline_diff.txt`（UTF-16）/`scout_current_diff_utf8.txt`。
8. **无头执行假设**：回放日选 2026-08-17（最后一个事件日，真实数据最全）；risk=10000（M 默认）；N=15min 横住为裁决初值待前瞻校准。

## 9. 测试矩阵（30 项）

- T1.0-2 触发口径（3）✅
- T2.1-13 回放视图+schema+结算（13）✅
- T3.1-2 固化 settle_check（2）✅
- T4.1-8 确认闸（8）✅
- T5.1 非干扰（1）✅
- T5b.1-3 渲染（3）✅

## 10. 升格闸（不放宽，印卡已载）

N3：20 单后期望>0 可申升格；回测 full：t≥2+两样本一致；**两者皆过才升 full 自动**。当前 t<2 → candidate 小量侦察，按 t∝√n 需 n≈50+（约一年前瞻），不催熟。否决条件：2022-26 反号 / ATR-scaled 止损实盘被噪声打穿 / 确认无法机械化 → 立即关通道。

---

## 11. 裁判纠正修复（2026-11-24 第二轮 · 主会话裁判验收后）

> 裁判验收原接线 30/30 PASS 后指出两处必须修复：#3 确认区几何错配（致命·通道死）、#6 dual_track 铁律1 映射 bug。
> 规格已更新 §2.3「确认区锚定」纠正条款（权威）。本节为修复+重验证据。**重验 41/41 PASS；diff 审计 PASS；v7.3 删除行位置审计 PASS。**
> 证据文件（UTF-8）：`scout_acceptance_out.txt` / `scout_iron_grid_out.txt` / `scout_diff_audit_out.txt` / `scout_v73_keep_out.txt`（Temp/opencode）。

### 11.1 修复 #3a：llm_view_gen 确认区锚定（照裁判原文）

- L278：`scout_strat["失效线"] = _s_px`（侦察入场价，**不再取 lo1/u_bucket 旧失效线**）。
- L410+：侦察卡活跃时覆写 `u_bucket["多窗"]`：区=[entry, entry+3]、失效线=entry、止损=侦察止损（entry−1.5×ATR）、确认条件复用横住+承接+缩量三条、失效文案「跌破 entry（区下沿=限价）立即撤单——逻辑破了不等成交，勿接刀」；侦察单失效键保留；无止盈键（C2 几何 3×ATR 跟踪）；entry 缺 → 显式降级分支。侦察卡不活跃时多窗区保持 lo1 锚定（正常路径零改动）。关键位.下方侦察挂单价等既有增项保留。
- **回放 2026-08-17 重验（T2.5/b/c）**：失效线=**906.2**=入场价；U桶多窗区=**[906.2, 909.2]**；止损=**872.1**=侦察止损；确认条件 3 条。原 §2「失效线 900.3」作废。

### 11.2 裁判前提缺口（必须披露）→ 修复 #3b：外壳锚定区重评估

**缺口**：固化 intraday_check 的多窗判定区读 `view["区间"]["1日"][0]`（r_lo，L66-67/L264-265），**不读** `u_bucket["多窗"]["区"]`；仅空窗区（L268）与挂单健康失效线（L303-307）读 U桶。故裁判方案「intraday_check 读 u_bucket 自动在正确价位评估」对多窗判定**不成立**——仅锚定 u_bucket 不能移动多窗判定价位，生产仍死。

**合规完整修复（两层）**：
- #3a 锚定 u_bucket → 修挂单健康失效线监控（失效线=entry，破=撤单早于成交，裁判原文）；
- #3b `intraday_watch._scout_anchor_step(out, window, date)`（治理外壳，spec §2.3 允许复用 stance）：侦察姿态时读 U桶锚定区+timing ATR，akshare FG0 分钟线（与固化件 L75-95 同源同口径时段过滤），复刻固化件 direction_bias（席位±20000/T+1，L226-256），调固化 `stance.window_check` 在锚定区重评估，态映射与固化件 L283-294 逐字同构，替换原多窗行（原行进 detail 审计）。once() 在 `_detail_log` 前调用。
- **拒绝的替代方案**：改 `view["区间"]["1日"][0]=entry` 会扭曲计分区间的 Winkler/覆盖评分，违反机械预填数字不改纪律。
- **fail-closed**：非侦察姿态原样返回（零抓取，T6.5 证明）；锚定区缺失/区下沿≠入场价（旧视图）/分钟线不可得/引擎异常 → 删多窗行（`_scout_confirm` 找不到行=未确认，宁可不推）。

**QUALITY_BUFFER 冻结安全闸披露（U-006）**：stance `QUALITY_BUFFER=2.0`——px=entry（区下沿）buffer=0 → edge 踩线否决；✅ 仅 px∈[entry+2, entry+3] 可能。确认语义=「区内有缓冲企稳」，非死通道；触及时刻 px=entry 本身不确认（价格须回升入区企稳）。此闸为固化件冻结逻辑，零改动保留。

**重验（T6.1-9，monkeypatch 分钟线，sandbox ROOT）**：
- T6.1 px=908.5（buffer 2.3+缩量 0.1×+不增仓+横住）→ 锚定区 [906.2,909.2] **✅开启**，原 r_lo 区「未到区」行被替换，`_events` **发入场信号**（通道活，不再恒✗）；
- T6.2 px=906.2 → ⚠踩线窗口 → 静默；T6.3 px=905 → 未到区 → 静默；
- T6.4 分钟线缺失 → fail-closed 删行 → 静默；T6.6 旧视图未锚定 → fail-closed → 静默；
- T6.7 当日席位偏空+无承接 → ⛔逆势否决 → 静默（方向核心闸保留）；T6.8 增仓横盘态势告警 → ✅带⚠不算确认 → 静默；
- T6.5 条件单姿态 → 原样返回零抓取；T6.9 锚定行经 `_filter_brief` 截断后仍可判确认。
- T4.1-8 确认闸回归（价位改锚定几何 906.2~909.2）全过；T2.12 结算 R=+0.9465 不变（入场 08-19/跟踪出场 09-14）。

### 11.3 修复 #6：dual_track 铁律1 映射（非固化，裁判授权）

- L362 WARN 条件扩为 `l_dir in ("无","震荡","分歧","无方向")`；L366 `expected = "多" if l_dir in ("偏多","弱偏多") else "空"`（此时 l_dir 必为 偏空/弱偏空）。其余铁律（1b/3 等）零改动。
- **全网格回归（144 组合=8标签×3方向×3姿态×2逆势 + 今日真实视图，修复前基线 `iron_grid_before.json`）**：24 行差异**全部**落在 弱偏多/分歧/无方向 标签（弱偏多+多 FAIL→PASS；弱偏多+空 PASS→FAIL=正确收紧；分歧/无方向 FAIL/PASS→WARN）；**非预期差异=零；真实视图差异=零（策略1/卡2 回归 PASS）**。弱偏空+空 修复前后均 PASS（else 分支本就映射空）。
- **T2.8**：回放原始机械预填（弱偏多+多）铁律1 直接 **PASS**——验收不再需要 L 增量编辑分支（原 §8.6 quirk 解法作废）。

### 11.4 零改动复核（硬约束）

| 项 | 证据 |
|---|---|
| 固化件 intraday_check/stance/settle_check | git diff 无条目 + mtime=2026-11-17 15:59:57（基线一致） |
| 策略1席位闸 | HEAD L823-965（143 行）逐字存在于当前文件 L911-1053（纯插入后移，零删改）；关键标识 空头单边撤退/net_covering/_daily_gate 在 |
| v7.3 价格全景图 | charts.py hunk 头==基线；全文件删除行位置审计：72 删除行=v7.3 自身 68 + scout 包装位移 1（posture 行逐字保留于 else 分支 L291）+ #6 授权 3，**疑似回退=零**；v7.3 关键标识逐字 grep 全在 |
| dual_track 改动范围 | 仅 1 hunk，删除行==修复前旧代码 3 行，新增=2 行修复代码+2 行注释，无其他代码改动 |
| 生产台账 | ledger.json mtime=2026-11-24 10:06（生产跑批，测试 11:45 未触碰）；git status 无 data 改动；测试全走 sandbox |
| git | 不 commit 不 push（HEAD=ce3b759 未动） |

### 11.5 新偏离披露（本轮）

1. **裁判前提缺口**（§11.2）：多窗判定区读 r_lo 非 u_bucket → 外壳 `_scout_anchor_step` 重评估补全。治理路径合规（spec §2.3 允许复用 stance，固化零改动），但**超出裁判原文的字面范围**，显式上报。
2. **QUALITY_BUFFER edge 闸**：px=entry 不确认（✅ 需 px∈[entry+2,entry+3]）——冻结安全特性保留，确认语义=区内有缓冲企稳。
3. **额外分钟线抓取**：侦察卡活跃时每轮外壳额外一次 akshare FG0 分钟线抓取（与固化件同源同口径；非侦察姿态零抓取）。
4. **dual_track 现有意改动**：非固化件（固化仅 intraday_check/stance/settle_check），裁判授权修 #6；原 §1「下游零改动」表中 dual_track 行作废，以本节为准。
5. **原 §8.3（U桶区几何张力）/§8.6（铁律1 quirk）已被本节取代**：几何错配已修（锚定+外壳重评估），quirk 已修（映射纠正）。
6. **基线码页损坏免疫审计**：v7.3 中文内容无法从损坏基线逐字恢复 → 本轮改用删除行位置审计（ASCII-safe）+关键标识逐字 grep+hunk 头/偏移算术，证据链完整。

### 11.6 测试矩阵（41 项，本轮重验）

- T1.0-2 触发口径（3）✅　T2.1-13 回放视图+schema+结算（16，含 T2.5/b/c 锚定几何）✅
- T3.1-2 固化 settle_check（2）✅　T4.1-8 确认闸（8）✅　T5.1 非干扰（1）✅　T5b.1-3 渲染（3）✅
- **T6.1-9 锚定区重评估（9，新增）✅**　铁律1 全网格回归（144 组合+真实视图，独立脚本）✅

### 11.7 改动清单增补（本轮）

| 文件 | 改动 | 性质 |
|---|---|---|
| `scripts/llm_view_gen.py` | L278 失效线=entry；L410+ 锚定覆写块（替换原 scout 失效线接线） | scout 分支内，非侦察路径零改动 |
| `scripts/intraday_watch.py` | `_scout_anchor_step`（+120 行）；once() 集成 1 行；docstring ⑧ 更新 | 外壳治理，固化零改动 |
| `scripts/dual_track.py` | 铁律1 WARN 四标签+弱偏多映射（2 行代码+2 行注释） | 非固化，裁判授权 #6 |
| `SKILL.md` | 确认闸条目补锚定/缺口/QUALITY_BUFFER；+#6 映射纠正条目 | SOP |