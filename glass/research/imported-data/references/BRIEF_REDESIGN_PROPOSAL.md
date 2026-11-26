# FG 日报简讯重设计方案（清爽分层固定模板）

- 日期：2026-11-25
- 提出：fg-researcher（生产仓）
- 用户裁定方向：**「排版密＋全加粗没层次」** → 清爽分层固定模板（2026-11-25 交互会话多选确认）
- **状态：✅ 已落地（2026-11-25 用户「改」授权 fg-researcher 直接执行 scheduler 编辑）。改动1＋改动2 已应用并验证。**
- **落地仓：`D:\ma\scheduler\run_job.py`（按用户授权直接编辑；不 commit 不 push）**
- 影响范围：**仅 FG 简讯**；MA（`compose_ma_report` / 772 行 LLM）不动，不在 fg 职责内。
- 固化件零改动；不 commit 不 push。

---

## 一、问题与根因

用户反馈日报简讯「仍然不好看」（11-24 已重设计＋加 LLM 改写后仍不满意）。确诊两层根因：

1. **组装层全加粗**：`compose_fg_report`（542-623 行）把首行（方向+区间+现价+距离）、`核心策略` 行、`翻转线` 行全部 `**加粗**` → 全篇皆重点＝无重点。首行还塞满小数（848.3/895.7/24.7/22.7），扫不动。
2. **LLM 层压平层次**：`_llm_refine_brief`（421-484 行）把结构化各行用「｜」拼成一坨再交 LLM 重排成 ·  bullets → 即使组装分层，改写后又被压扁。且 LLM 改写不稳定（11-24 夜盘改写生效 76s、日盘日志无改写记录 → 两天质量不一致）。
3. 黑话残留：「滞涨评估空 / 企稳评估多 / 锥外熔断 / 承接增仓」直接堆给用户。

## 二、改动（两处，均 scheduler/run_job.py）

### 改动 1：替换 `compose_fg_report`（542-623 行整段）

设计原则：**选择性加粗**（只 bold 方向标签 + 策略引导句）、**标签化分行**（方向/区间·现价/策略/关键线/熔断各一行）、**白话写死**（观察窗「涨到X涨不动→考虑空 / 跌到X企稳→考虑多」，技术确认条件留报告正文不进简讯）、**数字程序化精确保留**（不手抄、不四舍五入）。

替换为（已对真实 11-24 日/夜 llm_view 验证，见 §三）：

