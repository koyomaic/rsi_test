#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""factor_scores.py — 因子评分面板（只读诊断：汇总日报里的基本面因子评分表）

把各日报「基本面因子评分表」的四因子分数与合成结果抽成结构化序列，回答框架评审要问的三类问题：
  · 每个因子有多少天真的提供了方向信息（非 0、非 null）；
  · 去掉某个因子后方向会不会变，以及是因为覆盖率不足还是因为方向分越过阈值；
  · 日报自报的 S / C / 方向与按 framework.md §5.1–5.2 重算的结果是否一致。

另附两组对照（都是诊断级读数：不参与三道关，北极星仍是版本之间比较的唯一主指标）：
  · 基本面先验的 1 日方向准确率（行情取自 glass/research/g5g6/metrics.json，没有就不算），
    同时给出同几天「永远看多」基线，防止把单边行情误记成先验的功劳；
  · 基本面先验与台账实际交易的关系（同向 / 反向 / 观望时的入场、胜率、净点数）。

原始数值（样本库存、日熔量、销产比）只在评分表单元格里写法能被严格规则识别时才抽取；
抽不到记 null 并写明原因，不猜测、不补齐。
抽到的日熔量是「当日日报供给证据里那条序列的末值」：各日报引用的数据版本可能不同
（上游会修订同一日期的值），所以逐日的 daily_melt 不能当作一条时间序列来读增减，
也不与任何阈值比较；要读趋势，以当期日报自己给出的序列为准。

只读：不写任何文件（除非用 --out / --panel 指定输出）。

用法：
  python3 genesis/scripts/factor_scores.py                                  # 人读摘要
  python3 genesis/scripts/factor_scores.py --json                           # 完整结构
  python3 genesis/scripts/factor_scores.py --out glass/research/factor-scores.json
  python3 genesis/scripts/factor_scores.py --panel glass/research/factor-panel.jsonl
