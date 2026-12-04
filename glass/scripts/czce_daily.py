#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""czce_daily.py — CZCE 每日行情表确定性取数（替代 webfetch 整表 39.6KB×N）

用法（输出 JSON 到 stdout；取不到 → stderr 报错、exit 1）：
  python3 glass/scripts/czce_daily.py --date 20261203 --contract FG701     # 单合约当日
  python3 glass/scripts/czce_daily.py --date 20261203 --contract FG       # FG 全合约（按持仓降序=主力在前）
  python3 glass/scripts/czce_daily.py --contract FG701 --days 10          # 近10交易日 + TR/ATR5/近5日区间
  python3 glass/scripts/czce_daily.py --date 20261203 --contract FG2701   # 全码自动转短码 FG701
缓存 glass/data-cache/czce-YYYYMMDD.txt（幂等：同日再调零流量零 token）。
"""
import argparse
import datetime as dt
import json
import sys

sys.path.insert(0, __file__.rsplit("/", 1)[0])
import lib_glass as L  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=None, help="YYYYMMDD 或 YYYY-MM-DD，默认今天")
    ap.add_argument("--contract", required=True, help="短码 FG701 / 全码 FG2701 / 前缀 FG")
    ap.add_argument("--days", type=int, default=None, help="回看 N 个交易日（需精确合约），附 ATR5")
    args = ap.parse_args()

    ymd = L.norm_date(args.date) if args.date else dt.date.today().strftime("%Y%m%d")
    contract = L.norm_contract(args.contract)

    if not args.days:
        text, cached, src = L.czce_fetch(ymd)
        if text is None:
            print(json.dumps({"error": f"CZCE 日表不可得: {src}", "date": ymd}, ensure_ascii=False),
                  file=sys.stderr)
            return 1
        rows = L.czce_rows(text, contract)
        exact = [r for r in rows if r["contract"] == contract]
        rows_out = exact if exact else rows
        print(json.dumps({"date": ymd, "contract": contract, "source": src,
                          "cached": cached, "rows": rows_out}, ensure_ascii=False, separators=(",", ":")))
        return 0

    # 回看模式：从 ymd 往前找 N 个有行情的交易日（跳过周末，最多回溯 40 个自然日）
    d = dt.datetime.strptime(ymd, "%Y%m%d").date()
    bars, tried, urls = [], 0, []
    while len(bars) < args.days and tried < 40:
        if d.weekday() < 5:
            tried += 1
            text, cached, src = L.czce_fetch(d.strftime("%Y%m%d"))
            if src not in urls:
                urls.append(src)
            if text is not None:
                bar = L.czce_one(text, contract)
                if bar:
                    bar["date"] = d.strftime("%Y%m%d")
                    bars.append(bar)
        d -= dt.timedelta(days=1)
    if len(bars) < args.days:
        print(json.dumps({"error": f"仅取得 {len(bars)}/{args.days} 个交易日行情"}, ensure_ascii=False),
              file=sys.stderr)
        return 1
    bars.reverse()  # 旧→新
    # TR 与 ATR5：TR=max(H-L, |H-昨结|, |L-昨结|)；ATR5=近5个TR均值
    trs = []
    for i, b in enumerate(bars):
        prev = b["prev_settle"] if b.get("prev_settle") is not None else (
            bars[i - 1]["settle"] if i > 0 else None)
        if prev is not None:
            b["tr"] = round(max(b["high"] - b["low"], abs(b["high"] - prev), abs(b["low"] - prev)), 2)
            trs.append(b["tr"])
    atr5 = round(sum(trs[-5:]) / len(trs[-5:]), 2) if len(trs) >= 5 else None
    last5 = bars[-5:]
    rng = None
    if last5:
        rng = {"high": max(b["high"] for b in last5), "low": min(b["low"] for b in last5)}
    oi_chg_pct = None
    if len(bars) >= 2 and bars[-2]["oi"]:
        oi_chg_pct = round(bars[-1]["oi_change"] / bars[-2]["oi"] * 100, 2)  # 主力逆向警示用
    print(json.dumps({
        "contract": bars[-1]["contract"], "days": [b["date"] for b in bars],
        "bars": bars, "atr5": atr5, "atr5_method": "TR=max(H-L,|H-昨结|,|L-昨结|), ATR5=近5TR均值",
        "last5_range": rng, "latest_oi_change_pct": oi_chg_pct, "sources": urls,
    }, ensure_ascii=False, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
