#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""meal_data.py — 豆粕取数入口（只读；研究员与结算脚本共用）

两种模式：

  1) 全量快照（默认）
       python3 meal/scripts/meal_data.py [--date 20261216] [--no-proxy]
     调用 /root/projects/scheduler/bin/m_data.py --json（只读探测：不写 virtual-book、
     不推微信、不改排班、不碰钢联），把 bundle 落到 meal/data-cache/snapshot-YYYYMMDD.json
     （该目录已 gitignore），并打印可直接粘进日报「数据快照」节的 Markdown。

  2) 单合约行情（研判用）
       python3 meal/scripts/meal_data.py --contract M2705 --date 20261216
     打印该合约当日 bar、ATR5、近 5 日高低、20 日均振幅、主力合约判定、生意社交叉核对，
     以及 5 万本金 / 单笔风险 2% 口径下三档止损（1.0 / 1.25 / 1.5 × ATR5）的仓位换算。

为什么数据层在 scheduler：m_data.py 是 2026-12-16 实测通过的 11 源只读采集器（代理口径、
源可用性、失败降级都固化在里面），meal/ 不复制一份，避免双源漂移；跨仓只读依赖写进
meal/README.md。数据层只读，行情真值仍以 lib_meal.sina_series（新浪合约日线）为准。
"""
import argparse
import json
import os
import subprocess
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lib_meal as L  # noqa: E402

SCHED_M_DATA = "/root/projects/scheduler/bin/m_data.py"
TIMEOUT = 900


def _snapshot(date, no_proxy):
    """跑 scheduler 的只读采集器，返回 bundle dict。"""
    if not os.path.exists(SCHED_M_DATA):
        raise RuntimeError("数据层缺失：%s（跨仓只读依赖，见 meal/README.md）" % SCHED_M_DATA)
    cmd = [sys.executable, SCHED_M_DATA, "--json", "--date", date]
    if no_proxy:
        cmd.append("--no-proxy")
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=TIMEOUT)
    out = (p.stdout or "").strip()
    if not out:
        raise RuntimeError("数据层无输出（rc=%s）：%s" % (p.returncode, (p.stderr or "")[-300:]))
    try:
        return json.loads(out)
    except json.JSONDecodeError as e:
        raise RuntimeError("数据层输出非 JSON：%s" % e)


def _md_snapshot(bundle, date):
    lines = ["### 数据快照（%s，查询时间 %s）" % (date, bundle.get("查询时间", "—"))]
    pxy = bundle.get("代理") or {}
    lines.append("- 代理：%s（%s）" % (pxy.get("地址") or "无", pxy.get("来源") or "—"))
    st = bundle.get("源状态") or []
    ok = sum(1 for s in st if s.get("状态") == "OK")
    fail = [s for s in st if s.get("状态") == "FAIL"]
    skip = [s for s in st if s.get("状态") == "SKIP"]
    lines.append("- 源状态：%d 源，OK %d / FAIL %d / SKIP %d" % (len(st), ok, len(fail), len(skip)))
    for s in st:
        tag = {"OK": "OK  ", "FAIL": "FAIL", "SKIP": "SKIP"}.get(s.get("状态"), "?   ")
        lines.append("  - [%s] %s（%s）：%s" % (tag, s.get("源"), s.get("用途"), s.get("摘要")))
    if fail:
        lines.append("- **数据缺失项**：%s —— 日报须如实标注，不得用记忆值补**" %
                     "、".join(s.get("源", "?") for s in fail))
    return "\n".join(lines)


def mode_snapshot(args):
    date = L.norm_date(args.date) if args.date else __import__("datetime").date.today().strftime("%Y%m%d")
    bundle = _snapshot(date, args.no_proxy)
    os.makedirs(L.CACHE, exist_ok=True)
    path = os.path.join(L.CACHE, "snapshot-%s.json" % date)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(bundle, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    print(_md_snapshot(bundle, date))
    print("\n（bundle 已落 %s；主源行情真值仍以 meal_data.py --contract 模式为准）" % path)
    return 0


def mode_contract(args):
    contract = L.norm_contract(args.contract)
    ymd = L.norm_date(args.date) if args.date else __import__("datetime").date.today().strftime("%Y%m%d")
    bar, src = L.bar_for(contract, ymd)
    out = {"合约": contract, "目标交易日": ymd, "数据源": src}
    if bar is None:
        out["错误"] = "%s %s 日线不可得（当日未收盘/非交易日/源失败）" % (contract, ymd)
        print(json.dumps(out, ensure_ascii=False, indent=1))
        return 1
    rows, _, _ = L.sina_series(contract)
    upto = [r for r in rows if r["date"] <= ymd]
    r5, r20 = upto[-5:], upto[-20:]
    atr, used = L.atr5(contract, ymd)
    amp20 = [r["high"] - r["low"] for r in r20 if None not in (r["high"], r["low"])]
    amp5 = [r["high"] - r["low"] for r in r5 if None not in (r["high"], r["low"])]
    out.update({
        "行情": {"开": bar["open"], "高": bar["high"], "低": bar["low"], "收": bar["close"],
                 "结算": bar["settle"], "昨结": bar["prev_settle"], "昨收": bar["prev_close"],
                 "成交量": bar["volume"], "持仓量": bar["oi"]},
        "ATR5": atr, "ATR5样本日": used,
        "近5日高低": {"高": max(r["high"] for r in r5), "低": min(r["low"] for r in r5)},
        "近5日均振幅": round(sum(amp5) / len(amp5), 2) if amp5 else None,
        "近20日均振幅": round(sum(amp20) / len(amp20), 2) if amp20 else None,
        "样本天数": len(upto),
    })
    mc = L.main_contract(ymd)
    out["生意社主力合约"] = mc
    out["主力一致性"] = ("一致" if mc == contract else
                        "**不一致**（%s ≠ %s：换月或口径差，研判须说明）" % (mc, contract))
    xc = L.sunsirs_crosscheck(ymd, contract)
    if xc:
        out["生意社交叉核对"] = xc
    if atr:
        budget = 50000.0 * 0.02
        sizing = []
        for k in (1.0, 1.25, 1.5):
            d = round(atr * k, 1)
            lots = int(budget // (d * L.LOT_SIZE))
            sizing.append({"止损倍数": k, "止损距离(点)": d, "每手风险(元)": round(d * L.LOT_SIZE, 2),
                           "建议手数": lots, "对应风险(元)": round(lots * d * L.LOT_SIZE, 2),
                           "名义(元)": round(lots * bar["close"] * L.LOT_SIZE, 2)})
        out["仓位换算(5万本金/单笔风险2%=1000元)"] = sizing
        out["仓位口径说明"] = "手数=floor(1000 ÷ (止损距离×10))；与 scheduler/bin/virtual_book.py 同口径；保证金不模拟，名义超本金时仅提示"
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0


CANDIDATES = ["M2701", "M2703", "M2705", "M2707", "M2709", "M2711"]


def mode_main(args):
    """主力合约判定：生意社「主力合约代码」+ 新浪各候选合约当日持仓量排名（两个口径都给出）。"""
    ymd = L.norm_date(args.date) if args.date else __import__("datetime").date.today().strftime("%Y%m%d")
    sunsirs = L.main_contract(ymd)
    rank = []
    for c in CANDIDATES:
        bar, _ = L.bar_for(c, ymd)
        if bar and bar.get("oi") is not None:
            rank.append({"合约": c, "持仓量": bar["oi"], "收盘": bar["close"]})
    rank.sort(key=lambda r: -r["持仓量"])
    by_oi = rank[0]["合约"] if rank else None
    out = {"目标交易日": ymd, "生意社主力": sunsirs, "持仓量第一": by_oi, "持仓排名": rank,
           "口径一致": bool(sunsirs and by_oi and sunsirs == by_oi)}
    if args.brief:
        print(by_oi or sunsirs or "")
        return 0 if (by_oi or sunsirs) else 1
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0 if (by_oi or sunsirs) else 1


def main():
    ap = argparse.ArgumentParser(description="豆粕取数入口（只读）")
    ap.add_argument("--date", default=None, help="YYYYMMDD，默认今天")
    ap.add_argument("--contract", default=None, help="合约代码，如 M2705；给了就走单合约模式")
    ap.add_argument("--main", action="store_true", help="主力合约判定（生意社 + 持仓量排名）")
    ap.add_argument("--brief", action="store_true", help="配合 --main：只输出合约代码一行")
    ap.add_argument("--no-proxy", action="store_true", help="全量快照时强制直连（USDA 腿会 FAIL）")
    args = ap.parse_args()
    try:
        if args.main:
            return mode_main(args)
        return mode_contract(args) if args.contract else mode_snapshot(args)
    except Exception as e:  # noqa: BLE001
        print(json.dumps({"错误": "%s: %s" % (type(e).__name__, e)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
