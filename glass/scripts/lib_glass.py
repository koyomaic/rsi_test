#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""lib_glass.py — glass/ 确定性数据层共享库（v6 手工接入，用户授权 2026-12-04）

CZCE 日表抓取解析 / journal 台账解析 / L0 结算规则编码 / performance 重算。
被 czce_daily.py / settle_ledger.py / journal_tail.py 复用；自身不含 CLI。

设计口径（与 glass-researcher.md L0 冻结条款逐条对齐）：
  入场：多 开盘>=T→开盘价；elif 最高>=T→T。空 开盘<=T→开盘价；elif 最低<=T→T。否则未触发
  离场：多 最低<=止损→止损（跳空低开低于止损按开盘价）；elif 最高>=目标→目标；else 收盘
        空镜像：最高>=止损→止损（跳空高开高于止损按开盘价）；elif 最低<=目标→目标；else 收盘
  保守原则：当日高低同时覆盖止损与目标 → 一律按止损结算
  盈亏（点）：多=离场-入场；空=入场-离场；>0 计盈
  违规：止损被触及却未按止损离场→是（脚本按规则构造，恒为否；判定链写入备注供复核）
"""
import datetime as dt
import json
import os
import re
import urllib.request

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
GLASS = os.path.join(_ROOT, "glass")
CACHE = os.path.join(GLASS, "data-cache")
JOURNAL = os.path.join(GLASS, "journal.md")
PERF = os.path.join(GLASS, "performance.json")

CZCE_URL = "http://www.czce.com.cn/cn/DFSStaticFiles/Future/{y}/{ymd}/FutureDataDaily.txt"
_HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"),
    "Referer": "http://www.czce.com.cn/",
}
# 台账 15 列下标
C_DATE, C_CONTRACT, C_DIR, C_TRIG, C_STOP, C_TARGET, C_SRC, C_VER, C_STATUS, \
    C_ENTRY, C_EXITTYPE, C_EXIT, C_PNL, C_VIOL, C_NOTE = range(15)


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
        raise ValueError(f"非法日期: {s}")
    return s


def norm_contract(c):
    """'FG2701'(全码)→'FG701'(郑商所短码)；'FG701' 原样；小写转大写"""
    c = str(c).strip().upper().replace(" ", "")
    m = re.fullmatch(r"([A-Z]{2})(\d{4})", c)
    if m:  # 4 位年月 → 郑商所 3 位短码（年末位+两位月）
        prod, ym = m.group(1), m.group(2)
        return prod + str(int(ym[:2]) % 10) + ym[2:]
    return c


# ---------- CZCE 日表 ----------
def czce_fetch(ymd, use_cache=True):
    """抓取/缓存 CZCE 每日行情表。返回 (text, cached, url)；取不到返回 (None, cached, url)"""
    ymd = norm_date(ymd)
    url = CZCE_URL.format(y=ymd[:4], ymd=ymd)
    os.makedirs(CACHE, exist_ok=True)
    cache_file = os.path.join(CACHE, f"czce-{ymd}.txt")
    if use_cache and os.path.exists(cache_file) and os.path.getsize(cache_file) > 500:
        with open(cache_file, "r", encoding="utf-8") as fh:
            return fh.read(), True, url
    try:
        req = urllib.request.Request(url, headers=_HEADERS)
        raw = urllib.request.urlopen(req, timeout=60).read()
    except Exception as e:
        return None, False, f"{url} ({type(e).__name__})"
    if len(raw) < 500:
        return None, False, url
    text = raw.decode("gbk", "ignore")
    with open(cache_file, "w", encoding="utf-8") as fh:
        fh.write(text)
    return text, False, url


_ROW_RE = re.compile(r"^([A-Z]{1,2}\d{3,4})\s*\|")


def czce_rows(text, contract):
    """解析日表文本，返回合约前缀/短码匹配的行情行列表（按持仓量降序）"""
    short = norm_contract(contract)
    prefix = re.match(r"^[A-Z]+", short).group(0)
    out = []
    for line in text.splitlines():
        line = line.strip()
        if not _ROW_RE.match(line):
            continue
        cells = [c.strip().replace(",", "") for c in line.split("|")]
        if len(cells) < 13 or not cells[0].startswith(prefix):
            continue
        row = {
            "contract": cells[0],
            "prev_settle": _f(cells[1]), "open": _f(cells[2]), "high": _f(cells[3]),
            "low": _f(cells[4]), "close": _f(cells[5]), "settle": _f(cells[6]),
            "change1": _f(cells[7]), "change2": _f(cells[8]),
            "volume": _f(cells[9]), "oi": _f(cells[10]), "oi_change": _f(cells[11]),
            "turnover": _f(cells[12]) if len(cells) > 12 else None,
        }
        if not row["open"]:
            continue
        out.append(row)
    out.sort(key=lambda r: -(r["oi"] or 0))
    return out


def czce_one(text, contract):
    """取精确匹配某短码的一行；找不到返回 None"""
    short = norm_contract(contract)
    for r in czce_rows(text, short):
        if r["contract"] == short:
            return r
    return None


# ---------- journal 台账 ----------
def journal_cells(line):
    """台账行 → 15 列单元格（不足 15 列返回空列表）。前 14 列按竖线切分；
    第 15 列（备注）取余下全文——备注正文里的竖线是历史惯例，属于备注，不再当分隔符
    （否则结算整行重写时，备注在第一个竖线之后的部分会被静默截掉）"""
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


# ---------- L0 结算规则 ----------
def settle_row(cells, bar):
    """对一行台账按 L0 规则结算。bar = czce_one 的行情 dict。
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
            entry, how = o, f"开盘入场{o:g}(开{o:g}≥触发{T:g})"
        elif h >= T:
            entry, how = T, f"触发价入场{T:g}(高{h:g}≥触发{T:g})"
        else:
            return {"status": "未触发", "entry": "—", "exit_type": "—", "exit_price": "—",
                    "pnl": "—", "viol": "否",
                    "trace": f"未触发：开{o:g}<触发{T:g}且高{h:g}<触发{T:g}，不入场"}
    else:  # 空
        if o <= T:
            entry, how = o, f"开盘入场{o:g}(开{o:g}≤触发{T:g})"
        elif l <= T:
            entry, how = T, f"触发价入场{T:g}(低{l:g}≤触发{T:g})"
        else:
            return {"status": "未触发", "entry": "—", "exit_type": "—", "exit_price": "—",
                    "pnl": "—", "viol": "否",
                    "trace": f"未触发：开{o:g}>触发{T:g}且低{l:g}>触发{T:g}，不入场"}
    # 离场判定（三.2 + 保守原则）——每分支直接定型；离场类型用台账既有短词（止损/目标/收盘）
    if d == "多":
        if l <= S:
            ex = o if o < S else S  # 跳空低开低于止损 → 按开盘价
            et = "止损"
            why = f"止损离场{ex:g}（低{l:g}≤止损{S:g}" + (f"，跳空按开盘{o:g}" if o < S else "") + "）"
            if h >= G:
                why += f"；保守原则：高{h:g}也覆目标{G:g}，按止损"
        elif h >= G:
            ex, et, why = G, "目标", f"目标离场{G:g}(高{h:g}≥目标{G:g})"
        else:
            ex, et, why = c, "收盘", f"收盘平仓{c:g}"
        pnl = round(ex - entry, 2)
    else:  # 空
        if h >= S:
            ex = o if o > S else S  # 跳空高开高于止损 → 按开盘价
            et = "止损"
            why = f"止损离场{ex:g}（高{h:g}≥止损{S:g}" + (f"，跳空按开盘{o:g}" if o > S else "") + "）"
            if l <= G:
                why += f"；保守原则：低{l:g}也覆目标{G:g}，按止损"
        elif l <= G:
            ex, et, why = G, "目标", f"目标离场{G:g}(低{l:g}≤目标{G:g})"
        else:
            ex, et, why = c, "收盘", f"收盘平仓{c:g}"
        pnl = round(entry - ex, 2)
    fmt = lambda v: f"{v:g}" if v == int(v) else f"{v:.2f}"
    return {"status": "已入场", "entry": fmt(entry), "exit_type": et,
            "exit_price": fmt(ex), "pnl": f"{pnl:+g}" if pnl else "0",
            "viol": "否", "trace": f"{how}；{why}"}


# ---------- performance 重算 ----------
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
    # 确定性逐笔清单（幂等重放；研报叙事由研究员在 notes 后追加）
    circ = "①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳"
    ledger = []
    for i, r in enumerate(rows):
        c = r["cells"]
        short = "、".join(x for x in (c[C_DIR], c[C_TRIG], c[C_STOP], c[C_TARGET]) if x and x != "—")
        tail = {"未触发": "未触发不入场", "观望": "观望终态", "数据缺失": "数据缺失",
                "待结算": "待结算"}.get(c[C_STATUS],
                f"已入场→{c[C_EXITTYPE]}{c[C_PNL]}点")
        ledger.append(f"{circ[i] if i < 20 else i}{c[C_DATE][5:]}({short},{c[C_VER]},{tail})")
    perf["notes"] = ("逐笔清单（脚本重算）：" + "；".join(ledger) +
                     f"。指标现状：entered={len(entered_rows)}，win_rate={perf['win_rate']}，"
                     f"entry_rate={perf['entry_rate']}，violation_count={viol}，"
                     f"consecutive_losses={consec}，net_points={perf['net_points']}。")
    return perf