"""
import argparse
import datetime as dt
import json
import os
import re
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gate_lib as G  # noqa: E402

L = G.L
WEIGHTS = {"库存": 0.30, "供给": 0.25, "需求": 0.25, "基差": 0.20}  # framework.md §5.1
MIN_COVERAGE, DIRECTION_THRESHOLD = 0.60, 0.30                        # framework.md §5.2
SCORE_ORDER = ("+2", "+1", "0", "-1", "-2", "null")
FACTOR_NAMES = ("库存", "供给", "需求", "基差")
DIRECTIONS = ("偏多", "偏空", "中性")
EVIDENCE_COLS = ("关键数据", "核心观察")  # 新表叫「关键数据（as_of / 口径 / 来源）」，旧表叫「核心观察」

NUM = r"[-+]?\d+(?:\.\d+)?"
RE_NUM = re.compile(NUM)
RE_EQ_CHAIN = re.compile(r"[-+×xX*/().\d\s]*=\s*")  # 「a / b = 」这类算式尾巴
RE_S = re.compile(r"(?<![A-Za-z0-9])S\s*=\s*")
RE_C = re.compile(r"(?<![A-Za-z0-9])C\s*=\s*")
RE_S_YAML = re.compile(r"\bscore_S\s*[:：]\s*")      # 新版式合成块
RE_C_YAML = re.compile(r"\bcoverage_C\s*[:：]\s*")
RE_DIR_YAML = re.compile(r"fundamental_direction:\s*\**\s*(" + "|".join(DIRECTIONS) + ")")
RE_DIR_ARROW = re.compile(r"→\s*\**\s*(" + "|".join(DIRECTIONS) + ")")
RE_CONF_YAML = re.compile(r"confidence:\s*\**\s*(高|中|低)")
RE_CONF_NEW = re.compile(r"基础置信度：[^→\n]*→\s*\**\s*(高|中|低)")
RE_CONF_FINAL = re.compile(r"最终\s*\**\s*(高|中|低)\**")
RE_POS = re.compile(r"positioning_overlay\s*[=:]\s*\**\s*(确认|背离|中性|不可用|不动)")
RE_COST = re.compile(r"cost_overlay\s*[=:]\s*\**\s*(收缩确认|亏损未收缩|供给恢复|不可用)")
SEP_ROW = re.compile(r"^\|[\s:\-|]+\|?\s*$")
RE_HEADING_L3 = re.compile(r"#{1,3} ")

# 原始数值：只认带固定前缀的严格写法；认不出一律记空（宁可留空，不可抽错）
RE_INV_T = re.compile(r"(?:浮法样本库存|样本库存|全国样本)\s*(\d+(?:\.\d+)?)\s*万吨")
RE_INV_CHAIN = re.compile(r"(?:全国样本|样本库存|浮法样本库存)\s*[:：]?\s*"
                          r"((?:\d+(?:\.\d+)?\s*\(\s*\d{1,2}-\d{2}\s*\)\s*→\s*)+)"
                          r"(\d+(?:\.\d+)?)\s*\(\s*(\d{1,2}-\d{2})")
RE_AS_OF = re.compile(r"as_of\s*[=＝]?\s*(\d{1,2}-\d{2})")
# 日熔量链：「日熔量14.03(11-12)→13.99(11-19)→13.94(11-27)」；箭头前可带省略号；单位由「日熔量」词头隐含（万吨/日）
HOP = r"\s*→\s*(?:…+\s*→\s*)?"  # 「→」或省略写法「→…→」
DATED = r"\d+\.\d+(?:\s*\(\s*\d{1,2}-\d{2}[^)]*\))?"
RE_MELT_CHAIN = re.compile(r"(?:样本产能|日熔量)(?:\s*序列)?\s*[=＝:：]?\s*(" + DATED + ")((?:" + HOP + DATED + ")+)")
RE_MELT_DATES = re.compile(r"\s*万吨/日\s*[（(]\s*((?:\d{1,2}-\d{2}\s*→\s*)+\d{1,2}-\d{2})")  # 日期另成一条链时须与数字等长
RE_MELT_ONE = re.compile(r"(?:样本产能|日熔量)\s*[=＝:：]?\s*(\d+\.\d+)\s*万吨/日")
RE_RATIO_CHAIN = re.compile(r"销产比\s*[=＝:：]?\s*…*\s*((?:\d{2,3}(?:\s*\(\s*\d{1,2}-\d{2}[^)]*\))?\s*→\s*)+)"
                            r"(\d{2,3})\s*\(\s*(\d{1,2}-\d{2})[^)]*\)")
RE_RATIO_PCT = re.compile(r"销产比\s*[=＝:：]?\s*(\d{2,3})\s*%")


def normalize(text):
    """统一负号与加粗记号：全角负号→半角，**加粗**去掉，不间断空格→空格"""
    return (text.replace("\u2212", "-").replace("\u2013", "-").replace("\u2014", "-")
            .replace("\uff0d", "-").replace("**", "").replace("\u00a0", " "))


def split_cells(line):
    """Markdown 表格行 → 单元格列表；转义的竖线（\\|）不算分隔符"""
    return [c.replace("\u0001", "|").strip()
            for c in line.strip().replace("\\|", "\u0001").strip().strip("|").split("|")]


def parse_score(text):
    """分数单元格 → 整数 / None（null）/ "unparsed"（写了但看不懂，如实记下）"""
    t = normalize(text).replace("＋", "+").strip()
    if t.lower() in ("", "null", "n/a", "na", "—", "-", "无", "不适用"):
        return None
    return int(t) if re.fullmatch(r"[+-]?[12]|0", t) else "unparsed"


def key_of(name):
    for k in FACTOR_NAMES:
        if normalize(name).startswith(k):
            return k
    return None


def trailing_number(text, pos):
    """从 pos 起反复吞掉「算式 =」，取最后那个数：「S = a / b = 0.45」取 0.45，「S = 0.60 ≥ …」取 0.60"""
    best = None
    while True:
        m = RE_NUM.match(text, pos)
        if m:
            best = m
        nxt = RE_EQ_CHAIN.match(text, pos)
        if not nxt or nxt.end() == pos:
            break
        pos = nxt.end()
    if best is None:
        return None
    val = float(best.group(0))
    return val if -2.0 <= val <= 2.0 else None


def raw_values(evidence):
    """评分表证据单元格里的原始数值；只认严格写法，认不出记 None 并给原因"""
    out = {}
    evidence = {k: normalize(v) if v else v for k, v in evidence.items()}  # 去掉加粗记号，统一负号
    inv = evidence.get("库存")
    if inv is None:
        out["inventory_t"] = {"value": None, "reason": "评分表没有库存证据列"}
    else:
        chain, single = RE_INV_CHAIN.search(inv), RE_INV_T.search(inv)
        if chain:
            out["inventory_t"] = {"value": float(chain.group(2)), "unit": "万吨", "as_of": chain.group(3)}
        elif single:
            a = RE_AS_OF.search(inv, single.end())
            out["inventory_t"] = {"value": float(single.group(1)), "unit": "万吨",
                                  "as_of": a.group(1) if a else None}
        else:
            out["inventory_t"] = {"value": None, "reason": "样本库存没写成「全国样本 N 万吨」或「全国样本 a(MM-DD)→b(MM-DD)」"}
            if "万重箱" in inv:
                out["inventory_t"]["note"] = "证据用的是万重箱口径，与万吨是两种口径，不换算"
    sup = evidence.get("供给") or ""
    m, m1 = RE_MELT_CHAIN.search(sup), RE_MELT_ONE.search(sup)
    if m or m1:
        if m:
            toks = re.findall(DATED, m.group(1) + m.group(2))
            nums = [float(re.match(r"\d+\.\d+", t).group(0)) for t in toks]
            dated = re.search(r"\(\s*(\d{1,2}-\d{2})", toks[-1])
            melt = {"value": nums[-1], "prev": nums[-2] if len(nums) > 1 else None, "unit": "万吨/日",
                    "chain_length": len(nums), "as_of": dated.group(1) if dated else None}
            if dated is None:
                dates = RE_MELT_DATES.match(sup, m.end())
                if dates:
                    chain = re.findall(r"\d{1,2}-\d{2}", dates.group(1))
                    if len(chain) == len(nums):
                        melt["as_of"] = chain[-1]
            if "…" in m.group(2):
                melt["note"] = "链中有省略号，chain_length 只是下限"
        else:
            a = RE_AS_OF.search(sup[m1.end():])
            melt = {"value": float(m1.group(1)), "unit": "万吨/日", "as_of": a.group(1) if a else None}
    else:
        melt = {"value": None, "reason": "供给证据里没有「日熔量 a→b（万吨/日）」形式的序列"}
    out["daily_melt"] = melt
    dem = evidence.get("需求") or ""
    chain = RE_RATIO_CHAIN.search(dem)
    if chain:
        out["sales_ratio"] = {"value": int(chain.group(2)), "unit": "%", "as_of": chain.group(3)}
    else:
        p = RE_RATIO_PCT.search(dem)
        a = RE_AS_OF.search(dem[p.end():]) if p else None
        out["sales_ratio"] = ({"value": int(p.group(1)), "unit": "%", "as_of": a.group(1) if a else None}
                              if p else {"value": None,
                                         "reason": "需求证据里销产比没写成「销产比 a(MM-DD)→b(MM-DD)」或「销产比 N%」"})
    return out


def parse_report(text, fname):
    """一份日报 → {target_date, base_date, scores, evidence, reported, problems}"""
    out = {"file": fname, "target_date": fname[:8] if re.match(r"^\d{8}\.md$", fname) else None,
           "base_date": None, "scores": {k: None for k in FACTOR_NAMES},
           "evidence": {k: None for k in FACTOR_NAMES}, "reported": {}, "problems": []}
    m = re.search(r"基日\s*D\s*=\s*(\d{4}-\d{2}-\d{2})", text)
    out["base_date"] = m.group(1).replace("-", "") if m else None
    lines = text.split("\n")
    header, table_rows, table_at = None, 0, None
    for i, ln in enumerate(lines):
        if not ln.startswith("|"):
            header = None
            continue
        if SEP_ROW.match(ln):
            continue
        c = split_cells(ln)
        if c and c[0] == "因子":
            header, table_at = c, i
            continue
        if not header or not c or "分数" not in header:
            continue
        k = key_of(c[0])
        if not k:
            continue
        idx = header.index("分数")
        if idx >= len(c):
            out["problems"].append("%s：分数列缺失" % k)
            continue
        val = parse_score(c[idx])
        if val == "unparsed":
            out["problems"].append("%s：分数写成「%s」，无法识别" % (k, c[idx]))
            val = None
        out["scores"][k] = val
        for col in EVIDENCE_COLS:
            hits = [j for j, name in enumerate(header) if name.startswith(col)]
            if hits and hits[0] < len(c):
                out["evidence"][k] = c[hits[0]]
                break
        table_rows += 1
    if table_rows == 0:
        out["problems"].append("日报没有基本面因子评分表")
    # 合成结果：从评分表往后找，遇到三级及以上的标题（进入下一节）就停；四级小标题「合成结果」不算
    scope = [normalize(x) for x in lines[table_at:]] if table_at is not None else [normalize(x) for x in lines]
    for ln in scope:
        if RE_HEADING_L3.match(ln):
            break
        for key, rx in (("S", RE_S_YAML), ("C", RE_C_YAML), ("S", RE_S), ("C", RE_C)):  # 新版式 score_S:，旧版式 S =
            if key in out["reported"]:
                continue
            m = rx.search(ln)
            if m:
                val = trailing_number(ln, m.end())
                if val is not None:
                    out["reported"][key] = val
        if "direction" not in out["reported"]:
            md = RE_DIR_ARROW.search(ln) or RE_DIR_YAML.search(ln)
            if md:
                out["reported"]["direction"] = md.group(1)
    whole = "\n".join(scope)
    m1 = RE_CONF_NEW.search(whole) or RE_CONF_YAML.search(whole)
    if m1:
        out["reported"]["confidence"] = m1.group(1)
    m2 = RE_CONF_FINAL.search(whole)
    if m2:
        out["reported"]["final_confidence"] = m2.group(1)
    for key, rx in (("positioning_overlay", RE_POS), ("cost_overlay", RE_COST)):
        mm = rx.search(whole)
        if mm:
            out["reported"][key] = mm.group(1)
    if table_rows and "S" not in out["reported"]:
        out["problems"].append("有评分表但找不到合成结果（S=）")
    out["raw"] = raw_values(out["evidence"])
    return out


def compose(scores, drop=None):
    """按 framework.md §5.1–5.2 合成；drop = 去掉某个因子后重算。返回 (覆盖率, S, 方向)"""
    avail = {k: v for k, v in scores.items() if v is not None and k != drop}
    cov = sum(WEIGHTS[k] for k in avail)
    s = sum(WEIGHTS[k] * v for k, v in avail.items()) / cov if cov > 0 else None
    eps = 1e-9
    if cov < MIN_COVERAGE - eps:
        direction = "中性"
    elif s >= DIRECTION_THRESHOLD - eps:
        direction = "偏多"
    elif s <= -DIRECTION_THRESHOLD + eps:
        direction = "偏空"
    else:
        direction = "中性"
    return round(cov, 4), (round(s, 4) if s is not None else None), direction


def change_kind(scores, k):
    """去掉因子 k 后方向若改变，区分原因：覆盖率跌破门槛，或方向分越过/跌回阈值"""
    before, after = compose(scores), compose(scores, k)
    if before[2] == after[2]:
        return None
    return "覆盖率不足" if after[0] < MIN_COVERAGE - 1e-9 else "方向分越过阈值"


def informative_coverage(scores):
    """只数非 0 分因子的覆盖率（0 分因子仍占覆盖率，但不提供方向信息）"""
    return round(sum(WEIGHTS[k] for k, v in scores.items() if v not in (None, 0)), 4)


def longest_streak(values, want=None):
    """最长连续同值天数；给了 want 就只数等于它的连续段"""
    best = cur = 0
    prev = object()
    for v in values:
        if v == prev and (want is None or v == want):
            cur += 1
        else:
            cur, prev = 1 if (want is None or v == want) else 0, v
        best = max(best, cur)
    return best


def label(v):
    return "null" if v is None else ("%+d" % v if v else "0")


def factor_summary(days):
    """逐因子汇总：分数分布、有信息日占比、最长连续同分、去掉后方向改变的天数（按原因分）"""
    out = {}
    for k in FACTOR_NAMES:
        vals = [d["scores"][k] for d in days]
        dist = {s: sum(1 for v in vals if label(v) == s) for s in SCORE_ORDER}
        informative = sum(1 for v in vals if v not in (None, 0))
        changed = {c: [] for c in ("覆盖率不足", "方向分越过阈值")}
        for d in days:
            kind = change_kind(d["scores"], k) if d["scores"][k] is not None else None
            if kind:
                changed[kind].append(d["target_date"])
        out[k] = {"weight": WEIGHTS[k], "distribution": dist, "days": len(vals),
                  "informative_days": informative,
                  "informative_share": round(informative / len(vals), 3) if vals else None,
                  "zero_share": round(dist["0"] / len(vals), 3) if vals else None,
                  "longest_zero_streak": longest_streak(vals, 0),
                  "longest_same_streak": longest_streak([label(v) for v in vals]),
                  "direction_changes_if_removed": sum(len(v) for v in changed.values()),
                  "changes_by_reason": changed}
    return out


def compute(daily_dir=None, journal=None, metrics_path=None):
    daily_dir = daily_dir or G.DAILY_DIR
    days, skipped = [], []
    for name in sorted(os.listdir(daily_dir)):
        if not name.endswith(".md"):
            continue
        with open(os.path.join(daily_dir, name), encoding="utf-8") as fh:
            rec = parse_report(fh.read(), name)
        if all(v is None for v in rec["scores"].values()) and any("评分表" in p for p in rec["problems"]):
            skipped.append({"file": name, "reason": "日报没有基本面因子评分表"})
            continue
        days.append(rec)
    for d in days:
        d["recomputed"] = dict(zip(("C", "S", "direction"), compose(d["scores"])))
        d["informative_coverage"] = informative_coverage(d["scores"])
        rep = d["reported"]
        d["consistent"] = None
        if "S" in rep and d["recomputed"]["S"] is not None:
            same_s = abs(rep["S"] - d["recomputed"]["S"]) < 0.0051
            same_d = rep.get("direction") in (None, d["recomputed"]["direction"])
            same_c = rep.get("C") is None or abs(rep["C"] - d["recomputed"]["C"]) < 0.0051
            d["consistent"] = bool(same_s and same_d and same_c)
            if not d["consistent"]:
                d["problems"].append("自报合成与重算不一致：自报 S=%s C=%s 方向=%s，重算 S=%s C=%s 方向=%s" % (
                    rep.get("S"), rep.get("C"), rep.get("direction"), d["recomputed"]["S"],
                    d["recomputed"]["C"], d["recomputed"]["direction"]))
    prior = [d["reported"].get("direction") for d in days]
    directional = [d for d in days if d["recomputed"]["direction"] in ("偏多", "偏空")]
    summary = {
        "reports": len(days) + len(skipped), "with_table": len(days), "without_table": len(skipped),
        "first_target": days[0]["target_date"] if days else None,
        "last_target": days[-1]["target_date"] if days else None,
        "factors": factor_summary(days),
        "reported_direction": {x: prior.count(x) for x in DIRECTIONS} | {"未解析": prior.count(None)},
        "recomputed_direction": {x: sum(1 for d in days if d["recomputed"]["direction"] == x) for x in DIRECTIONS},
        "consistency": {"checked": sum(1 for d in days if d["consistent"] is not None),
                        "consistent": sum(1 for d in days if d["consistent"] is True)},
        "coverage_padding": {
            "directional_days": len(directional),
            "below_floor_without_zero_scores": sum(
                1 for d in directional if d["informative_coverage"] < MIN_COVERAGE - 1e-9),
            "days": [d["target_date"] for d in directional
                     if d["informative_coverage"] < MIN_COVERAGE - 1e-9]},
        "overlays": {key: {v: sum(1 for d in days if d["reported"].get(key) == v)
                           for v in sorted({d["reported"].get(key) for d in days if d["reported"].get(key)})}
                     for key in ("positioning_overlay", "cost_overlay")},
        "raw_extracted": {key: sum(1 for d in days if d["raw"][key]["value"] is not None)
                          for key in ("inventory_t", "daily_melt", "sales_ratio")},
    }
    # 对照一：基本面先验的 1 日方向准确率（行情来自 G5/G6 指标文件）
    summary["prior_accuracy_1d"] = prior_accuracy(days, metrics_path)
    # 对照二：基本面先验 × 台账实际交易
    summary["prior_vs_trades"] = prior_vs_trades(days, journal)
    return {"generated_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "script": "genesis/scripts/factor_scores.py",
            "framework_ref": "glass/framework.md §4（因子与判据）、§5.1–5.2（合成与方向）",
            "note": "只读诊断，不参与三道关；北极星仍是版本之间比较的唯一主指标。分数抽不到记 null，不补齐",
            "weights": WEIGHTS, "thresholds": {"min_coverage": MIN_COVERAGE, "direction": DIRECTION_THRESHOLD},
            "summary": summary, "days": days, "skipped": skipped,
            "problems": [dict(file=d["file"], problem=p) for d in days for p in d["problems"]]}


def prior_accuracy(days, metrics_path):
    """G5/G6 指标文件里有基日与目标日收盘价 → 基本面先验（非中性日）的 1 日方向对错。

    同时给出同几天「永远看多」的命中数：先验若从未给过偏空，它的准确率就不可能超过这条基线。"""
    metrics_path = metrics_path or os.path.join(G.REPO, "glass", "research", "g5g6", "metrics.json")
    out = {"source": os.path.relpath(metrics_path, G.REPO), "available": False}
    if not os.path.isfile(metrics_path):
        out["reason"] = "没有 G5/G6 指标文件"
        return out
    with open(metrics_path, encoding="utf-8") as fh:
        rows = {d.get("file"): d for d in json.load(fh).get("days", [])}
    non_neutral = correct = priced = up_days = 0
    for d in days:
        direction, row = d["reported"].get("direction"), rows.get(d["file"])
        if direction not in ("偏多", "偏空"):
            continue
        non_neutral += 1
        if not row or not row.get("target") or row.get("base_close") is None:
            continue
        move = row["target"]["c"] - row["base_close"]
        if not move:
            continue  # 平盘：涨跌都不算对
        priced += 1
        if (move > 0) == (direction == "偏多"):
            correct += 1
        if move > 0:
            up_days += 1
    out.update(available=True, non_neutral=non_neutral, priced=priced, correct=correct,
               accuracy=round(correct / priced, 4) if priced else None,
               always_long_correct=up_days,
               always_long_accuracy=round(up_days / priced, 4) if priced else None)
    if priced < non_neutral:
        out["reason"] = "%d 天没有可比价格（目标日未收盘、行情缺失或平盘），不计入" % (non_neutral - priced)
    return out


def prior_vs_trades(days, journal):
    """按目标日把基本面先验与台账实际交易对上：同向 / 反向 / 观望"""
    journal = journal or G.JOURNAL
    trades = {}
    for r in L.journal_parse(journal):
        c = r["cells"]
        trades[G.norm_day(c[L.C_DATE]).replace("-", "")] = {
            "direction": c[L.C_DIR], "status": c[L.C_STATUS],
            "pnl": L._f(c[L.C_PNL]) if c[L.C_STATUS] == "已入场" else None}
    groups = {"同向": [], "反向": [], "观望": [], "先验中性或无表": []}
    for d in days:
        t = trades.get(d["target_date"])
        if not t:
            continue
        prior, trade = d["reported"].get("direction"), t["direction"]
        if trade == "观望":
            key = "观望"
        elif prior in ("偏多", "偏空") and trade in ("多", "空"):
            key = "同向" if (prior == "偏多") == (trade == "多") else "反向"
        else:
            key = "先验中性或无表"
        d["trade"] = dict(t, target_date=d["target_date"], prior=prior, group=key)  # 逐日归属，供面板行使用
        groups[key].append(d["trade"])
    out = {}
    for key, items in groups.items():
        pnls = [x["pnl"] for x in items if x["pnl"] is not None]
        out[key] = {"signals": len(items), "entered": len(pnls), "wins": sum(1 for p in pnls if p > 0),
                    "net_points": round(sum(pnls), 2),
                    "win_rate": round(sum(1 for p in pnls if p > 0) / len(pnls), 3) if pnls else None}
    return out


def panel_rows(res):
    """每行一个目标日的紧凑序列：分数、合成、修正器、原始数值、当日交易结果"""
    rows = []
    for d in res["days"]:
        row = {"target_date": d["target_date"], "base_date": d["base_date"], "file": d["file"]}
        row.update({k: d["scores"][k] for k in FACTOR_NAMES})
        row.update({"S": d["recomputed"]["S"], "C": d["recomputed"]["C"], "direction": d["recomputed"]["direction"],
                    "informative_C": d["informative_coverage"],
                    "reported_confidence": d["reported"].get("confidence"),
                    "positioning_overlay": d["reported"].get("positioning_overlay"),
                    "cost_overlay": d["reported"].get("cost_overlay")})
        for key in ("inventory_t", "daily_melt", "sales_ratio"):
            raw = d["raw"][key]
            row[key] = raw.get("value")
            row[key + "_as_of"] = raw.get("as_of")
        if d.get("trade"):
            row.update({"trade_direction": d["trade"]["direction"], "trade_status": d["trade"]["status"],
                        "trade_pnl": d["trade"]["pnl"], "prior_vs_trade": d["trade"]["group"]})
        rows.append(row)
    return rows


def pad(text, width):
    """按显示宽度补空格（中文算 2 格）"""
    w = sum(2 if ord(ch) > 0x2E7F else 1 for ch in str(text))
    return str(text) + " " * max(0, width - w)


def summary_text(res):
    s = res["summary"]
    f = s["factors"]
    lines = ["因子评分面板（日报因子评分表汇总；只读诊断，不参与三道关）",
             "样本：%d 份日报，含评分表 %d 份（目标日 %s 至 %s），无表 %d 份" % (
                 s["reports"], s["with_table"], s["first_target"], s["last_target"], s["without_table"])]
    lines.append(pad("因子", 8) + pad("权重", 6) + "".join(pad(x, 5) for x in SCORE_ORDER)
                 + pad("有信息日", 10) + pad("连续0天", 9) + pad("去掉后方向变", 14))
    for k in FACTOR_NAMES:
        d = f[k]["distribution"]
        share = "%.0f%%" % (f[k]["informative_share"] * 100) if f[k]["informative_share"] is not None else "—"
        lines.append(pad(k, 8) + pad("%.0f%%" % (WEIGHTS[k] * 100), 6) + "".join(pad(d[x], 5) for x in SCORE_ORDER)
                     + pad(share, 10) + pad(f[k]["longest_zero_streak"], 9)
                     + pad("%d/%d" % (f[k]["direction_changes_if_removed"], f[k]["days"]), 14))
    lines.append("「去掉后方向变」按原因拆开：" + "；".join(
        "%s——覆盖率不足 %d 天、方向分越过阈值 %d 天" % (
            k, len(f[k]["changes_by_reason"]["覆盖率不足"]), len(f[k]["changes_by_reason"]["方向分越过阈值"]))
        for k in FACTOR_NAMES))
    cp = s["coverage_padding"]
    lines.append("覆盖率凑数：给出方向的 %d 天里，有 %d 天若 0 分因子不计入覆盖率就跌破 0.60（%s）" % (
        cp["directional_days"], cp["below_floor_without_zero_scores"], "、".join(cp["days"]) or "无"))
    c = s["consistency"]
    lines.append("合成一致性：日报自报的 S、C 与方向，对照按 §5.1–5.2 由评分表重算的结果——一致 %d/%d%s" % (
        c["consistent"], c["checked"], "" if c["checked"] else "（无评分表可核）"))
    r, rc = s["reported_direction"], s["recomputed_direction"]
    lines.append("先验方向（日报自报）：" + "、".join("%s %d" % (k, r[k]) for k in DIRECTIONS + ("未解析",))
                 + "｜按评分表重算：" + "、".join("%s %d" % (k, rc[k]) for k in DIRECTIONS))
    a = s["prior_accuracy_1d"]
    if a.get("priced"):
        lines.append("先验 1 日方向准确率（诊断级）：正确 %d / 可比 %d = %.3f；同几天「永远看多」%d / %d = %.3f；非中性先验 %d 天%s" % (
            a["correct"], a["priced"], a["accuracy"], a["always_long_correct"], a["priced"],
            a["always_long_accuracy"], a["non_neutral"], "；" + a["reason"] if a.get("reason") else ""))
    else:
        lines.append("先验 1 日方向准确率（诊断级）：不适用——" + (a.get("reason") or "没有可比价格"))
    for key, name in (("positioning_overlay", "持仓修正器"), ("cost_overlay", "成本修正器")):
        stat = s["overlays"][key]
        total = sum(stat.values())
        lines.append("%s：%s" % (name, "、".join("%s %d" % (k, v) for k, v in stat.items()) or "日报未标注")
                     + ("（可用 %d/%d）" % (total - stat.get("不可用", 0) - stat.get("不动", 0), total) if total else ""))
    lines.append("基本面先验 × 台账实际交易（按目标日；诊断级）：")
    for key, g in s["prior_vs_trades"].items():
        if g["signals"]:
            wr = "%.3f" % g["win_rate"] if g["win_rate"] is not None else "不适用"
            lines.append("  先验与交易%s：信号 %d，入场 %d，胜率 %s，净 %+g 点" % (
                key, g["signals"], g["entered"], wr, g["net_points"]))
    rx = s["raw_extracted"]
    lines.append("原始数值（严格规则抽取，抽不到留空）：样本库存 %d/%d，日熔量 %d/%d，销产比 %d/%d" % (
        rx["inventory_t"], s["with_table"], rx["daily_melt"], s["with_table"], rx["sales_ratio"], s["with_table"]))
    if res["problems"]:
        lines.append("解析问题 %d 条（见 --json 的 problems）" % len(res["problems"]))
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true", help="输出完整结构")
    ap.add_argument("--out", default=None, help="把完整结构写成 JSON 文件")
    ap.add_argument("--panel", default=None, help="把逐日紧凑序列写成 JSONL（因子面板）")
    ap.add_argument("--daily-dir", default=None, help="日报目录（默认 glass/daily）")
    ap.add_argument("--journal", default=None, help="台账路径（默认 glass/journal.md）")
    ap.add_argument("--metrics", default=None, help="G5/G6 指标文件（默认 glass/research/g5g6/metrics.json）")
    args = ap.parse_args()
    try:
        res = compute(args.daily_dir, args.journal, args.metrics)
        text = json.dumps(res, ensure_ascii=False, indent=1)
        if args.out:
            with open(args.out, "w", encoding="utf-8") as fh:
                fh.write(text + "\n")
        if args.panel:
            with open(args.panel, "w", encoding="utf-8") as fh:
                for row in panel_rows(res):
                    fh.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
    except Exception as e:  # noqa: BLE001
        print(json.dumps({"error": "%s: %s" % (type(e).__name__, e)}, ensure_ascii=False), file=sys.stderr)
        return 2
    print(text if args.json else summary_text(res))
    return 0


if __name__ == "__main__":
    sys.exit(main())
