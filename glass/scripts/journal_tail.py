#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""journal_tail.py — 台账紧凑读数（替代 60KB 整读×N；journal 是唯一事实源，本脚本只读不写）

用法：
  python3 glass/scripts/journal_tail.py              # 默认：尾部20行紧凑视图 + 待结算行 + 实时指标
  python3 glass/scripts/journal_tail.py -n 40        # 尾部 40 行
  python3 glass/scripts/journal_tail.py --row 2026-12-03   # 单行完整视图（含备注全文）
输出每行：日期|合约|方向|触发/止损/目标|版本|状态|入场|离场类型|离场价|盈亏|违规
"""
import argparse
import datetime as dt
import json
import sys

sys.path.insert(0, __file__.rsplit("/", 1)[0])
import lib_glass as L  # noqa: E402


def compact(r):
    c = r["cells"]
    tsg = "/".join(x for x in (c[L.C_TRIG], c[L.C_STOP], c[L.C_TARGET]) if x)
    return "|".join([c[L.C_DATE], c[L.C_CONTRACT], c[L.C_DIR], tsg, c[L.C_VER], c[L.C_STATUS],
                     c[L.C_ENTRY], c[L.C_EXITTYPE], c[L.C_EXIT], c[L.C_PNL], c[L.C_VIOL]])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-n", type=int, default=20)
    ap.add_argument("--row", default=None, help="按目标交易日查单行完整视图（含备注）")
    args = ap.parse_args()

    rows = L.journal_parse()
    if not rows:
        print("台账无数据行", file=sys.stderr)
        return 1
    if args.row:
        d = args.row.replace("-", "")
        hits = [r for r in rows if L.norm_date(r["cells"][L.C_DATE]) == d]
        for r in hits:
            print(json.dumps({k: r["cells"][i] for k, i in [
                ("目标交易日", L.C_DATE), ("合约", L.C_CONTRACT), ("方向", L.C_DIR),
                ("触发", L.C_TRIG), ("止损", L.C_STOP), ("目标", L.C_TARGET),
                ("规格版本", L.C_VER), ("状态", L.C_STATUS), ("入场价", L.C_ENTRY),
                ("离场类型", L.C_EXITTYPE), ("离场价", L.C_EXIT), ("盈亏", L.C_PNL),
                ("违规", L.C_VIOL), ("备注", L.C_NOTE)]}, ensure_ascii=False, indent=1))
        if not hits:
            print(f"无 {args.row} 行", file=sys.stderr)
            return 1
        return 0

    print(f"== 尾部 {min(args.n, len(rows))}/{len(rows)} 行（日期|合约|方向|触发/止损/目标|版本|状态|入场|离场类型|离场价|盈亏|违规） ==")
    for r in rows[-args.n:]:
        print(compact(r))
    pend = [r for r in rows if r["cells"][L.C_STATUS] == "待结算"]
    print(f"== 待结算行 {len(pend)} ==")
    for r in pend:
        print(compact(r))
    perf = L.perf_compute(rows, dt.date.today().isoformat())
    print("== 实时指标（全量重算，幂等） ==")
    print(json.dumps({k: v for k, v in perf.items() if k != "notes"}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