```python
def compose_fg_report(window: str):
    """FG 日报简讯（2026-11-25 重设计：清爽分层固定模板——选择性加粗/白话写死/数字程序化）。
    层次：方向(加粗) → 区间·现价(一行) → 策略(加粗引导+列表) → 关键线/熔断(plain) → 尾注。
    监控态观察窗白话「涨到X涨不动→考虑空 / 跌到X企稳→考虑多」，技术确认条件留报告正文。
    配套：FG 推送停用 _llm_refine_brief（见改动2）——模板已白话，LLM 重排会压平层次。"""
    today = date.today().strftime("%Y%m%d")
    p = FG / "reports" / today / f"llm_view_{window}.json"
    v = json.loads(p.read_text(encoding="utf-8"))
    d = (v.get("方向") or {}).get("短线") or {}
    label = d.get("标签") or "无方向"
    rng = (v.get("区间") or {}).get("1日") or []
    strat = v.get("策略") or {}
    stance = strat.get("姿态") or "监控态"
    sdir = strat.get("方向") or "无"
    u = v.get("U桶目位") or {}
    win = "日盘" if window == "day" else "夜盘"
    title = f"FG玻璃日报 · {date.today().strftime('%m-%d')} {win}"
    px, pts = _fg_latest_price()
    lines = [f"### {title}", ""]

    # 方向（加粗重点①）
    lines.append(f"**{label}**（短线方向）")
    # 区间 + 现价（一行，plain）
    rng_s = f"区间 {rng[0]:g} ~ {rng[1]:g}" if len(rng) == 2 and rng[0] is not None else "区间 待定"
    if px is not None:
        if len(rng) == 2 and rng[0] is not None:
            pos = "区间内" if rng[0] <= px <= rng[1] else ("区间上方" if px > rng[1] else "区间下方")
            dist = f"（{pos}，距下沿 {round(px - rng[0], 1):g} / 距上沿 {round(rng[1] - px, 1):g}）"
        else:
            dist = ""
        lines.append(f"{rng_s} ｜ {_fg_px_label(px, pts)}{dist}")
    else:
        lines.append(rng_s)
    lines.append("")

    if stance != "监控态" and strat.get("入场价") is not None:
        # 进攻态：条件单（加粗重点②=策略引导句）+ 参数列表
        verb = "买" if sdir == "多" else "卖"
        arm = str(strat.get("挂单起始") or "")[5:16]
        lines.append(f"**核心策略：条件单 {sdir} @ {strat['入场价']:g}（{strat.get('手数') or '?'} 手 {verb}开）**")
        seg = [f"入场 {strat['入场价']:g}"]
        if strat.get("止损价") is not None:
            seg.append(f"止损 {strat['止损价']:g}")
        t1 = strat.get("T1")
        if t1:
            seg.append(f"目标 {t1:g}" if isinstance(t1, (int, float)) else f"目标 {t1}")
        lines.append("- " + " · ".join(seg) + (f" · {arm} 起挂" if arm else ""))
        ch = strat.get("追进腿") or {}
        if ch.get("价格") is not None:
            lines.append(f"- 追进腿：{ch.get('时机') or '市价'} {ch['价格']:g} · {ch.get('手数') or '?'} 手 · 止损 {ch.get('止损')}")
        if px is not None:
            lines.append(f"- 现价距入场 {round(abs(px - strat['入场价']), 1):g} 点")
    else:
        # 监控态：观察窗白话列表（加粗重点②=策略引导句）
        lines.append("**今晚无单，盯两个位置：**" if window == "night" else "**今日无单，盯两个位置：**")
        for name, w, lead, act in (("空窗", u.get("空窗") or {}, "涨到", "涨不动 → 考虑空"),
                                   ("多窗", u.get("多窗") or {}, "跌到", "企稳 → 考虑多")):
            z = w.get("区") or []
            if len(z) != 2 or z[0] is None:
                continue
            fail = w.get("失效线")
            verb2 = "站上" if name == "空窗" else "跌破"
            tail = f"（{verb2} {fail:g} 就撤）" if fail is not None else ""
            lines.append(f"- {lead} {z[0]:g}~{z[1]:g} {act}{tail}")
    lines.append("")

    # 关键线（plain，方向感知 20日均线）+ 熔断（plain，白话）
    mid = None
    for ref in (v.get("数值引用") or []):
        if str(ref.get("名称") or "").startswith("布林中轨"):
            try:
                mid = float(ref.get("值"))
            except Exception:
                mid = None
    if mid is not None:
        if "空" in label:
            lines.append(f"关键线：收盘站回 {mid:g} 上方 → 空头逻辑失效")
        elif "多" in label:
            lines.append(f"关键线：收盘跌破 {mid:g} → 多头逻辑失效")
        else:
            lines.append(f"关键线：{mid:g}（20日均线）= 多空分界")
    m2 = re.search(r"<\s*([\d.]+)\s*/\s*>\s*([\d.]+)",
                   str(((v.get("铁律检查") or {}).get("2熔断") or {}).get("note") or ""))
    if m2:
        lines.append(f"熔断：跌破 {float(m2.group(1)):g} 或涨破 {float(m2.group(2)):g}（超出正常波动）")
    lines += ["", f"> 数据日 {str(v.get('pred_date') or '')[5:]} · 生成 {str(v.get('生成时间') or '')[11:]}"]
    return title, "\n".join(lines)
```

数据读取逻辑与原版完全一致（llm_view + `_fg_latest_price` 新浪 FG0），仅改排版与措辞；`_fg_px_label`/`_fg_latest_price` 复用原函数不动。

### 改动 2：FG 推送停用 LLM 重排（762 行）

```python
# 761:             title, body = compose_fg_report(w)
# 762:             body = _llm_refine_brief(body)   ← 注释掉本行（FG 专属）
```

