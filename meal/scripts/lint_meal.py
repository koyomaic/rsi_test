#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""lint_meal.py — meal/ 台账与指标文件的结构校验（只读）

为什么单独写一个：豆粕台账是北极星的唯一事实源，而结算脚本只处理「待结算」行——
研究员若写出列错位/字段非法的行，错误会静默进入分母或被结算成错值。
本脚本在结算前与结算后各跑一次：结构不合格就拒绝继续，并如实列出问题。

校验项（与 glass 的 15 列口径一致）：
  1. 表头 15 列且列名与规格一致
  2. 每条数据行恰好 15 列（多一个竖线就是列错位，必须拦下）
  3. 状态 ∈ {待结算, 已入场, 未触发, 观望, 数据缺失}；方向 ∈ {多, 空, 观望}
  4. 非观望行：触发/止损/目标为数值，且多=止损<触发<目标、空=止损>触发>目标
  5. 观望行：四个价格列一律「—」
  6. 规格版本列非空；目标交易日不重复；日期单调不倒退（追加式台账）
  7. 至多一行「待结算」
  8. 已入场行：入场价/离场价/盈亏为数值，盈亏与方向自洽（多=离场−入场，空=入场−离场）
  9. performance.json 与台账重算结果一致（若文件存在）

用法：python3 meal/scripts/lint_meal.py [--journal PATH] [--perf PATH] [--json]
退出码：0=PASS；1=FAIL
"""
import argparse
import json
import os
import re
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lib_meal as L  # noqa: E402

HEADER = ["目标交易日", "合约", "方向", "触发价", "止损价", "目标价", "信号来源日报",
          "规格版本", "状态", "入场价", "离场类型", "离场价", "盈亏(点)", "违规", "备注"]
STATUS = {"待结算", "已入场", "未触发", "观望", "数据缺失"}
DIRS = {"多", "空", "观望"}
EXIT_TYPES = {"止损", "目标", "收盘", "—"}


def _cells(line):
    return [c.strip() for c in line.strip().strip("|").split("|")]


def lint(journal, perf_path=None):
    errs = []
    if not os.path.exists(journal):
        return ["台账不存在：%s" % journal]
    with open(journal, "r", encoding="utf-8") as fh:
        lines = fh.read().splitlines()

    hdr_seen = False
    for ln in lines:
        if ln.startswith("|") and "目标交易日" in ln:
            cols = _cells(ln)
            if cols != HEADER:
                errs.append("表头列与规格不一致：%s" % cols)
            hdr_seen = True
            break
    if not hdr_seen:
        errs.append("缺 15 列表头行")

    dates, prev_date, pending = [], None, 0
    for i, ln in enumerate(lines, 1):
        if not re.match(r"^\|\s*\d{4}-\d{2}-\d{2}\s*\|", ln):
            continue
        # 备注里出现竖线属正常（与 lib_meal.journal_parse 同规则：前 14 列按竖线切，备注取余下全文）；
        # 不足 15 列时 journal_cells 返回空列表
        c = L.journal_cells(ln)
        if len(c) != 15:
            errs.append("第 %d 行列数 %d ≠ 15（列错位）：%s" % (i, len(_cells(ln)), ln[:80]))
            continue
        d, contract, dirn, trig, stop, tgt, src, ver, status = c[:9]
        entry, etype, exitp, pnl, viol = c[9:14]
        if status not in STATUS:
            errs.append("第 %d 行状态非法：%s" % (i, status))
        if dirn not in DIRS:
            errs.append("第 %d 行方向非法：%s" % (i, dirn))
        if not ver or ver == "—":
            errs.append("第 %d 行规格版本为空" % i)
        if d in dates:
            errs.append("第 %d 行目标交易日重复：%s" % (i, d))
        dates.append(d)
        key = d.replace("-", "")
        if prev_date and key < prev_date:
            errs.append("第 %d 行日期倒退（追加式台账）：%s < %s" % (i, d, prev_date))
        prev_date = key
        if status == "待结算":
            pending += 1
        if dirn == "观望":
            for name, v in (("触发价", trig), ("止损价", stop), ("目标价", tgt),
                            ("入场价", entry), ("离场价", exitp), ("盈亏", pnl)):
                if v != "—":
                    errs.append("第 %d 行观望行 %s 应为「—」，实为 %s" % (i, name, v))
        else:
            t, s, g = L._f(trig), L._f(stop), L._f(tgt)
            if None in (t, s, g):
                errs.append("第 %d 行触发/止损/目标非数值：%s/%s/%s" % (i, trig, stop, tgt))
            elif dirn == "多" and not (s < t < g):
                errs.append("第 %d 行多头价格关系应为 止损<触发<目标：%s/%s/%s" % (i, s, t, g))
            elif dirn == "空" and not (s > t > g):
                errs.append("第 %d 行空头价格关系应为 止损>触发>目标：%s/%s/%s" % (i, s, t, g))
        if status == "已入场":
            if etype not in EXIT_TYPES or etype == "—":
                errs.append("第 %d 行离场类型非法：%s" % (i, etype))
            e, x, p = L._f(entry), L._f(exitp), L._f(pnl)
            if None in (e, x, p):
                errs.append("第 %d 行已入场行的入场/离场/盈亏必须为数值" % i)
            else:
                want = round(x - e, 2) if dirn == "多" else round(e - x, 2)
                if abs(want - p) > 0.02:
                    errs.append("第 %d 行盈亏与方向不自洽：记 %s，按 %s 应为 %+.2f" % (i, pnl, dirn, want))
        if viol not in ("否", "是", "—"):
            errs.append("第 %d 行违规列非法：%s" % (i, viol))
    if pending > 1:
        errs.append("待结算行 %d 条 > 1（台账不变量：至多一行待结算）" % pending)

    if perf_path and os.path.exists(perf_path):
        try:
            with open(perf_path, "r", encoding="utf-8") as fh:
                perf = json.load(fh)
            rows = L.journal_parse(journal)
            calc = L.perf_compute(rows, perf.get("as_of", ""))
            for k in ("trading_days", "signal_days", "entered", "wins", "net_points",
                      "violation_count", "data_missing_days", "consecutive_losses"):
                if perf.get(k) != calc.get(k):
                    errs.append("performance.json 的 %s=%s 与台账重算 %s 不一致（跑 --perf-only）"
                                % (k, perf.get(k), calc.get(k)))
            for k in ("entry_rate", "win_rate"):
                if perf.get(k) is not None and abs(float(perf[k]) - float(calc[k])) > 1e-6:
                    errs.append("performance.json 的 %s=%s 与台账重算 %s 不一致" % (k, perf[k], calc[k]))
        except Exception as e:  # noqa: BLE001
            errs.append("performance.json 读取/重算失败：%s: %s" % (type(e).__name__, e))
    return errs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--journal", default=L.JOURNAL)
    ap.add_argument("--perf", default=None, help="默认与 --journal 同目录的 performance.json")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    perf = args.perf or os.path.join(os.path.dirname(os.path.abspath(args.journal)), "performance.json")
    errs = lint(args.journal, perf)
    if args.json:
        print(json.dumps({"ok": not errs, "errors": errs}, ensure_ascii=False, indent=1))
    else:
        print("LINT PASS：%s" % args.journal if not errs else "LINT FAIL（%d 项）：\n  %s"
              % (len(errs), "\n  ".join(errs)))
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
