#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""sizing.py — 豆粕仓位换算（虚拟账本口径：5 万本金 / 单笔风险 2% = 1000 元）

用法：
  python3 meal/scripts/sizing.py --entry 2852 --stop 2793
  python3 meal/scripts/sizing.py --entry 2852 --stop 2793 --capital 50000 --risk 0.02
输出 JSON：每手名义、每手风险、建议手数（向下取整）、名义占本金比、是否可入场。
口径与 scheduler/bin/virtual_book.py 一致：CAPITAL=50000 / RISK_PCT=0.02；1 手 = 10 吨；
保证金不模拟（账本只算风险预算），名义占比过高时给出提示但不拦截。
建议手数 = floor(风险预算 ÷ (|入场−止损| × 10))；每手风险 > 风险预算 → 0 手且不可入场。
"""
import argparse
import json
import sys

LOT = 10  # 吨/手


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--entry", type=float, required=True, help="预计入场价（触发价或开盘价）")
    ap.add_argument("--stop", type=float, required=True, help="止损价")
    ap.add_argument("--capital", type=float, default=50000.0)
    ap.add_argument("--risk", type=float, default=0.02)
    args = ap.parse_args()

    stop_dist = abs(args.entry - args.stop)
    budget = round(args.capital * args.risk, 2)
    risk_per_lot = round(stop_dist * LOT, 2)
    notional_per_lot = round(args.entry * LOT, 2)
    lots = int(budget // risk_per_lot) if risk_per_lot > 0 else 0
    out = {
        "入场价": args.entry, "止损价": args.stop, "止损距离(点)": round(stop_dist, 2),
        "本金": args.capital, "单笔风险预算(元)": budget,
        "每手风险(元)": risk_per_lot, "每手名义(元)": notional_per_lot,
        "建议手数": lots,
        "建议手数对应风险(元)": round(lots * risk_per_lot, 2),
        "名义占本金比": round(lots * notional_per_lot / args.capital, 3) if args.capital else None,
        "可入场": bool(lots >= 1),
    }
    if not out["可入场"]:
        out["提示"] = "每手风险 %.0f 元 > 单笔风险预算 %.0f 元：按 2%% 口径不可入场（止损太远或合约太大）" % (
            risk_per_lot, budget)
    elif out["名义占本金比"] and out["名义占本金比"] > 0.5:
        out["提示"] = "1 手名义已占本金 %.0f%%（保证金未模拟）：实盘需自行核对可用资金" % (
            out["名义占本金比"] * 100)
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
