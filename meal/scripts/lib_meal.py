#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""lib_meal.py — meal/ 确定性数据层共享库（v1，2026-12-16 建立）

豆粕（M，大商所）日线取数 / journal 台账解析 / L0 结算规则编码 / performance 重算。
被 settle_ledger.py / north_star_meal.py / meal_data.py 复用；自身不含 CLI。

设计口径（与 glass/scripts/lib_glass.py 逐条对齐，结算规则一字未改）：
  入场：多 开盘>=T→开盘价；elif 最高>=T→T。空 开盘<=T→开盘价；elif 最低<=T→T。否则未触发
  离场：多 最低<=止损→止损（跳空低开低于止损按开盘价）；elif 最高>=目标→目标；else 收盘
        空镜像：最高>=止损→止损（跳空高开高于止损按开盘价）；elif 最低<=目标→目标；else 收盘
  保守原则：当日高低同时覆盖止损与目标 → 一律按止损结算
  盈亏（点）：多=离场-入场；空=入场-离场；>0 计盈
  违规：止损被触及却未按止损离场→是（脚本按规则构造，恒为否；判定链写入备注供复核）

数据源（2026-12-16 实测，详见 meal/README.md）：
  主源  新浪财经合约日线 futures_zh_daily_sina(symbol=Mxxxx) —— OHLC/成交量/持仓/结算
  交叉  生意社 futures_spot_price_previous(date=) 的「主力合约价格」；仅当其主力合约与台账
        合约一致时才比对（不一致说明换月，比对无意义）
  禁用  钢联（mysteel）任何接口 —— 用户裁定
  不可用 大商所官方站（dce.com.cn）2026-12-16 直连与代理均 000；席位/仓单/交割官方腿缺失，
        仓单改用东财 futures_inventory_em（见 meal_data.py）
