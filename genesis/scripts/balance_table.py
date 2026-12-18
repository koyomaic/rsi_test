#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""balance_table.py — 最简平衡表（只读：数据独立性地图 + 恒等式复算）

玻璃的供需平衡只有一个恒等式：供应 − 需求 = 库存变化。一张「平衡表」要有用，需求一端必须是独立观测；
如果需求是从库存变化倒推出来的，平衡表只是把这个恒等式重算一遍。本脚本只用来看清这一点，做三件事：

  1. 独立性地图：每条序列的自述口径、是否为派生量、点数、起止、取值范围、最长连续相同取值、日期键的分布。
  2. 恒等式复算：
     · 样本口径（indices.json 指数卡快照，万吨）：（样本产量 − 表观需求）× 7 对比样本库存的环比；
     · 全国口径（周度序列，文件自述单位）：（供应 − 上游表需）× 7 对比全国库存的周变化。
       周键按 ISO 周对齐；不是 ISO 周的键（如 2022 年第 53 周）无法对齐，跳过并计数。
       同时给出前后各 3 周偏移下的读数，并按年拆开——站点的周键不是 ISO 周，各年与 ISO 周的错位不同。
  3. 量级对照：供应净额与库存周变化各自的标准差和平均绝对值，逐周吻合的周数（按偏移、按年），
     以及同为「万吨/日」自述口径的样本产量（指数卡）与全国供应（周度序列）的比值。

不做的事：不换算单位、不猜测单位、不补齐缺失、不写任何文件。
单位一律按文件自述原样引用；自述单位与数值不相称时只报告不相称，不判定哪一处有误。
所有读数都是诊断级：不参与三道关，不改变任何权重与阈值。

用法：
  python3 -B genesis/scripts/balance_table.py            # 人读摘要
  python3 -B genesis/scripts/balance_table.py --json     # 结构化结果
