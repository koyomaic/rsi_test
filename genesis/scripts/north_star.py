#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""north_star.py — 北极星指标与三道关结论的只读计算（不写任何文件）

北极星 = 净盈亏点数 ÷ 交易日（= 入场率 × 每笔入场平均盈亏），与 performance.json 同源同口径：
取 net_points / trading_days；观望日、待结算日都计入分母。

用法：
  python3 genesis/scripts/north_star.py            # 人读摘要（进化日志与简报指标行照抄此输出）
  python3 genesis/scripts/north_star.py --json     # 完整结构：总体 / 按版本 / 在岗关 / 影子关 / 补充口径
  python3 genesis/scripts/north_star.py --cost-points 2   # 补充口径按「每笔入场往返成本 2 点」折算

补充口径（2026-12-18 新增；只读，不参与三道关，北极星定义与 goals.md 一字不改）：
  · 现役单独口径：现役版本自己的北极星、胜率、入场率（--json 的 by_version 里早就有，这里在人读摘要里单独成行）。
    总体口径把已退役版本的盈亏混在一起，会掩盖现役版本的真实表现。
  · 成本敏感口径：净盈亏 − 每笔入场往返成本 × 入场笔数，再 ÷ 交易日。成本由 --cost-points 给出，默认 0。
"""
import argparse
import json
import os
import sys

sys.dont_write_bytecode = True  # 公开仓：不在 genesis/scripts/ 下留 __pycache__
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gate_lib as G  # noqa: E402


def cost_view(st, cost_points=0.0):
    """成本敏感口径：每笔入场扣 cost_points 点往返成本。cost_points=0 时与北极星逐值相等。
    breakeven_cost = 每笔入场平均盈亏 = 往返成本的盈亏平衡点（高于它整体就不赚钱）；没有入场时为 None"""
    entered, days = st["entered"], st["trading_days"]
    net = st["net_points"] - cost_points * entered
    return {"cost_points": cost_points, "entered": entered, "net_after_cost": round(net, 2),
            "per_trading_day": round(net / days, 2) if days else 0.0,
            "breakeven_cost": round(st["net_points"] / entered, 2) if entered else None}


def supplement(res, cost_points=0.0):
    """给 compute() 的结果补一份 supplementary；overall / by_version / duty / shadow 等既有字段原样不动"""
    ver = res.get("active_version")
    by_version = res.get("by_version") or {}
    res["supplementary"] = {
        "note": "补充口径：只读，不参与三道关；北极星定义以 genesis/goals.md 为准",
        "active": {"version": ver, "stats": by_version.get(ver)},
        "cost": {"overall": cost_view(res["overall"], cost_points),
                 "active": cost_view(by_version[ver], cost_points) if ver in by_version else None},
    }
    return res


def summary(res):
    o, t = res["overall"], res["targets"]
    lines = [
        f"北极星 {o['north_star']:.2f} 点/交易日（净盈亏 {o['net_points']:+g} 点 ÷ {o['trading_days']} 个交易日）",
        f"达标线 胜率 {o['win_rate']:.3f}（{o['wins']}/{o['entered']}，线 {t['win_rate']}）｜"
        f"入场率 {o['entry_rate']:.3f}（{o['entered']}/{o['trading_days']}，线 {t['entry_rate']}）｜"
        f"违规 {o['violation_count']}｜连亏 {o['consecutive_losses']}｜近10笔胜率 {o['last10_win_rate']:.3f}",
    ]
    sup = res.get("supplementary") or {}
    act = (sup.get("active") or {}).get("stats")
    if act:
        lines.append(f"现役单独口径 {res['active_version']}｜北极星 {act['north_star']:.2f}"
                     f"（净 {act['net_points']:+g} 点 ÷ {act['trading_days']} 个交易日）｜"
                     f"胜率 {act['wins']}/{act['entered']}｜入场率 {act['entered']}/{act['trading_days']}｜"
                     f"违规 {act['violation_count']}")
    cost = (sup.get("cost") or {}).get("overall")
    if cost:
        if cost["breakeven_cost"] is None:
            lines.append("成本口径（补充，不参与三道关）尚无入场，无从折算")
        else:
            lines.append(f"成本口径（补充，不参与三道关）每笔入场平均 {cost['breakeven_cost']:+g} 点，"
                         f"往返成本高于它整体就不赚钱")
            if cost["cost_points"] > 0:
                act_cost = (sup.get("cost") or {}).get("active")
                lines.append(f"按每笔入场往返成本 {cost['cost_points']:g} 点折算：总体 {cost['per_trading_day']:+.2f}"
                             + (f"，现役 {act_cost['per_trading_day']:+.2f}" if act_cost else "") + " 点/交易日")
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
    ap.add_argument("--cost-points", type=float, default=0.0,
                    help="补充口径：每笔入场的往返成本（点），默认 0；不影响北极星与三道关结论")
    args = ap.parse_args()
    try:
        res = supplement(G.compute(args.date), args.cost_points)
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
