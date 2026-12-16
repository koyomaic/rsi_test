#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""north_star_meal.py — 豆粕北极星只读计算（不写任何文件）

北极星 = 净盈亏点数 ÷ 交易日（= 入场率 × 每笔入场平均盈亏），与 meal/performance.json 同源同口径：
取 net_points / trading_days；观望日、待结算日都计入分母，只有数据缺失行不计入。
定义与 genesis/goals.md「北极星指标」逐字一致，只是数据源换成 meal/ 台账
（glass 的 north_star.py 走 gate_lib，路径与规则常量绑死玻璃，本脚本不改动它）。

用法：
  python3 meal/scripts/north_star_meal.py            # 人读摘要（进化日志与简报指标行照抄此输出）
  python3 meal/scripts/north_star_meal.py --json     # 完整结构
"""
import argparse
import json
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lib_meal as L  # noqa: E402

TARGET_WIN_RATE = 0.85
TARGET_ENTRY_RATE = 0.80
DUTY_WINDOW = 20


def stats(rows):
    perf = L.perf_compute(list(rows), "")
    trading, entered = perf["trading_days"], perf["entered"]
    return {
        "trading_days": trading, "entered": entered, "wins": perf["wins"],
        "entry_rate": perf["entry_rate"], "win_rate": perf["win_rate"],
        "net_points": perf["net_points"],
        "avg_pnl": round(perf["net_points"] / entered, 2) if entered else 0.0,
        "north_star": round(perf["net_points"] / trading, 2) if trading else 0.0,
        "violation_count": perf["violation_count"],
        "consecutive_losses": perf["consecutive_losses"],
        "data_missing_days": perf["data_missing_days"],
    }


def entered_pnls(rows):
    out = []
    for r in sorted(rows, key=lambda x: x["cells"][L.C_DATE]):
        c = r["cells"]
        p = L._f(c[L.C_PNL]) if c[L.C_STATUS] == "已入场" else None
        if p is not None:
            out.append(p)
    return out


def compute(journal=None):
    rows = L.journal_parse(journal or L.JOURNAL)
    overall = stats(rows)
    pnls = entered_pnls(rows)
    last10 = pnls[-10:]
    overall["last10_win_rate"] = round(sum(1 for p in last10 if p > 0) / len(last10), 3) if last10 else 0.0
    overall["meets_targets"] = bool(overall["win_rate"] >= TARGET_WIN_RATE
                                    and overall["entry_rate"] >= TARGET_ENTRY_RATE
                                    and overall["violation_count"] == 0)
    # 在岗关只读提示（v1 无自动回滚脚本：豆粕的规格变更通道尚未建立，见 meal/README.md）
    last = pnls[-DUTY_WINDOW:]
    duty = {"entries": len(pnls), "violations": overall["violation_count"],
            "last_window_size": len(last), "last_window_sum": round(sum(last), 2),
            "verdict": "ok", "reason": ""}
    if overall["violation_count"] > 0:
        duty.update(verdict="alert", reason="出现违规 %d 笔" % overall["violation_count"])
    elif len(pnls) >= DUTY_WINDOW and sum(last) < 0:
        duty.update(verdict="alert", reason="最近 %d 笔入场合计 %+g 点" % (DUTY_WINDOW, sum(last)))
    review = bool(overall["consecutive_losses"] >= 3
                  or (len(last10) == 10 and overall["last10_win_rate"] < 0.7))
    return {"as_of": __import__("datetime").date.today().isoformat(),
            "definition": "北极星 = 净盈亏点数 ÷ 交易日（= 入场率 × 每笔入场平均盈亏）",
            "overall": overall,
            "targets": {"win_rate": TARGET_WIN_RATE, "entry_rate": TARGET_ENTRY_RATE},
            "duty": duty, "review_required": review,
            "review_trigger": ("连亏 3 笔" if overall["consecutive_losses"] >= 3
                               else ("近 10 笔胜率低于 0.7" if review else ""))}


def summary(res):
    o, t = res["overall"], res["targets"]
    lines = [
        "北极星 %.2f 点/交易日（净盈亏 %+g 点 ÷ %d 个交易日）" % (
            o["north_star"], o["net_points"], o["trading_days"]),
        "达标线 胜率 %.3f（%d/%d，线 %s）｜入场率 %.3f（%d/%d，线 %s）｜违规 %d｜连亏 %d｜近10笔胜率 %.3f" % (
            o["win_rate"], o["wins"], o["entered"], t["win_rate"],
            o["entry_rate"], o["entered"], o["trading_days"], t["entry_rate"],
            o["violation_count"], o["consecutive_losses"], o["last10_win_rate"]),
    ]
    d = res["duty"]
    lines.append("在岗关（只读提示）" + ("正常" if d["verdict"] == "ok" else "告警：" + d["reason"]) +
                 "（入场 %d 笔，违规 %d，最近 %d 笔合计 %+g 点）" % (
                     d["entries"], d["violations"], d["last_window_size"], d["last_window_sum"]))
    lines.append("强制复盘 " + ("需要（" + res["review_trigger"] + "）" if res["review_required"] else "不需要"))
    lines.append("简报指标行 📊 **指标** 北极星 **%.2f** ｜ 胜率 **%d/%d** ｜ 入场率 %d/%d ｜ 违规 **%d** ｜ 连亏 %d" % (
        o["north_star"], o["wins"], o["entered"], o["entered"], o["trading_days"],
        o["violation_count"], o["consecutive_losses"]))
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true", help="输出完整结构")
    ap.add_argument("--journal", default=None, help="台账路径（默认 meal/journal.md）")
    args = ap.parse_args()
    try:
        res = compute(args.journal)
    except Exception as e:  # noqa: BLE001
        print(json.dumps({"error": "%s: %s" % (type(e).__name__, e)}, ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps(res, ensure_ascii=False, indent=1) if args.json else summary(res))
    return 0


if __name__ == "__main__":
    sys.exit(main())