"""
import argparse
import collections
import datetime as dt
import json
import math
import os
import re
import sys
import unicodedata

sys.dont_write_bytecode = True

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_DIR = os.path.join(ROOT, "glass", "research", "imported-data", "collector")
NOTE = ("诊断级读数，不参与三道关；不换算单位、不猜单位、不补齐缺失；单位按文件自述原样引用，"
        "自述口径与数值不相称时只报告不相称")
DAYS_PER_WEEK = 7
SHIFTS = (-3, -2, -1, 0, 1, 2, 3)
NEAR_DAYS = 7        # 样本口径：产量/表需与库存环比的数据日期相隔不超过 7 天才配对
MATCH_TOL = 0.10     # 样本口径：残差（万吨）不超过 0.10 记为吻合
NATIONAL_TOL = 0.10  # 全国口径：供应净额与库存周变化相差不超过 0.10（文件单位）记为逐周吻合

# 哪些量是派生量：只登记文件自己写明的，不作推断
DERIVED = {"上游表需": "派生量：由库存变化倒推"}
DERIVED_SOURCE = {"上游表需": "MANIFEST.md「上游表需陷阱」：对方 README 已声明表需由库存倒推"}
# 口径为文件 `_说明` 字段的自述，原样引用
UNITS = {"供应": "全国浮法万吨/日", "上游表需": "全国浮法万吨/日", "沙河厂家库存": "万重箱",
         "沙河贸易商库存": "万重箱", "沙河期现商库存": "万重箱", "全国库存": "万重箱"}
FILES = (("supply_demand_series.json", ("供应", "上游表需", "沙河厂家库存")),
         ("inventory_series.json", ("沙河贸易商库存", "沙河期现商库存", "全国库存")))
CARD_PRODUCTION = "浮法玻璃样本产量值(万吨/日)"
CARD_DEMAND = "浮法玻璃表观需求值(万吨/日)"
CARD_INVENTORY = "浮法玻璃样本库存值(万吨)"
CARD_SALES_RATIO = "浮法玻璃主要区域厂家销产比"
# 指数卡在平衡表里对应哪一端；没登记的卡片记 None（只列出，不归类）
CARD_ROLE = {CARD_PRODUCTION: "供应", CARD_DEMAND: "需求", CARD_INVENTORY: "库存", CARD_SALES_RATIO: "需求端观测（销产比）"}
WEEKDAY_NAMES = "一二三四五六日"


NUMBER = re.compile(r"([-+]?\d+(?:\.\d+)?)\s*%?\s*[↑↓]?")


def parse_number(text):
    """「337.69」「-7.29 ↓」「102%」→ 337.69 / -7.29 / 102；整个字符串必须只是一个数字（可带百分号或箭头），
    千分位、夹带文字或含多个数字的一律不取，返回 None（不猜）"""
    if not isinstance(text, (str, int, float)) or isinstance(text, bool):
        return None
    m = NUMBER.fullmatch(str(text).strip())
    return float(m.group(1)) if m else None


def day_of(text):
    """「2026-11-09」→ date；不是这个写法返回 None"""
    try:
        return dt.date.fromisoformat(str(text))
    except ValueError:
        return None


def week_of(key):
    """「2022年第10周」→ (2022, 10)；不是这个写法返回 None"""
    m = re.fullmatch(r"(\d{4})年第(\d+)周", str(key))
    return (int(m.group(1)), int(m.group(2))) if m else None


def monday_of(year, week):
    """ISO 周的周一；该年没有这一周（如 2025 年第 53 周）返回 None"""
    try:
        return dt.date.fromisocalendar(int(year), int(week), 1)
    except ValueError:
        return None


def longest_run(values):
    """最长的一段连续相同取值有几个点，以及这段从第几个点开始：返回 (长度, 起始下标)"""
    best = (0, 0)
    cur, prev = 0, object()
    for i, v in enumerate(values):
        cur = cur + 1 if v == prev else 1
        prev = v
        if cur > best[0]:
            best = (cur, i + 1 - cur)
    return best


def mean(xs):
    return sum(xs) / len(xs)


def stdev(xs):
    """样本标准差（n − 1 为分母）；不足 2 个点返回 None"""
    if len(xs) < 2:
        return None
    m = mean(xs)
    return math.sqrt(sum((x - m) ** 2 for x in xs) / (len(xs) - 1))


def pearson(xs, ys):
    if len(xs) < 2:
        return None
    mx, my = mean(xs), mean(ys)
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    sxx = sum((x - mx) ** 2 for x in xs)
    syy = sum((y - my) ** 2 for y in ys)
    return sxy / math.sqrt(sxx * syy) if sxx and syy else None


def profile(name, series, unit):
    """一条序列的画像：口径、性质、点数、起止、取值范围、日期键分布"""
    weeks = {k: week_of(k) for k in series}
    if series and all(weeks.values()):
        ordered = sorted(weeks, key=lambda k: weeks[k])
        kind = "week"
    else:
        ordered = sorted(series, key=lambda k: (day_of(k) or dt.date.max, str(k)))
        kind = "date"
    out = {"name": name, "unit": unit, "derivation": DERIVED.get(name, "文件未声明"),
           "derivation_source": DERIVED_SOURCE.get(name),
           "n": len(series), "key_kind": kind,
           "first_key": ordered[0] if ordered else None, "last_key": ordered[-1] if ordered else None}
    numeric = [(k, series[k]) for k in ordered if isinstance(series[k], (int, float))]   # 按时间先后
    values = [v for _, v in numeric]
    out["n_numeric"] = len(values)
    if values:
        lo, hi = min(values), max(values)
        run, start = longest_run(values)
        out.update(min=lo, max=hi, n_at_min=sum(1 for v in values if v == lo), longest_identical_run=run,
                   longest_run_keys=(numeric[start][0], numeric[start + run - 1][0]))   # 最长连续相同取值的起止键
    if kind == "week":
        per_year = collections.defaultdict(set)
        for y, w in weeks.values():
            per_year[y].add(w)
        out["weeks_per_year"] = {str(y): len(ws) for y, ws in sorted(per_year.items())}
        out["keys_not_iso_week"] = sorted(k for k, yw in weeks.items() if monday_of(*yw) is None)
        out["missing_week_numbers"] = {
            str(y): [w for w in range(1, max(ws) + 1) if w not in ws]
            for y, ws in sorted(per_year.items()) if len(ws) < max(ws)}
    else:
        wd = collections.Counter()
        for k in series:
            d = day_of(k)
            wd[d.isoweekday() if d else 0] += 1
        out["weekday_counts"] = {(WEEKDAY_NAMES[i - 1] if i else "无法识别"): wd.get(i, 0) for i in range(0, 8) if i or wd.get(0)}
    return out


def key_note(p):
    """日期键分布的一句话说明"""
    if p["key_kind"] == "week":
        years = " ".join("%s:%d" % (y, n) for y, n in p["weeks_per_year"].items())
        missing = " ".join("%s:%s" % (y, w) for y, w in p["missing_week_numbers"].items())
        bits = ["周键，每年周数 " + years]
        if p["keys_not_iso_week"]:
            bits.append("不是 ISO 周的键 %d 个" % len(p["keys_not_iso_week"]))
        if missing:
            bits.append("缺周号 " + missing)
        return "；".join(bits)
    return "日期键，星期分布 " + " ".join("%s%d" % (k, v) for k, v in p["weekday_counts"].items() if v)


def sample_identity(snapshots):
    """样本口径：（样本产量 − 表观需求）× 7 对比样本库存的环比，按数据日期配对"""
    inventories = []
    for date, cards in sorted(snapshots.items()):
        card = cards.get(CARD_INVENTORY) if isinstance(cards, dict) else None
        if not isinstance(card, dict):
            continue
        value, change, day = parse_number(card.get("值")), parse_number(card.get("环比")), day_of(card.get("数据日期") or date)
        if value is not None and day:
            inventories.append((day, value, change))
    rows = []
    for date, cards in sorted(snapshots.items()):
        if not isinstance(cards, dict):
            continue
        prod, dem = cards.get(CARD_PRODUCTION), cards.get(CARD_DEMAND)
        if not (isinstance(prod, dict) and isinstance(dem, dict)):
            continue
        pv, qv = parse_number(prod.get("值")), parse_number(dem.get("值"))
        day = day_of(prod.get("数据日期") or date)
        if pv is None or qv is None or day is None:
            continue
        implied = (pv - qv) * DAYS_PER_WEEK
        row = {"date": day.isoformat(), "production": pv, "apparent_demand": qv,
               "implied_change": round(implied, 4)}
        near = sorted(((abs((di - day).days), di, value, change) for di, value, change in inventories
                       if abs((di - day).days) <= NEAR_DAYS), key=lambda t: t[:3])      # 环比可能缺失，不参与排序
        if near:
            gap, di, value, change = near[0]
            row.update(inventory_date=di.isoformat(), gap_days=gap, inventory_value=value,
                       inventory_change_reported=change)
            if change is not None:
                row["residual"] = round(implied - change, 4)
                row["matches"] = abs(implied - change) <= MATCH_TOL
            else:
                row["note"] = "库存快照没有可识别的环比，无法比较"
        else:
            row["note"] = "±%d 天内没有样本库存快照，无法配对" % NEAR_DAYS
        rows.append(row)
    comparable = [r for r in rows if "residual" in r]
    return {"rows": rows, "n_computable": len(rows), "n_comparable": len(comparable),
            "n_matched": sum(1 for r in comparable if r["matches"]), "match_tol": MATCH_TOL, "near_days": NEAR_DAYS}


def national_identity(sd_series, inv_series):
    """全国口径：（供应 − 上游表需）× 7 对比全国库存的周变化；周键按 ISO 周对齐"""
    supply, demand, national = sd_series.get("供应", {}), sd_series.get("上游表需", {}), inv_series.get("全国库存", {})
    net, rates, unmapped = {}, {}, []
    for key, value in supply.items():
        yw = week_of(key)
        monday = monday_of(*yw) if yw else None
        other = demand.get(key)
        if monday is None:
            unmapped.append(str(key))
        elif isinstance(value, (int, float)) and isinstance(other, (int, float)):
            net[monday] = (value - other) * DAYS_PER_WEEK
            rates[monday] = value
    by_week = {}
    for key in sorted(national, key=lambda k: (day_of(k) or dt.date.max, str(k))):
        day, value = day_of(key), national[key]
        if day and isinstance(value, (int, float)):
            by_week[monday_of(*day.isocalendar()[:2])] = value      # 同一周有两个日期时取较晚的
    weeks = sorted(by_week)
    change = {b: by_week[b] - by_week[a] for a, b in zip(weeks, weeks[1:]) if (b - a).days == DAYS_PER_WEEK}
    pairs = {shift: [] for shift in SHIFTS}
    for week, delta in sorted(change.items()):
        for shift in SHIFTS:
            key = week + dt.timedelta(days=DAYS_PER_WEEK * shift)
            if key in net:
                pairs[shift].append((net[key], delta, week))
    rows = [dict(shift=shift, **pair_stats([(x, y) for x, y, _ in pairs[shift]])) for shift in SHIFTS]
    by_year = {}
    for shift in SHIFTS:
        per_year = collections.defaultdict(list)
        for x, y, week in pairs[shift]:
            per_year[week.isocalendar()[0]].append((x, y))
        for year, pl in per_year.items():
            by_year.setdefault(str(year), {})[str(shift)] = pair_stats(pl)
    # 两种相邻对齐（−1 周、0 周）下任一吻合的周数：如果表需是由库存变化倒推的，对齐正确的周应当逐周吻合
    adjacent = (-1, 0)
    either_paired = either_hit = 0
    unmatched, unpaired = [], []
    for week, delta in sorted(change.items()):
        hits = [net[week + dt.timedelta(days=DAYS_PER_WEEK * shift)] for shift in adjacent
                if week + dt.timedelta(days=DAYS_PER_WEEK * shift) in net]
        if not hits:
            unpaired.append(week.isoformat())
            continue
        either_paired += 1
        if any(abs(x - delta) <= NATIONAL_TOL for x in hits):
            either_hit += 1
        else:
            unmatched.append(week.isoformat())
    unmatched_by_year = collections.Counter(w[:4] for w in unmatched)
    paired_by_year = collections.Counter(w.isoformat()[:4] for w in sorted(change) if w.isoformat() not in unpaired)
    return {"net_weeks": len(net), "unmapped_keys": sorted(unmapped), "inventory_weeks": len(by_week),
            "change_weeks": len(change), "std_net": stdev(list(net.values())),
            "std_change": stdev(list(change.values())),
            "mean_abs_net": mean([abs(x) for x in net.values()]) if net else None,
            "mean_abs_change": mean([abs(y) for y in change.values()]) if change else None,
            "tol": NATIONAL_TOL, "shifts": rows, "by_year": by_year,
            "adjacent_shifts": list(adjacent), "within_tol_adjacent": either_hit, "n_adjacent": either_paired,
            "unmatched_adjacent": unmatched, "unpaired_adjacent": unpaired,
            "unmatched_by_year": {y: unmatched_by_year[y] for y in sorted(paired_by_year)},
            "paired_by_year": dict(sorted(paired_by_year.items())),
            "last_supply": {"week": max(rates).isoformat(), "value": rates[max(rates)]} if rates else None,
            "last_inventory": {"week": max(by_week).isoformat(), "value": by_week[max(by_week)]} if by_week else None,
            "net": {w.isoformat(): v for w, v in sorted(net.items())},
            "change": {w.isoformat(): v for w, v in sorted(change.items())}}


def pair_stats(pairs):
    """一组（供应净额, 库存周变化）配对的读数"""
    xs, ys = [x for x, _ in pairs], [y for _, y in pairs]
    signed = [(x, y) for x, y in pairs if x != 0 and y != 0]
    return {"n": len(pairs), "corr": pearson(xs, ys),
            "direction_agree": sum(1 for x, y in signed if (x > 0) == (y > 0)), "direction_n": len(signed),
            "within_tol": sum(1 for x, y in pairs if abs(x - y) <= NATIONAL_TOL)}


def same_unit_check(snapshots, sd_series):
    """同为「万吨/日」自述口径的两个量：指数卡的样本产量与周度序列的全国供应，按文件数值直接相除"""
    supply = {}
    for key, value in sd_series.get("供应", {}).items():
        monday = monday_of(*(week_of(key) or (0, 0)))
        if monday and isinstance(value, (int, float)):
            supply[monday] = (key, value)
    rows, skipped = [], []
    for date, cards in sorted(snapshots.items()):
        card = cards.get(CARD_PRODUCTION) if isinstance(cards, dict) else None
        if not isinstance(card, dict):
            continue
        day, value = day_of(card.get("数据日期") or date), parse_number(card.get("值"))
        if day is None or value is None or not value:
            skipped.append({"date": date, "note": "指数卡没有可识别的样本产量"})
            continue
        week = min(supply, key=lambda w: (abs((w - day).days), w))
        gap = abs((week - day).days)
        if gap > NEAR_DAYS:
            skipped.append({"date": day.isoformat(), "note": "±%d 天内没有供应周键，无法配对" % NEAR_DAYS})
            continue
        key, national = supply[week]
        rows.append({"date": day.isoformat(), "sample_production": value, "supply_key": key, "gap_days": gap,
                     "national_supply": national, "ratio_national_over_sample": round(national / value, 2)})
    return {"unit": UNITS["供应"], "rows": rows, "skipped": skipped,
            "national_supply_range": [min(v for _, v in supply.values()), max(v for _, v in supply.values())]
            if supply else None}


def compute(data_dir=DEFAULT_DIR):
    data = {}
    for fname, _ in FILES:
        with open(os.path.join(data_dir, fname), encoding="utf-8") as fh:
            data[fname] = json.load(fh)
    with open(os.path.join(data_dir, "indices.json"), encoding="utf-8") as fh:
        data["indices.json"] = json.load(fh)
    scraped = sorted({d.get("_最近抓取") for d in data.values() if d.get("_最近抓取")})
    profiles = [profile(name, data[fname].get("序列", {}).get(name, {}), UNITS[name])
                for fname, names in FILES for name in names]
    snapshots = data["indices.json"].get("快照", {})
    cards = {}
    for date, on_day in sorted(snapshots.items()):
        if not isinstance(on_day, dict):
            continue
        for name, card in on_day.items():
            if isinstance(card, dict):
                cards.setdefault(name, []).append(
                    {"snapshot": date, "data_date": card.get("数据日期"), "value": parse_number(card.get("值")),
                     "raw": card.get("值"), "change": parse_number(card.get("环比"))})
    return {"note": NOTE,
            "data": {"dir": os.path.relpath(data_dir, ROOT).replace(os.sep, "/"), "scraped_at": scraped,
                     "self_description": {fname: {k: v for k, v in data[fname].items() if k in ("_说明", "口径")}
                                          for fname, _ in FILES}},
            "independence": profiles,
            "index_cards": [{"card": name, "n": len(rows), "balance_role": CARD_ROLE.get(name), "values": rows}
                            for name, rows in sorted(cards.items())],
            "sample_identity": sample_identity(snapshots),
            "national_identity": national_identity(data["supply_demand_series.json"].get("序列", {}),
                                                   data["inventory_series.json"].get("序列", {})),
            "same_unit_check": same_unit_check(snapshots, data["supply_demand_series.json"].get("序列", {}))}


def pad(text, width):
    """按显示宽度补空格（全角字符算 2 列）"""
    text = str(text)
    shown = sum(2 if unicodedata.east_asian_width(ch) in "WF" else 1 for ch in text)
    return text + " " * max(0, width - shown)


def shift_label(shift):
    return "0 周" if shift == 0 else "%+d 周" % shift


def fmt(value, digits=2):
    return "不适用" if value is None else ("%." + str(digits) + "f") % value


def signed(value, digits=2):
    return "不适用" if value is None else ("%+." + str(digits) + "f") % value


def summary_text(res):
    L = []
    L.append("最简平衡表（只读：数据独立性地图 + 恒等式复算 + 量级对照）")
    L.append("数据：%s（最近抓取 %s；历史快照，不再更新）" % (res["data"]["dir"], "、".join(res["data"]["scraped_at"])))
    L.append("")
    L.append("一、独立性地图（口径为文件自述，原样引用；性质只登记文件自己写明的）")
    L.append(pad("序列", 16) + pad("自述口径", 20) + pad("性质", 26) + pad("点数", 6) + pad("起止", 28)
             + pad("取值范围", 18) + pad("最小值点数", 12) + "最长连续相同")
    for p in res["independence"]:
        span = "%s–%s" % (p["first_key"], p["last_key"]) if p["n"] else "—"
        rng = "%s–%s" % (fmt(p["min"]), fmt(p["max"])) if p["n_numeric"] else "—"
        L.append(pad(p["name"], 16) + pad(p["unit"], 20) + pad(p["derivation"], 26) + pad(p["n"], 6) + pad(span, 28)
                 + pad(rng, 18) + pad(p.get("n_at_min", "—"), 12) + str(p.get("longest_identical_run", "—")))
        L.append("    " + key_note(p))
        if p.get("longest_identical_run", 0) > 1:
            L.append("    最长连续相同取值出现在 %s 至 %s" % p["longest_run_keys"])
    L.append("")
    L.append("指数卡快照（indices.json，共 %d 个日期）：" % len({v["snapshot"] for c in res["index_cards"] for v in c["values"]}))
    for c in res["index_cards"]:
        L.append("    " + pad(c["card"], 34) + pad(c["balance_role"] or "未归类", 20) + "%d 个快照" % c["n"])
    s = res["sample_identity"]
    L.append("")
    L.append("二、恒等式复算")
    L.append("样本口径（万吨）：（样本产量 − 表观需求）× 7 对比样本库存的环比，数据日期相隔不超过 %d 天才配对" % s["near_days"])
    for r in s["rows"]:
        line = "  %s：(%.2f − %.2f) × 7 = %s" % (r["date"], r["production"], r["apparent_demand"], signed(r["implied_change"]))
        if "residual" in r:
            line += "；库存环比 %s（数据日期 %s，相隔 %d 天）；残差 %s%s" % (
                signed(r["inventory_change_reported"]), r["inventory_date"], r["gap_days"], signed(r["residual"]),
                " → 吻合" if r["matches"] else "")
        else:
            line += "；" + r["note"]
        L.append(line)
    L.append("  可复算 %d 个点，可比较 %d 个，残差不超过 %.2f 的 %d 个" % (
        s["n_computable"], s["n_comparable"], s["match_tol"], s["n_matched"]))
    n = res["national_identity"]
    L.append("全国口径（文件自述单位，未换算）：（供应 − 上游表需）× 7 对比全国库存的周变化")
    L.append("  供应净额 %d 周（%d 个周键不是 ISO 周，无法对齐）；全国库存 %d 周，周变化 %d 个；偏移 0 周时可配对 %d 周" % (
        n["net_weeks"], len(n["unmapped_keys"]), n["inventory_weeks"], n["change_weeks"],
        [r for r in n["shifts"] if r["shift"] == 0][0]["n"]))
    L.append("  偏移 = 库存第 w 周的变化 对 供应第 w+偏移 周的净额；两者相差不超过 %s（文件单位）记为「逐周吻合」：" % fmt(n["tol"]))
    L.append("    逐周吻合：" + " | ".join("%s %d/%d" % (shift_label(r["shift"]), r["within_tol"], r["n"]) for r in n["shifts"]))
    L.append("    相关系数：" + " | ".join("%s %s" % (shift_label(r["shift"]), fmt(r["corr"], 4)) for r in n["shifts"]))
    L.append("    方向一致率：" + " | ".join("%s %d/%d" % (shift_label(r["shift"]), r["direction_agree"], r["direction_n"])
                                         for r in n["shifts"]))
    years = []
    for year, per_year in sorted(n["by_year"].items()):
        best = max(per_year.items(), key=lambda kv: (kv[1]["within_tol"], -abs(int(kv[0]))))
        years.append("%s 年 %s（%d/%d）" % (year, shift_label(int(best[0])), best[1]["within_tol"], best[1]["n"]))
    L.append("    各年最吻合的偏移：" + "；".join(years))
    L.append("    在 %s 两种对齐下任一吻合：%d/%d；未吻合的周按年：%s" % (
        "、".join(shift_label(s) for s in n["adjacent_shifts"]), n["within_tol_adjacent"], n["n_adjacent"],
        " ".join("%s 年 %d/%d" % (y, n["unmatched_by_year"][y], n["paired_by_year"][y]) for y in n["paired_by_year"])
        or "无"))
    same = res["same_unit_check"]
    L.append("")
    L.append("三、量级对照")
    L.append("  标准差：供应净额 %s，库存周变化 %s；平均绝对值：%s，%s（均为文件自述单位）" % (
        fmt(n["std_net"]), fmt(n["std_change"]), fmt(n["mean_abs_net"]), fmt(n["mean_abs_change"])))
    L.append("  同为「%s」自述口径的两个量（按文件数值直接相除，未换算）：" % same["unit"])
    for r in same["rows"]:
        L.append("    样本产量 %s（指数卡，%s）；全国供应 %s（周度序列，周键 %s，相隔 %d 天）；全国 ÷ 样本 = %s" % (
            fmt(r["sample_production"]), r["date"], fmt(r["national_supply"]), r["supply_key"], r["gap_days"],
            fmt(r["ratio_national_over_sample"])))
    if not same["rows"]:
        L.append("    未获取到可配对的样本产量指数卡")
    for r in same["skipped"]:
        L.append("    %s：%s" % (r["date"], r["note"]))
    if not same["rows"]:
        L.append("    未获取到可配对的样本产量指数卡")
    L.append("")
    L.append("四、说明")
    L.append("  " + res["note"])
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true", help="输出完整结构")
    ap.add_argument("--data-dir", default=DEFAULT_DIR, help="导入数据目录（默认 glass/research/imported-data/collector）")
    args = ap.parse_args()
    res = compute(args.data_dir)
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=1))
    else:
        print(summary_text(res))
    return 0


if __name__ == "__main__":
    sys.exit(main())