"""
import datetime as dt
import json
import os
import re
import time

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MEAL = os.path.join(_ROOT, "meal")
CACHE = os.path.join(MEAL, "data-cache")
JOURNAL = os.path.join(MEAL, "journal.md")
PERF = os.path.join(MEAL, "performance.json")

# 台账 15 列下标（与 glass 完全一致）
C_DATE, C_CONTRACT, C_DIR, C_TRIG, C_STOP, C_TARGET, C_SRC, C_VER, C_STATUS, \
    C_ENTRY, C_EXITTYPE, C_EXIT, C_PNL, C_VIOL, C_NOTE = range(15)

LOT_SIZE = 10          # 豆粕 1 手 = 10 吨
PROD = "M"


# ---------- 基础 ----------
def _f(x):
    """安全转 float；失败返回 None"""
    try:
        return float(str(x).replace(",", "").strip())
    except (TypeError, ValueError):
        return None


def norm_date(s):
    """'2026-12-03' / '20261203' / datetime → 'YYYYMMDD'"""
    if isinstance(s, dt.date):
        return s.strftime("%Y%m%d")
    s = str(s).strip().replace("-", "")
    if not re.fullmatch(r"\d{8}", s):
        raise ValueError("非法日期: %s" % s)
    return s


def norm_contract(c):
    """'m2705'→'M2705'。大商所合约保留 4 位年月，不做郑商所短码折算。"""
    return str(c).strip().upper().replace(" ", "")


def _ak():
    import akshare as ak
    return ak


# ---------- 新浪合约日线（主源） ----------
def sina_series(contract, use_cache=True):
    """取新浪合约日线全序列（按日期升序）。返回 (rows, cached, src)。"""
    contract = norm_contract(contract)
    os.makedirs(CACHE, exist_ok=True)
    cache_file = os.path.join(CACHE, "sina-%s.json" % contract)
    if use_cache and os.path.exists(cache_file):
        try:
            with open(cache_file, "r", encoding="utf-8") as fh:
                obj = json.load(fh)
            rows = obj.get("rows") or []
            if rows:
                return rows, True, "缓存 %s（取于 %s）" % (os.path.basename(cache_file), obj.get("fetched_at"))
        except Exception:  # noqa: BLE001  缓存坏了就当没有
            pass
    try:
        df = _ak().futures_zh_daily_sina(symbol=contract)
    except Exception as e:  # noqa: BLE001
        return [], False, "新浪 %s 取数失败（%s）" % (contract, type(e).__name__)
    rows = []
    for r in df.to_dict("records"):
        d = str(r.get("date", "")).replace("-", "")[:8]
        if not re.fullmatch(r"\d{8}", d):
            continue
        rows.append({"date": d, "open": _f(r.get("open")), "high": _f(r.get("high")),
                     "low": _f(r.get("low")), "close": _f(r.get("close")),
                     "settle": _f(r.get("settle")), "volume": _f(r.get("volume")),
                     "oi": _f(r.get("hold"))})
    rows.sort(key=lambda x: x["date"])
    if rows:
        with open(cache_file, "w", encoding="utf-8") as fh:
            json.dump({"contract": contract, "fetched_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                       "rows": rows}, fh, ensure_ascii=False)
    return rows, False, "新浪财经 futures_zh_daily_sina(%s)" % contract


def bar_for(contract, ymd, use_cache=True):
    """取某合约某交易日的行情 bar（含昨结/昨收）。取不到返回 (None, src)。"""
    ymd = norm_date(ymd)
    rows, cached, src = sina_series(contract, use_cache=use_cache)
    hit = next((r for r in rows if r["date"] == ymd), None)
    if hit is None and cached and use_cache:
        # 缓存里没有该日（可能是缓存早于该交易日）→ 重取一次再判定
        rows, cached, src = sina_series(contract, use_cache=False)
        hit = next((r for r in rows if r["date"] == ymd), None)
    if hit is None:
        return None, src
    idx = rows.index(hit)
    prev = rows[idx - 1] if idx > 0 else None
    bar = dict(hit)
    bar["prev_settle"] = prev["settle"] if prev else None
    bar["prev_close"] = prev["close"] if prev else None
    bar["contract"] = norm_contract(contract)
    return bar, src


def atr5(contract, ymd, use_cache=True):
    """ATR5 = 近 5 个交易日 TR 均值；TR = max(高−低, |高−昨结|, |低−昨结|)（口径与 glass 一致，用昨结）。
    返回 (atr, 用到的日期列表)；样本不足返回 (None, [])。"""
    ymd = norm_date(ymd)
    rows, _, _ = sina_series(contract, use_cache=use_cache)
    upto = [r for r in rows if r["date"] <= ymd]
    if len(upto) < 6:
        return None, []
    trs, used = [], []
    for i in range(len(upto) - 5, len(upto)):
        cur, prev = upto[i], upto[i - 1]
        if None in (cur["high"], cur["low"], prev["settle"]):
            return None, []
        tr = max(cur["high"] - cur["low"], abs(cur["high"] - prev["settle"]),
                 abs(cur["low"] - prev["settle"]))
        trs.append(tr)
        used.append(cur["date"])
    return round(sum(trs) / len(trs), 2), used


def main_contract(ymd=None):
    """当期主力合约：取新浪 M0 主力连续序列里该日成交量最大的写法不可得，
    改用生意社「主力合约代码」（2026-12-16 实测可用）；取不到返回 None。"""
    try:
        d = norm_date(ymd) if ymd else dt.date.today().strftime("%Y%m%d")
    except ValueError:
        return None
    for i in range(0, 10):
        day = (dt.datetime.strptime(d, "%Y%m%d").date() - dt.timedelta(days=i)).strftime("%Y%m%d")
        try:
            df = _ak().futures_spot_price_previous(date=day)
            hit = df[df["商品"].astype(str).str.contains("豆粕", na=False)]
            if len(hit):
                code = str(hit.iloc[0]["主力合约代码"]).strip()
                if re.fullmatch(r"\d{4}", code):
                    return PROD + code
                if re.fullmatch(r"[A-Za-z]{1,2}\d{4}", code):
                    return norm_contract(code)
        except Exception:  # noqa: BLE001  单日失败（列名不同/无数据）跳过
            continue
    return None


# ---------- 生意社交叉核对（辅源） ----------
def sunsirs_crosscheck(ymd, contract):
    """生意社主力合约价格交叉核对。返回 dict（可用/不可用+原因）或 None（取不到）。"""
    ymd = norm_date(ymd)
    try:
        df = _ak().futures_spot_price_previous(date=ymd)
    except Exception:  # noqa: BLE001
        return None
    try:
        hit = df[df["商品"].astype(str).str.contains("豆粕", na=False)]
        if not len(hit):
            return None
        r = hit.iloc[0]
        code = str(r["主力合约代码"]).strip()
        want = norm_contract(contract)
        same = code == want or (re.fullmatch(r"\d{4}", code) and want == PROD + code)
        if not same:
            return {"可用": False, "原因": "生意社主力合约 %s 与台账合约 %s 不一致（换月），不比对" % (code, want)}
        return {"可用": True, "主力合约代码": code,
                "主力合约价格": _f(r["主力合约价格"]),
                "现货价格": _f(r["现货价格"]),
                "主力合约基差": _f(r["主力合约基差"])}
    except Exception:  # noqa: BLE001
        return None


# ---------- journal 台账 ----------
def journal_cells(line):
    """台账行 → 15 列单元格（不足 15 列返回空列表）。前 14 列按竖线切分；
    第 15 列（备注）取余下全文——备注正文里的竖线属于备注，不再当分隔符
    （否则结算整行重写时，备注在第一个竖线之后的部分会被静默截掉；与 lib_glass 同规则）"""
    parts = line.strip().split("|", 15)
    if len(parts) < 16:
        return []
    cells = [c.strip() for c in parts[1:15]]
    cells.append(parts[15].strip().rstrip("|").strip())
    return cells


def journal_parse(path=JOURNAL):
    """解析台账 → 行列表。每行 {idx(文件行号), cells(15), line(原文)}"""
    rows = []
    if not os.path.exists(path):
        return rows
    with open(path, "r", encoding="utf-8") as fh:
        for i, line in enumerate(fh):
            if re.match(r"^\|\s*\d{4}-\d{2}-\d{2}\s*\|", line):
                cells = journal_cells(line)
                if len(cells) == 15:
                    rows.append({"idx": i, "cells": cells, "line": line.rstrip("\n")})
    return rows


def journal_row_line(cells):
    return "| " + " | ".join(cells) + " |"


# ---------- L0 结算规则（与 lib_glass.settle_row 逐字同口径） ----------
def settle_row(cells, bar):
    """对一行台账按 L0 规则结算。bar = bar_for 的行情 dict。
    返回 {status, entry, exit_type, exit_price, pnl, viol, trace}；数据不足 → status='数据缺失'"""
    d = cells[C_DIR].strip()
    T, S, G = _f(cells[C_TRIG]), _f(cells[C_STOP]), _f(cells[C_TARGET])
    if d not in ("多", "空") or None in (T, S, G):
        return {"status": "数据缺失", "entry": "—", "exit_type": "—", "exit_price": "—",
                "pnl": "—", "viol": "—", "trace": "行字段不完整（方向/触发/止损/目标）"}
    need = ("open", "high", "low", "close")
    if any(bar.get(k) is None for k in need):
        return {"status": "数据缺失", "entry": "—", "exit_type": "—", "exit_price": "—",
                "pnl": "—", "viol": "—", "trace": "行情缺 OHLC"}

    o, h, l, c = (bar[k] for k in need)
    # 入场判定（三.1）
    if d == "多":
        if o >= T:
            entry, how = o, "开盘入场%g(开%g≥触发%g)" % (o, o, T)
        elif h >= T:
            entry, how = T, "触发价入场%g(高%g≥触发%g)" % (T, h, T)
        else:
            return {"status": "未触发", "entry": "—", "exit_type": "—", "exit_price": "—",
                    "pnl": "—", "viol": "否",
                    "trace": "未触发：开%g<触发%g且高%g<触发%g，不入场" % (o, T, h, T)}
    else:  # 空
        if o <= T:
            entry, how = o, "开盘入场%g(开%g≤触发%g)" % (o, o, T)
        elif l <= T:
            entry, how = T, "触发价入场%g(低%g≤触发%g)" % (T, l, T)
        else:
            return {"status": "未触发", "entry": "—", "exit_type": "—", "exit_price": "—",
                    "pnl": "—", "viol": "否",
                    "trace": "未触发：开%g>触发%g且低%g>触发%g，不入场" % (o, T, l, T)}
    # 离场判定（三.2 + 保守原则）
    if d == "多":
        if l <= S:
            ex = o if o < S else S  # 跳空低开低于止损 → 按开盘价
            et = "止损"
            why = "止损离场%g（低%g≤止损%g" % (ex, l, S) + ("，跳空按开盘%g" % o if o < S else "") + "）"
            if h >= G:
                why += "；保守原则：高%g也覆目标%g，按止损" % (h, G)
        elif h >= G:
            ex, et, why = G, "目标", "目标离场%g(高%g≥目标%g)" % (G, h, G)
        else:
            ex, et, why = c, "收盘", "收盘平仓%g" % c
        pnl = round(ex - entry, 2)
    else:  # 空
        if h >= S:
            ex = o if o > S else S  # 跳空高开高于止损 → 按开盘价
            et = "止损"
            why = "止损离场%g（高%g≥止损%g" % (ex, h, S) + ("，跳空按开盘%g" % o if o > S else "") + "）"
            if l <= G:
                why += "；保守原则：低%g也覆目标%g，按止损" % (l, G)
        elif l <= G:
            ex, et, why = G, "目标", "目标离场%g(低%g≤目标%g)" % (G, l, G)
        else:
            ex, et, why = c, "收盘", "收盘平仓%g" % c
        pnl = round(entry - ex, 2)

    def fmt(v):
        return "%g" % v if v == int(v) else "%.2f" % v

    return {"status": "已入场", "entry": fmt(entry), "exit_type": et,
            "exit_price": fmt(ex), "pnl": "%+g" % pnl if pnl else "0",
            "viol": "否", "trace": "%s；%s" % (how, why)}


# ---------- performance 重算（与 lib_glass.perf_compute 同口径） ----------
def perf_compute(rows, as_of):
    """从台账全量重算 performance（幂等）。口径：
    trading_days = 非数据缺失总行数；signal_days = 其中方向为多/空的行数
    entered = 已入场；entry_rate = entered/trading_days；win_rate = wins/entered
    数据缺失行计入 data_missing_days，不入分母"""
    miss = sum(1 for r in rows if r["cells"][C_STATUS] == "数据缺失")
    trading = len(rows) - miss
    signals = [r for r in rows if r["cells"][C_DIR] in ("多", "空") and r["cells"][C_STATUS] != "数据缺失"]
    entered_rows = [r for r in signals if r["cells"][C_STATUS] == "已入场"]
    pnls = [_f(r["cells"][C_PNL]) for r in entered_rows]
    pnls = [p for p in pnls if p is not None]
    wins = sum(1 for p in pnls if p > 0)
    viol = sum(1 for r in rows if r["cells"][C_VIOL] == "是")
    consec = 0
    for p in reversed(pnls):
        if p < 0:
            consec += 1
        else:
            break
    contract = next((r["cells"][C_CONTRACT] for r in reversed(signals)), "—")
    perf = {
        "as_of": as_of, "contract": contract,
        "trading_days": trading, "signal_days": len(signals),
        "entered": len(entered_rows),
        "entry_rate": round(len(entered_rows) / trading, 3) if trading else 0,
        "wins": wins,
        "win_rate": round(wins / len(entered_rows), 3) if entered_rows else 0,
        "net_points": round(sum(pnls), 2),
        "violation_count": viol, "data_missing_days": miss,
        "consecutive_losses": consec,
        "notes": "",
    }
    circ = "①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳"
    ledger = []
    for i, r in enumerate(rows):
        c = r["cells"]
        short = "、".join(x for x in (c[C_DIR], c[C_TRIG], c[C_STOP], c[C_TARGET]) if x and x != "—")
        tail = {"未触发": "未触发不入场", "观望": "观望终态", "数据缺失": "数据缺失",
                "待结算": "待结算"}.get(c[C_STATUS],
                                    "已入场→%s%s点" % (c[C_EXITTYPE], c[C_PNL]))
        ledger.append("%s%s(%s,%s,%s)" % (circ[i] if i < 20 else i, c[C_DATE][5:], short, c[C_VER], tail))
    perf["notes"] = ("逐笔清单（脚本重算）：" + "；".join(ledger) +
                     "。指标现状：entered=%d，win_rate=%s，entry_rate=%s，violation_count=%d，"
                     "consecutive_losses=%d，net_points=%s。" % (
                         len(entered_rows), perf["win_rate"], perf["entry_rate"],
                         viol, consec, perf["net_points"]))
    return perf
