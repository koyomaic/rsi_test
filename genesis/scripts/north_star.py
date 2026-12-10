#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""north_star.py — 北极星指标与三道关结论的只读计算（不写任何文件）

北极星 = 净盈亏点数 ÷ 交易日（= 入场率 × 每笔入场平均盈亏），与 performance.json 同源同口径：
取 net_points / trading_days；观望日、待结算日都计入分母。

用法：
  python3 genesis/scripts/north_star.py            # 人读摘要（进化日志与简报指标行照抄此输出）
  python3 genesis/scripts/north_star.py --json     # 完整结构：总体 / 按版本 / 在岗关 / 影子关
"""
import argparse
import json
import os
import sys

sys.dont_write_bytecode = True  # 公开仓：不在 genesis/scripts/ 下留 __pycache__
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gate_lib as G  # noqa: E402


def summary(res):
    o, t = res["overall"], res["targets"]
    lines = [
        f"北极星 {o['north_star']:.2f} 点/交易日（净盈亏 {o['net_points']:+g} 点 ÷ {o['trading_days']} 个交易日）",
        f"达标线 胜率 {o['win_rate']:.3f}（{o['wins']}/{o['entered']}，线 {t['win_rate']}）｜"
        f"入场率 {o['entry_rate']:.3f}（{o['entered']}/{o['trading_days']}，线 {t['entry_rate']}）｜"
        f"违规 {o['violation_count']}｜连亏 {o['consecutive_losses']}｜近10笔胜率 {o['last10_win_rate']:.3f}",
    ]
    d = res["duty"]
    if d["verdict"] == "ok":
        lines.append(f"现役 {d['version']}｜在岗关 正常（入场 {d['entries']} 笔，违规 {d['violations']}，"
                     f"最近 {d['last_window_size']} 笔合计 {d['last_window_sum']:+g} 点）")
    else:
        lines.append(f"现役 {d['version']}｜在岗关 {d['verdict']}：{d['reason']}")
    s = res["shadow"]
    if s:
        ns = s["north_star"]
        lines.append(f"影子关 候选 {s['candidate']['version']} {s['verdict']}（{s['reason']}；"
                     f"北极星 候选 {ns['candidate']:.2f} 对 现役 {ns['incumbent']:.2f}）")
    else:
        lines.append("影子关 无在测候选")
    lines.append("强制复盘 " + ("需要（" + res["review_trigger"] + "）" if res["review_required"] else "不需要"))
    lines.append(f"简报指标行 📊 **指标** 北极星 **{o['north_star']:.2f}** ｜ 胜率 **{o['wins']}/{o['entered']}** ｜ "
                 f"入场率 {o['entered']}/{o['trading_days']} ｜ 违规 **{o['violation_count']}** ｜ 连亏 {o['consecutive_losses']}")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true", help="输出完整结构")
    ap.add_argument("--date", default=None, help="评估基准日（默认今天）")
    args = ap.parse_args()
    try:
        res = G.compute(args.date)
    except Exception as e:
        print(json.dumps({"error": f"{type(e).__name__}: {e}"}, ensure_ascii=False), file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=1))
    else:
        print(summary(res))
    return 0


if __name__ == "__main__":
    sys.exit(main())