理由：新模板已白话＋分层，`_llm_refine_brief` 会把各行拼坨重排、压平层次，且引入日夜不一致。停用后 FG 简讯＝稳定固定模板。
- **仅注释 762 行（FG）**；772 行（MA）不动。
- 不用全局 kill-switch `BRIEF_LLM_PUSH=0`（会连带停 MA，越界）。
- `_llm_refine_brief` 函数体保留（MA 仍用）；数字护栏随之对 FG 不再生效（无改写＝无改数风险，数字由组装精确产出）。

## 三、验证（真实 11-24 数据，read-only 跑通）

测试脚本：`C:\Users\kmagic\AppData\Local\Temp\opencode\brief_redesign_test.py`（px 硬编码 873 仅为样例，运行时实时取）。

**夜盘 after：**
```
### FG玻璃日报 · 11-24 夜盘

**弱偏空**（短线方向）
区间 848.3 ~ 895.7 ｜ 日收 873（区间内，距下沿 24.7 / 距上沿 22.7）

**今晚无单，盯两个位置：**
- 涨到 883.5~896.8 涨不动 → 考虑空（站上 897.8 就撤）
- 跌到 848.3~851.3 企稳 → 考虑多（跌破 848.3 就撤）

关键线：收盘站回 883.55 上方 → 空头逻辑失效
熔断：跌破 848.3 或涨破 895.7（超出正常波动）

> 数据日 11-24 · 生成 20:31
```

**日盘 after：**
```
### FG玻璃日报 · 11-24 日盘

**弱偏空**（短线方向）
区间 860 ~ 898.4 ｜ 现价 873（14:50）（区间内，距下沿 13 / 距上沿 25.4）

**今日无单，盯两个位置：**
- 涨到 882.1~896.8 涨不动 → 考虑空（站上 897.8 就撤）
- 跌到 860~863 企稳 → 考虑多（跌破 860 就撤）

关键线：收盘站回 882.15 上方 → 空头逻辑失效
熔断：跌破 843 或涨破 891（超出正常波动）

> 数据日 11-23 · 生成 10:05
```

对照 before（夜盘底稿）：首行/策略/翻转线全加粗、观察窗「滞涨评估空/企稳评估多」黑话、翻转线 run-on。after 仅 2 处加粗、白话列表、关键线/熔断分行 plain。

## 四、边界与诚信

- 数字精确保留（848.3/895.7/883.55/897.8…），不四舍五入（护栏虽停，组装本身保数字）。
- 监控态仍标「无单」，观察窗是「考虑」不是可执行单（不冒充入场信号，与白名单一致）。
- 固化件（intraday_check/stance/settle_check）零改动；fg_researcher 仓无需改动（数据源 llm_view 不变）。
- 进攻态/追进腿/翻转线方向感知逻辑保留，仅排版变化。
- **scheduler 改动由主会话执行**；fg-researcher 不直接 edit scheduler、不 commit/push。

## 五、决策点（已裁定）

1. **✅ 已批准（2026-11-25 用户「按照你的建议！」）：FG 停用 LLM 重排（改动2，注释 762 行）。** 反转 11-24「日报摘要让大模型加工」的 FG 部分——模板已白话，LLM 是压平层次＋日夜不一致的根因。`_llm_refine_brief` 函数体保留供 MA 用。
2. MA 简讯是否同病同治——超出 fg 职责，留主会话/ma-researcher 定（本方案不动 MA）。

## 六、主会话落地清单（turnkey）

1. 编辑 `D:\ma\scheduler\run_job.py`：用 §二改动1 的函数整段替换 `compose_fg_report`（542-623 行）。
2. 编辑同文件：注释 762 行 `body = _llm_refine_brief(body)`（FG 专属；772 行 MA 不动）。
3. 时效：日盘 08:30 跑批 / 08:32 推。**08:30 前落地 → 今天 08:32 简讯即新版**；否则下一槽（20:32 夜盘）生效。
4. 验证：落地后跑 `compose_fg_report("night")` 对照 §三 after 样例；数字精确、仅 2 处加粗、观察窗白话。
5. 不 commit 不 push（权限锁）；固化件零改动；fg_researcher 仓无需改动。